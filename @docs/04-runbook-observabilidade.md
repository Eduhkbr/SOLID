# Runbook de observabilidade — Payment e Receipt

Os procedimentos usam a stack padrão `aula-observabilidade` e as portas do `.env.example`. Execute os comandos na raiz do repositório. Antes de alterar o ambiente, registre horário, `paymentId`, alerta, serviço e instância afetados. Isso permite comparar a mesma operação antes e depois da recuperação.

## 1. Coleta inicial

```powershell
docker compose ps -a
docker stats --no-stream
docker compose logs --since 10m --tail 150 payment-api receipt-api nginx-lb
docker compose logs --since 10m --tail 100 rabbitmq postgres-payments postgres-receipts
```

No Grafana, ajuste o intervalo para a ocorrência. Confira os alvos em http://localhost:9090/targets e as regras em http://localhost:9090/alerts. No Alertmanager, identifique o grupo do alerta por `alertname`, `job` e `severity`.

| Sintoma | Primeira separação |
|---|---|
| Uma instância sumiu de `up` | Falha de processo, descoberta DNS ou coleta |
| POST funciona, recibo não aparece | Outbox, broker, fila e consumidor |
| Gateway retorna 502/504 | Disponibilidade/readiness da API de destino e resolução do upstream |
| Latência aumentou | Rota, volume e spans; depois pool, banco ou mensageria |
| Painel vazio | Intervalo, tráfego gerador, expressão, datasource e percurso da coleta |
| Alerta ativo sem notificação | Janela `for`, agrupamento, rota e receptor |

## 2. Réplicas insuficientes e erros no gateway

```powershell
docker compose ps -a payment-api receipt-api
docker compose logs --tail 100 payment-api receipt-api nginx-lb
docker compose exec payment-api curl --fail --silent http://localhost:8082/actuator/health/readiness
docker compose exec receipt-api curl --fail --silent http://localhost:8083/actuator/health/readiness
docker compose exec nginx-lb nginx -t
```

Os comandos `exec` exigem uma réplica em execução; uma falha porque o serviço está parado deve ser investigada com `ps -a` e logs. Para inspecionar encerramento por memória das instâncias Payment no PowerShell:

```powershell
$containersPayment = @(docker compose ps -aq payment-api)
$containersPayment | ForEach-Object { docker inspect --format '{{.Name}} status={{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}}' $_ }
```

Compare `up{job="payment-api"}` com os processos encontrados. Um alvo pode desaparecer após atualização DNS. A regra `ReplicasPaymentInsuficientes` também cobre ausência total e exige duas réplicas na configuração da aula.

Depois de corrigir a causa, restaure a escala:

```powershell
docker compose up -d --scale payment-api=2 --wait --wait-timeout 360 payment-api
docker compose up -d --scale receipt-api=2 --wait --wait-timeout 360 receipt-api
1..8 | ForEach-Object { curl.exe -fsS 'http://localhost:18080/api/payments/host' }
```

Nginx atualiza DNS e detecta falhas passivamente. Pode ocorrer erro transitório durante troca de réplicas. Repetir um POST cuja resposta foi perdida pode duplicar a criação: esta API não possui idempotência HTTP. Consulte a operação identificada antes de enviar outro POST.

## 3. Outbox pendente ou atrasado

Consulte no Prometheus:

```promql
max(payment_outbox_pending{job="payment-api"})
```

```promql
max(payment_outbox_oldest_pending_seconds{job="payment-api"})
```

```promql
sum(rate(payment_outbox_publish_failures_total{job="payment-api"}[5m]))
```

As réplicas leem a mesma tabela; somar os gauges duplicaria a contagem. Investigue broker, conectividade e roteamento:

```powershell
docker compose ps rabbitmq
docker compose logs --tail 120 payment-api rabbitmq
docker compose exec rabbitmq rabbitmq-diagnostics -q check_running
docker compose exec rabbitmq rabbitmqctl list_bindings
```

Confira `payment.exchange`, routing key `payment.receipt.key` e a fila `payment.receipt.queue`. Se o broker tiver sido parado durante o experimento, recupere-o:

```powershell
docker compose start rabbitmq
```

O relay volta a tentar sem recriar o pagamento. Confirme redução das pendências e a existência do recibo pelo `paymentId` original. Não remova linhas do outbox para zerar um painel: a intenção representa trabalho ainda devido.

## 4. Mensagens acumuladas e DLQ

```powershell
docker compose logs --tail 120 receipt-api
docker compose exec rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged consumers
```

Em `payment.receipt.queue`, **Ready** indica mensagens aguardando entrega e **Unacked** indica mensagens entregues sem confirmação final. Compare com o número de consumidores. Se Receipt foi parado, sua API HTTP e seus consumidores estão indisponíveis no mesmo processo.

```powershell
docker compose start receipt-api
docker compose up -d --no-deps --wait --wait-timeout 360 receipt-api
```

Depois de restaurar, consulte o recibo da operação pendente e o estado da fila. Confirmação de publicação do RabbitMQ não implica gravação do comprovante no banco Receipt.

Em `payment.receipt.dlq`, examine a causa da rejeição e o contrato do evento. Corrija a origem do problema antes de um redrive, preservando `eventId` e versão. O projeto não faz redrive em massa automaticamente. O teste de mensagem inválida envia uma fixture intencional para a DLQ; o alerta correspondente é esperado nessa execução.

## 5. Erros HTTP e latência

Confira método, rota, status, volume e janela de tempo. Separe erros de validação `400`, recurso ausente `404`, conflito `409` e falha de encaminhamento `502/504`. A [collection da API](../postman/01-API-Payment-Receipt.postman_collection.json) contém verificações desses contratos.

No Grafana, compare taxa HTTP, proporção de 5xx e p95/p99. Abra o trace da operação no Tempo e localize o span que concentra o tempo. Consulte os logs pelo `trace_id`. Uma mudança simultânea de CPU e latência é uma correlação inicial; o span e a dependência envolvida orientam a hipótese.

O percentil depende de observações no histograma. Sem tráfego recente, uma série vazia ou `NaN` exige conferir a janela e as amostras; não representa uma medição de latência zero.

## 6. Hikari, banco, heap e CPU

No Prometheus/Grafana, compare `hikaricp_connections_active`, `hikaricp_connections_max` e `hikaricp_connections_pending`. A ocupação alta é relevante quando há espera ou piora da jornada. Confira também conexões do PostgreSQL e traces de consultas.

Para verificar o banco Payment usando a conta administrativa do laboratório:

```powershell
docker compose exec postgres-payments psql -U lab_admin -d paymentdb -c 'SELECT datname, numbackends, xact_commit, deadlocks FROM pg_stat_database WHERE datname = current_database();'
```

Se `POSTGRES_USER` foi alterado em um ambiente novo, use esse nome no lugar de `lab_admin`. A consulta lê estatísticas; não modifica os dados da aplicação.

Use `docker stats --no-stream` e as métricas JVM para separar heap de memória total do processo. Metaspace, pilhas, código compilado, bibliotecas e agente também consomem memória. Aumentar o limite de heap ou o pool sem examinar a dependência pode transferir a saturação para o banco.

## 7. Métricas, logs ou traces ausentes

```powershell
docker compose logs --tail 100 prometheus alloy loki tempo grafana
docker compose exec payment-api curl --fail --silent http://localhost:8082/actuator/prometheus
docker compose exec receipt-api curl --fail --silent http://localhost:8083/actuator/prometheus
curl.exe -fsS http://localhost:9090/-/ready
curl.exe -fsS http://localhost:3100/ready
curl.exe -fsS http://localhost:3200/ready
```

Investigue por percurso:

1. **Métricas:** endpoint Actuator, alvo no Prometheus, expressão/labels e datasource Grafana.
2. **Logs:** operação que produziu o registro, exportação OTLP da API, Alloy, Loki e seletor `service_name` no intervalo correto.
3. **Traces:** contexto da operação, Alloy, Tempo, intervalo de busca e filtro de serviço.
4. **Service graph:** traces recentes, `metrics_generator` do Tempo e envio remoto de métricas ao Prometheus.

No primeiro acesso, o Loki pode responder `503` durante a janela de prontidão. Aguarde a inicialização e repita o GET; se a condição persistir, examine os logs. Resposta `200` de `/ready` não substitui a consulta dos dados da operação.

O endpoint OTLP configurado nas APIs é `http://alloy:4318`. Loki armazena `trace_id` como metadata estruturada. Filtrar `{service="payment-api"}` ou extrair JSON de um formato antigo pode resultar em consulta vazia, mesmo com logs presentes.

## 8. Alertas e notificações

As condições passam por scrape, avaliação e `for` antes do envio. No laboratório, os intervalos globais de coleta/avaliação são de 10 s. Alertmanager agrupa por `alertname`, `job` e `severity`, aguarda inicialmente 10 s (5 s na rota crítica), usa `group_interval` de 30 s e repete grupos persistentes a cada 4 h.

```powershell
docker compose logs --tail 100 prometheus alertmanager alert-webhook-sink
docker compose exec alert-webhook-sink python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8080/notifications').read().decode())"
```

Confira o alerta no Prometheus, sua chegada ao Alertmanager e o registro no receptor. Depois de recuperar a condição, procure a notificação `resolved` correspondente. O teste de agrupamento injeta dois alertas sintéticos para verificar o transporte e o agrupamento; a experiência de perda de réplica exercita uma regra real.

## 9. Confirmar a recuperação e encerrar

Registre a condição observada, a intervenção realizada e o resultado da mesma operação. Confirme o recibo, a recuperação das réplicas/consumidores e o estado dos alertas. Um processo reiniciado pode continuar com backlog ou falhar na mesma dependência.

```powershell
docker compose ps
docker compose exec rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged consumers
docker compose down
```

`down` preserva volumes. A exclusão de volumes apaga dados do laboratório e não faz parte do diagnóstico. Evite limpeza global do Docker; outros projetos podem compartilhar imagens e caches.
