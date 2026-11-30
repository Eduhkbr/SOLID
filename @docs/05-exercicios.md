# Exercícios de arquitetura e observabilidade

As práticas usam o sistema de pagamentos e comprovantes. Execute os comandos na raiz do repositório, em PowerShell, com a stack iniciada pelo [guia de implantação](01-Implantacao_observabilidade.md). As portas seguem `.env.example`.

Para cada prática, registre comandos, horário, IDs das operações, consultas usadas e resultados observados. As interpretações devem relacionar os dados encontrados à etapa do processamento, incluindo eventuais diferenças entre sinais.

## 1. Reconhecer os componentes

Leia `docker-compose.yml`, os dois Dockerfiles e os fluxos das APIs. Identifique quais serviços atendem HTTP, quais armazenam dados e quais recebem telemetria.

```powershell
docker compose ps
docker compose logs --tail 40 postgres-payments postgres-receipts
docker compose exec payment-api curl --fail --silent http://localhost:8082/actuator/health/readiness
docker compose exec receipt-api curl --fail --silent http://localhost:8083/actuator/health/readiness
```

Explique o papel de cada banco, do broker, das redes e dos volumes. Compare o alcance da rede `frontend` com as redes dos bancos e de monitoramento. Localize no Compose onde os limites de memória e a quantidade de réplicas são declarados.

## 2. Criar e acompanhar um pagamento

Importe as três collections e o environment de [`postman/`](../postman/README.md). Execute `01-API-Payment-Receipt` na ordem original. Registre um `paymentId`, a resposta de criação e o comprovante correspondente.

Compare BOLETO, CREDIT_CARD e PIX. Examine também uma entrada inválida e uma operação de estorno. Descreva o que os códigos de resposta confirmam em cada etapa e quais leituras foram necessárias para observar a conclusão.

## 3. Observar as réplicas

```powershell
1..8 | ForEach-Object { curl.exe -fsS 'http://localhost:18080/api/payments/host' }
```

No Prometheus, execute:

```promql
up{job=~"payment-api|receipt-api"}
```

Relacione as identidades HTTP com as instâncias encontradas na coleta. Descreva o que a experiência demonstra sobre distribuição de chamadas e quais componentes do laboratório ainda dependem de uma única instância ou host.

## 4. Investigar uma jornada com três sinais

Execute `02-Observabilidade` e guarde o `paymentId` e o `traceId` dessa execução. No Grafana:

1. Localize o período nos gráficos de taxa e latência HTTP.
2. Em Loki, procure os logs da operação nos dois serviços.
3. Abra o trace pelo link do detalhe do log ou pela busca **Trace ID** do Tempo.
4. Identifique spans de HTTP, banco, publicação e consumo AMQP presentes no trace.

Apresente o encadeamento observado e diferencie `paymentId`, `eventId` e `traceId`. Use as consultas do [manual Grafana](03-manual-basico-grafana-dashboards.md). Se um sinal não aparecer, registre a consulta, a janela e a hipótese investigada.

## 5. Comparar consultas e criar um painel

No Explore, execute consultas de requisições/s, erros/s e proporção de erros. Identifique suas unidades e denominadores. Compare também heap por réplica, conexões Hikari e quantidade de pendências no outbox.

Crie um dashboard próprio com um gráfico de requisições por segundo e um cartão de pendências. Configure título, legenda, unidade e tipo de consulta apropriados. Exporte o JSON do dashboard e explique a diferença entre conservar essa configuração e conservar o histórico das métricas.

## 6. Interromper e recuperar o broker

Na collection `03-Experimentos-Falhas`, execute uma pasta por vez. No Runner, habilite **Keep variable values** para preservar os IDs entre pastas.

```powershell
docker compose stop rabbitmq
```

Execute a pasta **01 Broker parado**. Registre o pagamento criado, a resposta de consulta do recibo e os sinais de outbox e broker. Abra os logs das APIs e os painéis correspondentes.

```powershell
docker compose start rabbitmq
```

Execute **02 Broker recuperado**. Compare os sinais e consulte a mesma operação. Descreva em que etapa o trabalho ficou esperando e quais dados sustentam a conclusão.

## 7. Interromper e recuperar Receipt

Com o experimento anterior concluído:

```powershell
docker compose stop receipt-api
```

Execute **03 Receipt parado**. Observe o comportamento HTTP do serviço, os consumidores e as mensagens da fila:

```powershell
docker compose exec rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged consumers
```

```powershell
docker compose start receipt-api
docker compose up -d --no-deps --wait --wait-timeout 360 receipt-api
```

Execute **04 Receipt recuperado**. Compare essa falha com a parada do broker e acompanhe a operação até seu resultado final.

## 8. Reduzir uma réplica e acompanhar alertas

```powershell
docker compose up -d --scale payment-api=1 payment-api
```

Execute **05 Réplica reduzida**. Confira a coleta no Prometheus, o estado da regra e o alerta no Alertmanager. Acompanhe também o atendimento HTTP da aplicação.

```powershell
docker compose up -d --scale payment-api=2 --wait --wait-timeout 360 payment-api
```

Execute **06 Réplica restaurada**. Registre os horários de redução, alerta, restauração e resolução. Consulte as notificações locais pelo comando do [runbook](04-runbook-observabilidade.md#8-alertas-e-notificações) e explique a relação entre scrape, avaliação, `for` e agrupamento.

## 9. Análise da arquitetura

Com base nas experiências, discuta:

- O que precisa compartilhar a mesma transação para preservar pagamento e intenção de publicação?
- Em que pontos uma mensagem pode ser entregue mais de uma vez?
- O que a confirmação do broker permite concluir e o que depende do consumidor?
- Como distinguir trabalho pendente de ausência de telemetria?
- Quais falhas são cobertas por duas réplicas e quais dependem de outro host ou de outra topologia?
- Que informação seria necessária para definir um SLI de tempo até o comprovante?

## Entrega

Organize um relatório com a arquitetura identificada, os IDs das operações, a linha do tempo de cada falha, consultas e capturas de resultados. Inclua os comandos de recuperação e a confirmação do resultado da mesma operação. Para o painel próprio, entregue o JSON exportado e explique as unidades das consultas.

Ao encerrar:

```powershell
docker compose down
```

Esse comando preserva os dados dos volumes. As experiências não exigem apagar filas, bancos ou volumes.
