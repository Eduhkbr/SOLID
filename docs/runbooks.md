# Procedimentos de diagnóstico do laboratório

Execute no diretório do repositório, com `.env` preparado. Os comandos usam o projeto padrão `aula-observabilidade`. A suíte automatizada usa outro projeto e não deve compartilhar seus volumes.

## Réplicas insuficientes ou alvo indisponível

Abra o alerta e confira `job` e `instance`. Uma falha na coleta também torna `up` zero; isso não comprova que a API deixou de responder ao usuário.

```powershell
docker compose ps -a
docker compose logs --tail 100 payment-api
docker compose exec payment-api curl --fail http://localhost:8082/actuator/health/readiness
docker compose exec nginx-lb nginx -t
```

Confira os alvos em http://localhost:9090/targets. Se o container saiu por memória, confira `OOMKilled` com `docker inspect` no identificador mostrado por `docker compose ps -a`. Corrija a causa antes de recriar. Para restaurar as duas réplicas do laboratório:

```powershell
docker compose up -d --scale payment-api=2 --wait --wait-timeout 360 payment-api
```

O Nginx usa DNS dinâmico e detecção passiva de falhas. As requisições GET podem ser repetidas em outra réplica; uma resposta perdida após POST tem resultado desconhecido. Consulte o pagamento antes de criar outro. Este simulador não oferece idempotência HTTP.

## Outbox pendente ou atrasado

```powershell
docker compose ps rabbitmq
docker compose logs --tail 100 payment-api rabbitmq
docker compose exec rabbitmq rabbitmq-diagnostics -q check_running
docker compose exec rabbitmq rabbitmqctl list_bindings
```

No Prometheus, consulte `payment_outbox_pending`, `payment_outbox_oldest_pending_seconds` e `rate(payment_outbox_publish_failures_total[5m])`. Cada réplica consulta o mesmo banco: use `max`, nunca soma, para o total de pendências. Confirme a fila e o binding antes de restaurar o relay. Confirmação do broker não confirma a criação do recibo. Após recuperar, verifique o recibo e o alerta resolvido; não apague linhas do outbox para esconder o problema.

## Mensagens acumuladas ou DLQ

```powershell
docker compose logs --tail 100 receipt-api
docker compose exec rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged consumers
```

Consulte `rabbitmq_detailed_queue_messages{queue="payment.receipt.queue"}` e a fila `payment.receipt.dlq`. Pare de reenviar mensagens inválidas. Inspecione o contrato e a causa da rejeição, corrija o consumidor ou os dados e planeje o redrive preservando `eventId` e versão. O laboratório não executa redrive em massa automaticamente. Não limpe a DLQ como procedimento de recuperação.

## Latência ou erro HTTP elevado

Confira método, rota, status, janela e volume. O histograma só recebe novas amostras quando há tráfego; um gráfico vazio não significa latência zero. Abra o trace do pagamento no Tempo e procure a etapa lenta. Use `trace_id` no Loki para relacionar os logs. Consulte Hikari, PostgreSQL e RabbitMQ conforme a etapa identificada. Não conclua que CPU alta é causa só porque ocorreu no mesmo minuto.

## Pool, heap ou CPU elevados

Confira limites em `docker compose config`, consumo em `docker stats --no-stream` e tendências nos painéis. Pool ativo/máximo mede ocupação; `hikaricp_connections_pending` ajuda a identificar espera. Heap usada/máxima não representa toda a memória do processo, especialmente com agente. Não aumente conexões ou memória sem conferir banco, consultas e carga. Este laboratório usa limites pequenos e não mede capacidade de produção.

## Telemetria ausente

```powershell
docker compose logs --tail 100 alloy loki tempo prometheus
docker compose exec payment-api curl --fail http://localhost:8082/actuator/prometheus
```

Confira os alvos Prometheus, o endpoint OTLP das APIs (`http://alloy:4318`) e o serviço selecionado na consulta. As filas de exportação são finitas e estão em memória: uma parada prolongada pode perder sinais. Logs do console continuam disponíveis em `docker compose logs`. A perda de telemetria exige investigação própria e não prova sucesso nem falha da operação de negócio.

## Retenção e persistência

Prometheus limita dados a 24h e 512 MB, Loki a 24h e Tempo a 1h. A limpeza tem atraso e arquivos ativos ocupam espaço além desses limites. Volumes mantêm dados após recriação e `down`, mas não substituem backups. Nunca use `docker system prune` para esta aula. `docker compose down` encerra a aula sem apagar os volumes. Apagar volumes exige escolher deliberadamente os dados descartáveis.
