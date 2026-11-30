# Interfaces web de observabilidade

Os endereços abaixo correspondem às portas de `.env.example`. O navegador acessa `localhost`; um serviço dentro do Docker acessa o nome de outro serviço. Por isso, o datasource Prometheus do Grafana aponta para `http://prometheus:9090`, embora o navegador abra `http://localhost:9090`.

| Ferramenta | Endereço no navegador | Acesso |
|---|---|---|
| Grafana | http://localhost:3000 | `GRAFANA_USER` / `GRAFANA_PASSWORD` do `.env` |
| Prometheus | http://localhost:9090 | Sem autenticação neste ambiente local |
| Alertmanager | http://localhost:9093 | Sem autenticação neste ambiente local |
| RabbitMQ Management | http://localhost:15672 | `RABBITMQ_USER` / `RABBITMQ_PASS` do `.env` |
| Loki | http://localhost:3100/ready | API; exploração dos logs pelo Grafana |
| Tempo | http://localhost:3200/ready | API; visualização dos traces pelo Grafana |
| APIs pelo Nginx | http://localhost:18080 | Simulador local, sem autenticação de negócio |

O exemplo usa `professor` / `grafana_lab_change_me` no Grafana e `lab_user` / `rabbit_lab_change_me` no RabbitMQ. São valores fictícios para dados novos. Em volumes existentes, use as credenciais com que as contas foram criadas.

## 1. Grafana: painéis e investigação

Após entrar, abra **Dashboards → SOLID**. Três dashboards são provisionados pelos arquivos do projeto:

- [SOLID Observability](http://localhost:3000/d/solid-observability-main): réplicas, HTTP, JVM, Hikari, outbox, RabbitMQ e PostgreSQL.
- [SOLID Logs](http://localhost:3000/d/solid-logs-loki): logs de Payment e Receipt.
- [SOLID - Explore: consultas de exemplo](http://localhost:3000/d/solid-explore-examples): atalhos para métricas, logs e traces.

Selecione um intervalo que inclua a operação, como **Last 15 minutes**, e atualize o painel. Os cartões de estado atual usam consultas instantâneas; os gráficos mostram a evolução durante a janela selecionada.

Em **Explore**, selecione `Prometheus`, `Loki` ou `Tempo`. Os datasources já estão configurados; não é necessário cadastrá-los novamente. O [manual Grafana](03-manual-basico-grafana-dashboards.md) contém consultas e procedimentos para criar um painel próprio.

## 2. Prometheus: alvos, consultas e regras

Abra [Targets](http://localhost:9090/targets) e confira os jobs `payment-api`, `receipt-api`, `postgres-exporter`, `rabbitmq` e `rabbitmq-queues`. Com a stack completa, cada job de API deve mostrar duas instâncias.

No explorador de expressões, execute:

```promql
up{job=~"payment-api|receipt-api"}
```

Cada linha corresponde a um alvo, identificado por `job` e `instance`. Valor `1` indica scrape bem-sucedido; `0` indica falha. Quando DNS deixa de anunciar uma réplica removida, o alvo pode desaparecer em vez de permanecer com zero.

Em [Alerts](http://localhost:9090/alerts), confira regras carregadas e estados `inactive`, `pending` e `firing`. A origem das regras é o Prometheus; a notificação e seu agrupamento são responsabilidade do Alertmanager.

## 3. Loki: localizar os logs da operação

No Grafana, abra **Explore**, selecione `Loki`, use o editor de código e execute:

```logql
{service_name=~"payment-api|receipt-api"}
```

Expanda uma linha de log gerada durante uma operação. Os detalhes incluem `service_name` e, quando houver contexto ativo, `trace_id` e `span_id`. O link **Tempo** associado ao campo **TraceID** abre o trace correspondente.

O endpoint `/ready` do Loki verifica prontidão da API. Não existe uma interface de navegação de logs nessa porta. O projeto recebe logs das APIs via OTLP; logs de infraestrutura ficam em `docker compose logs`.

## 4. Tempo: seguir o processamento entre serviços

No Grafana, abra **Explore → Tempo** e escolha **TraceQL**:

```traceql
{ resource.service.name = "payment-api" }
```

Abra um resultado de `POST /api/payments`. A árvore pode incluir spans de HTTP, transação/banco, publicação e consumo AMQP. Para uma busca precisa, selecione **Trace ID** e cole o identificador guardado pela collection `02-Observabilidade` ou pelo log.

No detalhe do span, as ligações de logs consultam o Loki usando serviço e trace. Em **Service Graph**, os dados vêm das métricas geradas pelo Tempo e enviadas ao Prometheus; um grafo vazio pode indicar ausência de tráfego recente ou falha nesse percurso.

Tempo não oferece uma interface de análise equivalente ao Grafana em `localhost:3200`. A porta 4317 é usada internamente entre Alloy e Tempo e não está publicada no host. As aplicações enviam OTLP HTTP ao Alloy na porta interna 4318.

## 5. Alertmanager: alertas ativos e agrupamento

Abra o Alertmanager depois de executar um experimento de falha. Confira nome do alerta, labels, agrupamento e horário de início. Filtros por `alertname`, `job` e `severity` ajudam a localizar o grupo correspondente.

O Alertmanager mostra alertas ativos e silêncios; não funciona como histórico completo de incidentes resolvidos. Neste laboratório, o receptor local guarda as notificações. Para consultar o registro sem publicar uma porta adicional:

```powershell
docker compose exec alert-webhook-sink python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8080/notifications').read().decode())"
```

Esse comando lê as notificações recebidas, sem disparar novos alertas. Os [experimentos](05-exercicios.md) mostram como provocar uma condição real e acompanhar sua resolução.

## 6. RabbitMQ Management: fila e consumidores

Em **Queues and Streams**, abra `payment.receipt.queue`. Observe **Ready**, **Unacked**, número de consumidores e taxas de publicação/entrega. A fila `payment.receipt.dlq` recebe mensagens rejeitadas após as tentativas configuradas.

Em **Exchanges**, confira `payment.exchange` e seu binding para a fila com a routing key `payment.receipt.key`. A interface também apresenta conexões e canais. Consultar filas e bindings é suficiente para a investigação; `Purge`, exclusão de filas e consumo manual com ack alteram os dados do experimento.

O mesmo estado pode ser consultado no terminal:

```powershell
docker compose exec rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged consumers
docker compose exec rabbitmq rabbitmqctl list_bindings
```

## 7. Nginx e serviços sem interface web

Nginx não possui um painel administrativo neste projeto. O endpoint `/api/payments/host` identifica a réplica que atendeu à chamada. Para conferir sua configuração e os erros de encaminhamento:

```powershell
docker compose exec nginx-lb nginx -t
docker compose logs --tail 100 nginx-lb
```

Os bancos também não publicam uma interface de administração no host. O Grafana apresenta métricas dos exporters; consultas SQL de diagnóstico podem ser executadas com `docker compose exec`, conforme o [runbook](04-runbook-observabilidade.md).
