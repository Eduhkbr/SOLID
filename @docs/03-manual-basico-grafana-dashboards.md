# Grafana: dashboards, consultas e correlação

O Grafana consulta os backends configurados. A existência de um datasource ou de um dashboard não confirma que houve coleta; a consulta precisa retornar o sinal esperado para a janela escolhida.

## 1. Abrir os dashboards do projeto

Entre em http://localhost:3000 com as credenciais do `.env` e abra **Dashboards → SOLID**. Gere tráfego pelas collections ou pela API antes de analisar taxas e histogramas. Use um intervalo recente que inclua a operação e atualize a consulta.

| Dashboard | Uso |
|---|---|
| SOLID Observability | Estado atual e evolução de HTTP, JVM, pool, outbox, broker e bancos |
| SOLID Logs | Registros das duas APIs, com detalhes e ligação para o trace |
| SOLID - Explore: consultas de exemplo | Abertura direta de consultas nas três fontes |

Os arquivos estão em [`grafana/dashboards/`](../grafana/dashboards/). O provider em [`grafana/provisioning/dashboards/`](../grafana/provisioning/dashboards/) verifica alterações a cada 30 s. Esse polling também permite detectar alterações feitas pelo bind mount Windows/WSL2.

Os dashboards provisionados têm `allowUiUpdates: false`. Para alterar a versão compartilhada, edite o JSON do projeto e aguarde o polling. Para experimentar pela interface, crie um dashboard próprio ou uma cópia com outro UID. A interface não grava alterações de volta no arquivo do repositório.

## 2. Interpretar os principais painéis

| Painel ou grupo | O que observar |
|---|---|
| Réplicas UP | Quatro instâncias de API no total, duas por serviço, na configuração padrão |
| Taxa e erros HTTP | Requisições/s e erros/s, discriminando rota e serviço |
| p95/p99 | Cauda da distribuição de latência, calculada a partir dos buckets |
| Heap e CPU | Recursos por réplica, comparados com os limites do contêiner |
| Hikari | Conexões em uso, limite e espera por conexão |
| Outbox pendente e idade | Intenções ainda não confirmadas pelo broker |
| RabbitMQ | Disponibilidade de coleta, mensagens e consumidores |
| PostgreSQL | Estado dos exporters, conexões e taxa de transações |

Uma taxa calculada em cinco minutos exige amostras nessa janela. Um gráfico de erros pode mostrar zero; um histograma sem observações pode retornar `NaN`. Outbox zerado indica que o relay terminou a publicação, mas o comprovante ainda pode estar aguardando processamento no consumidor.

## 3. Consultas PromQL

No **Explore**, selecione **Prometheus**, escolha o editor de código e execute uma consulta por vez.

### Coleta das réplicas

```promql
up{job=~"payment-api|receipt-api"}
```

### Requisições por segundo, rota e método

```promql
sum by (job, uri, method) (
  rate(http_server_requests_seconds_count{job=~"payment-api|receipt-api",uri=~"/api/.*"}[5m])
)
```

### Erros 5xx por segundo

```promql
sum by (job) (
  rate(http_server_requests_seconds_count{job=~"payment-api|receipt-api",uri=~"/api/.*",status=~"5.."}[5m])
)
```

### Percentual de erros 5xx

```promql
100 * sum by (job) (
  rate(http_server_requests_seconds_count{job=~"payment-api|receipt-api",uri=~"/api/.*",status=~"5.."}[5m])
) / sum by (job) (
  rate(http_server_requests_seconds_count{job=~"payment-api|receipt-api",uri=~"/api/.*"}[5m])
)
```

A primeira consulta de erros tem unidade erros/s; a segunda divide pelo total e expressa porcentagem. Com volume zero, a divisão não representa uma taxa de erro observada.

### Latência p95 em milissegundos

```promql
1000 * histogram_quantile(0.95,
  sum by (job, le) (
    rate(http_server_requests_seconds_bucket{job=~"payment-api|receipt-api",uri=~"/api/.*"}[5m])
  )
)
```

Os buckets são agregados entre as réplicas de cada serviço antes do cálculo. Para p99, troque `0.95` por `0.99`. O resultado é uma estimativa da distribuição do período, não a duração do pagamento específico aberto em um trace.

### Heap usada por réplica, em porcentagem

```promql
100 * sum by (job, instance) (
  jvm_memory_used_bytes{job=~"payment-api|receipt-api",area="heap"}
) / sum by (job, instance) (
  jvm_memory_max_bytes{job=~"payment-api|receipt-api",area="heap"} > 0
)
```

### Pool e recursos da JVM

```promql
hikaricp_connections_active{job=~"payment-api|receipt-api"}
```

```promql
hikaricp_connections_pending{job=~"payment-api|receipt-api"}
```

```promql
process_cpu_usage{job=~"payment-api|receipt-api"}
```

```promql
jvm_threads_live_threads{job=~"payment-api|receipt-api"}
```

### Trabalho pendente e infraestrutura

```promql
max(payment_outbox_pending{job="payment-api"})
```

```promql
max(payment_outbox_oldest_pending_seconds{job="payment-api"})
```

```promql
rabbitmq_detailed_queue_messages{queue="payment.receipt.queue"}
```

```promql
rabbitmq_detailed_queue_consumers{queue="payment.receipt.queue"}
```

```promql
rate(pg_stat_database_xact_commit{job="postgres-exporter"}[5m])
```

## 4. Consultas LogQL

Selecione **Loki** no Explore e o intervalo do experimento.

```logql
{service_name="payment-api"}
```

```logql
{service_name="receipt-api"}
```

```logql
{service_name=~"payment-api|receipt-api"} |~ "(?i)error|exception"
```

Para buscar uma operação, acrescente um filtro de texto com o `paymentId` obtido na resposta do POST. Para correlacionar os dois serviços, copie o `traceId` da collection ou o `trace_id` do detalhe do log e use:

```logql
{service_name=~"payment-api|receipt-api"} | trace_id="COLE_O_TRACE_ID_DA_OPERACAO"
```

O único valor a substituir nessa consulta é o identificador da operação. `trace_id` é metadata estruturada filtrada depois do seletor de streams. As linhas atuais não exigem `| json` para recuperar esse campo.

Para contar ocorrências com texto de erro por serviço:

```logql
sum by (service_name) (
  count_over_time({service_name=~"payment-api|receipt-api"} |~ "(?i)error|exception" [5m])
)
```

Esse filtro de texto localiza mensagens que contêm os termos escolhidos; não equivale ao contador de respostas HTTP 5xx. Logs de inicialização podem não ter trace associado.

## 5. TraceQL e navegação entre sinais

Selecione **Tempo → TraceQL**:

```traceql
{ resource.service.name = "payment-api" }
```

```traceql
{ resource.service.name = "receipt-api" }
```

```traceql
{ resource.service.name = "payment-api" && duration > 100ms }
```

Abra um trace e examine serviço, operação, duração e os spans filhos. Uma busca com duração mínima pode ficar vazia quando as operações forem mais rápidas que o limite. Para a investigação da mesma jornada, use **Trace ID** com o valor guardado pela collection `02-Observabilidade`.

No Loki, expanda um log da operação e clique no link **Tempo** de **TraceID**. No detalhe de um span no Tempo, a ligação de logs filtra o Loki pelo serviço e pelo trace. A configuração dessas ligações está em [`grafana/provisioning/datasources/`](../grafana/provisioning/datasources/).

## 6. Criar um painel de taxa HTTP

1. Abra **Dashboards**, crie um novo dashboard e adicione uma visualização.
2. Selecione o datasource **Prometheus**.
3. Cole a consulta de requisições por segundo da seção 3.
4. Use a visualização **Time series**, título **Requisições por segundo** e unidade **requests/sec**.
5. Configure a legenda como `{{job}} {{method}} {{uri}}` e aplique a visualização.
6. Salve em um dashboard próprio, gere tráfego e confira se a série aparece no período escolhido.

Para um cartão de pendências, use `max(payment_outbox_pending{job="payment-api"})`, visualização **Stat**, unidade de contagem e consulta **Instant**. Um gráfico de evolução usa consulta **Range**. Essa diferença evita apresentar o último valor de uma réplica antiga como estado atual.

## 7. Importar dashboards do catálogo

No Grafana, abra **Dashboards → New → Import**. Informe o ID ou carregue o JSON, revise os campos solicitados e associe o datasource Prometheus. Salve com nome/UID próprios, sem substituir os dashboards provisionados.

| ID | Referência do material original | Compatibilidade a conferir |
|---|---|---|
| [9628](https://grafana.com/grafana/dashboards/9628) | PostgreSQL Database | Métricas e labels exigidos pela revisão do dashboard e pelo exporter |
| [10991](https://grafana.com/grafana/dashboards/10991) | RabbitMQ-Overview | Plugin Prometheus nativo e séries da versão instalada |
| [10280](https://grafana.com/grafana/dashboards/10280) | Spring Boot 2.1 Statistics | Template antigo; variáveis como `application` e expressões precisam ser adaptadas à stack atual |

Os links continuam úteis como exemplos de organização e exploração. A presença no catálogo não garante compatibilidade de todas as consultas com este laboratório. Para as demonstrações do projeto, os dashboards em `grafana/dashboards/` são a referência executável.

## 8. Exportar e versionar

Exporte o dashboard próprio em JSON pela opção de exportação da interface. Confira datasource, UID, variáveis, unidades e expressões antes de adicioná-lo a `grafana/dashboards/`. Os UIDs usados pelo projeto são `prometheus`, `loki`, `tempo` e `alertmanager`.

Após alterar um JSON provisionado, aguarde o polling de 30 s e recarregue a página. Alterações em configuração de datasources ou provider são carregadas na inicialização do Grafana. A exportação de dashboards mantém configuração, não os dados históricos dos backends.

Referências: [Provisionamento Grafana](https://grafana.com/docs/grafana/latest/administration/provisioning/), [funções PromQL](https://prometheus.io/docs/prometheus/latest/querying/functions/), [metadata estruturada Loki](https://grafana.com/docs/loki/latest/get-started/labels/structured-metadata/) e [correlação de traces e logs](https://grafana.com/docs/grafana/latest/datasources/tempo/configure-tempo-data-source/configure-trace-to-logs/).
