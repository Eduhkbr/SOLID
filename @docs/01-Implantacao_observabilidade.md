# Implantação e arquitetura da observabilidade

Uma resposta HTTP confirma apenas uma parte do processamento. Neste projeto, Payment grava o pagamento e Receipt gera o comprovante em outro processo, depois de consumir uma mensagem. A observabilidade permite localizar a operação e distinguir espera no banco, publicação pendente, acúmulo na fila e falha no consumidor.

## 1. Serviços e fluxo de dados

| Componente | Responsabilidade | Arquivo principal |
|---|---|---|
| `nginx-lb` | Entrada HTTP e distribuição entre réplicas | [`nginx/nginx.conf`](../nginx/nginx.conf) |
| `payment-api` | Pagamento, validação e outbox transacional | [`PaymentSolidApi/`](../PaymentSolidApi/) |
| `receipt-api` | Consumo de eventos e geração do comprovante | [`ReceiptApi/`](../ReceiptApi/) |
| `postgres-payments`, `postgres-receipts` | Persistência independente por serviço | [`database/`](../database/) |
| `rabbitmq` | Exchange, filas, confirmações e entrega AMQP | [`rabbitmq/`](../rabbitmq/) |
| `prometheus` | Coleta, armazenamento de métricas e avaliação de regras | [`prometheus/prometheus.yml`](../prometheus/prometheus.yml) |
| `postgres-exporter-payments`, `postgres-exporter-receipts` | Métricas dos dois bancos | [`docker-compose.yml`](../docker-compose.yml) |
| `alloy` | Recepção e encaminhamento de logs e traces OTLP | [`prometheus/alloy-config.alloy`](../prometheus/alloy-config.alloy) |
| `loki`, `tempo` | Armazenamento de logs e traces, respectivamente | [`prometheus/`](../prometheus/) |
| `grafana` | Painéis, consultas e correlação dos sinais | [`grafana/`](../grafana/) |
| `alertmanager`, `alert-webhook-sink` | Agrupamento, envio e registro local das notificações | [`prometheus/alertmanager.yml`](../prometheus/alertmanager.yml) |

```mermaid
flowchart LR
    U[Cliente] --> N[Nginx]
    N --> P[Payment - duas réplicas]
    N --> R[Receipt - duas réplicas]
    P --> PD[(PostgreSQL Payment e outbox)]
    P -->|relay publica| MQ[RabbitMQ]
    MQ -->|consumidor| R
    R --> RD[(PostgreSQL Receipt)]
    P -->|logs e traces OTLP| A[Alloy]
    R -->|logs e traces OTLP| A
    A --> L[Loki]
    A --> T[Tempo]
    P -->|scrape Actuator| M[Prometheus]
    R -->|scrape Actuator| M
    M --> AM[Alertmanager]
    AM --> W[Receptor local]
    G[Grafana] --> M
    G --> L
    G --> T
```

O PostgreSQL confirma pagamento e intenção de publicação na mesma transação. O relay publica depois e registra a confirmação do broker. Receipt combina deduplicação do evento com gravação do comprovante. A possibilidade de entrega repetida faz parte desse protocolo.

O Compose cria duas réplicas por API no mesmo host. Nginx, bancos e broker têm uma instância cada. Essa topologia permite estudar balanceamento e recuperação de processos, mas continua dependente do Docker Desktop e do computador que o executa.

## 2. Preparar o ambiente

Requisitos: Docker Desktop com Engine Linux/WSL2 e PowerShell. Reserve cerca de 10 GB de RAM para o Docker, além da memória usada pelo Windows. O primeiro build também armazena imagens e dependências Maven. O projeto define limites por serviço e retenção dos sinais.

Na raiz do repositório:

```powershell
docker version
docker compose version
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose config --quiet
docker compose build payment-api receipt-api
docker compose up -d --wait --wait-timeout 360
docker compose ps
```

`--wait` aguarda os serviços em execução e os healthchecks declarados. Alguns serviços da stack não têm healthcheck; suas interfaces e o fluxo de dados devem ser conferidos pelos passos seguintes. Se houver timeout, consulte `docker compose ps -a` e os logs antes de repetir o comando.

As credenciais de `.env.example` são fictícias. As portas são publicadas em `127.0.0.1`; banco, AMQP, Actuator e entrada OTLP ficam nas redes internas. Alterar a senha no `.env` não altera uma conta já criada dentro de um volume persistente.

```powershell
docker compose logs --tail 80 payment-api receipt-api
docker compose logs --tail 80 postgres-payments postgres-receipts rabbitmq
docker stats --no-stream
```

Os [endereços das ferramentas](02-interfaces-web-observabilidade.md) usam as portas padrão. Se houver conflito, altere a variável correspondente no `.env` e ajuste a URL usada no navegador e no Postman.

## 3. Criar um pagamento e consultar o comprovante

```powershell
$pagamento = Invoke-RestMethod -Method Post -Uri 'http://localhost:18080/api/payments' -ContentType 'application/json' -Body '{"paymentMethod":"BOLETO","amount":42.50}'
$pagamento | ConvertTo-Json
$paymentId = $pagamento.paymentId
Invoke-RestMethod -Uri "http://localhost:18080/api/payments/$paymentId"
Invoke-RestMethod -Uri "http://localhost:18080/api/receipts/$paymentId"
```

O POST responde `201`. O recibo pode ainda estar ausente e responder `204`: aguarde brevemente e repita apenas o GET. O mesmo status também é usado para um recibo inexistente; consulte o pagamento para diferenciar os casos. Repetir o POST cria outra operação, pois a API não implementa chave de idempotência HTTP.

Para conferir a distribuição entre réplicas:

```powershell
1..8 | ForEach-Object { curl.exe -fsS 'http://localhost:18080/api/payments/host' }
```

As [collections Postman](../postman/README.md) cobrem os três métodos de pagamento, estornos, validações e uma jornada com contexto W3C. Use somente os dados fictícios dos exemplos.

## 4. Métricas com Actuator e Micrometer

As APIs declaram `spring-boot-starter-actuator` e `micrometer-registry-prometheus` nos POMs. A configuração de exposição é restrita:

```properties
management.endpoints.web.exposure.include=health,info,prometheus
management.endpoint.health.probes.enabled=true
management.metrics.distribution.percentiles-histogram.http.server.requests=true
management.metrics.distribution.slo.http.server.requests=100ms,500ms,1s,2s
```

Os endpoints são consultados pela rede Docker. Para inspecionar diretamente a aplicação:

```powershell
docker compose exec payment-api curl --fail --silent http://localhost:8082/actuator/health/readiness
docker compose exec payment-api curl --fail --silent http://localhost:8082/actuator/prometheus
docker compose exec receipt-api curl --fail --silent http://localhost:8083/actuator/health/readiness
```

O gateway bloqueia a exposição do Actuator ao cliente. Readiness das APIs inclui o banco; Payment continua apto a aceitar trabalho com o broker parado porque pode registrar a intenção no outbox. Liveness evita vincular a vida do processo à disponibilidade de uma dependência externa.

O Prometheus usa descoberta DNS para encontrar as réplicas, com atualização a cada 5 s. Coleta métricas e avalia regras a cada 10 s. Os jobs `payment-api` e `receipt-api` usam as portas internas 8082 e 8083. Os dois exporters PostgreSQL usam o job `postgres-exporter`; RabbitMQ expõe métricas pelo plugin nativo, sem um contêiner `rabbitmq-exporter` adicional.

### Métricas disponíveis

| Área | Séries usadas no projeto | Leitura |
|---|---|---|
| HTTP | `http_server_requests_seconds_count`, `_bucket`, `_sum` | Taxa, erros e distribuição de latência |
| JVM | `jvm_memory_used_bytes`, `jvm_memory_max_bytes`, `jvm_threads_live_threads` | Heap e threads por réplica |
| Processo | `process_cpu_usage`, `process_uptime_seconds` | CPU e tempo desde a inicialização |
| Hikari | `hikaricp_connections_active`, `_max`, `_pending` | Uso e espera no pool |
| Outbox | `payment_outbox_pending`, `payment_outbox_oldest_pending_seconds`, `payment_outbox_publish_failures_total` | Trabalho aguardando publicação e tentativas com falha |
| RabbitMQ | `rabbitmq_detailed_queue_messages`, `rabbitmq_detailed_queue_consumers` | Acúmulo e consumidores das filas |
| PostgreSQL | `pg_up`, `pg_stat_database_xact_commit`, `pg_stat_database_numbackends` | Coleta, transações e conexões |

Os gauges do outbox são lidos por cada réplica a partir da mesma tabela. O total pendente é obtido com `max`, evitando contar duas vezes a mesma pendência. IDs de pagamento e trace pertencem à investigação individual e não são labels das métricas.

## 5. Logs e traces por OTLP

O agente OpenTelemetry faz parte da imagem de cada API e é ativado por `JAVA_TOOL_OPTIONS`. As aplicações enviam logs e traces a `http://alloy:4318`, usando `http/protobuf`. A coleta de métricas do agente está desativada; Micrometer já fornece o endpoint Prometheus.

Alloy aplica limite de memória, agrupa envios e encaminha logs para Loki e traces para Tempo. As filas de exportação são finitas e ficam em memória. Uma indisponibilidade prolongada da coleta pode perder telemetria, ainda que o evento de negócio continue persistido no outbox.

No Loki, `service_name` identifica o serviço e `trace_id` é metadata estruturada. As consultas atuais não dependem de um JSON de Logback extraído da linha. Logs de Nginx, PostgreSQL e RabbitMQ permanecem no console Docker:

```powershell
docker compose logs --tail 100 nginx-lb postgres-payments postgres-receipts rabbitmq
docker compose logs --tail 100 alloy loki tempo
```

O contexto W3C é salvo no outbox junto da intenção de publicação. Quando o relay executa em outra thread, restaura esse contexto para manter a relação entre HTTP, publicação AMQP e processamento no Receipt. O `traceId` serve para rastreamento; a deduplicação do consumidor usa o `eventId`.

## 6. Regras e notificações

As regras ficam em [`prometheus/alert.rules.yml`](../prometheus/alert.rules.yml). Prometheus calcula as expressões e controla o estado pendente/ativo. Alertmanager agrupa e encaminha os alertas a `alert-webhook-sink`, que registra notificações locais, incluindo `firing` e `resolved`.

| Alerta | Condição no laboratório |
|---|---|
| `ReplicasPaymentInsuficientes` | Menos de duas réplicas coletadas, inclusive ausência total de alvos, por 30 s |
| `ReplicasReceiptInsuficientes` | Mesma condição para Receipt |
| `RabbitMQIndisponivel` | Endpoint de métricas do broker sem scrape por 30 s |
| `OutboxPaymentPendente` | Pendências de publicação por 2 min |
| `OutboxPaymentAtrasado` | Idade da pendência acima de 60 s por 1 min |
| `ReciboNaDlq` | Mensagem na DLQ por 30 s |

Há também regras para erros HTTP, latência, CPU, heap e pool. Uma condição verdadeira precisa permanecer ativa durante o `for`; o envio ainda passa pela janela de agrupamento do Alertmanager. O [runbook](04-runbook-observabilidade.md) descreve como investigar cada grupo de sintomas.

## 7. Verificação automatizada e encerramento

Com Python 3.11+ e PowerShell 7 disponíveis no host:

```powershell
./scripts/verify-lab.ps1 -Python python
```

O script cria um projeto descartável com portas livres, compila/testa as APIs, executa as collections, provoca falhas, verifica a jornada correlacionada, os alertas e as consultas dos painéis. No final, remove somente os recursos desse projeto. Relatórios públicos ficam em `.validation/aula-verify-.../`; `private/` contém environment resolvido e respostas brutas e não deve ser publicado.

Para encerrar o ambiente usado manualmente:

```powershell
docker compose down
```

Os volumes são preservados. A retenção configurada é 24 h para Prometheus e Loki, 1 h para Tempo e 24 h para Alertmanager; Prometheus também limita o armazenamento a 512 MB. A remoção física dos dados tem atraso de compactação. Esses limites e os volumes locais não substituem uma política de backup.

Referências: [Docker Compose](https://docs.docker.com/reference/cli/docker/compose/up/), [Spring Boot Actuator](https://docs.spring.io/spring-boot/4.1/reference/actuator/index.html), [OpenTelemetry Java](https://opentelemetry.io/docs/zero-code/java/agent/) e [Loki com OTLP](https://grafana.com/docs/loki/latest/send-data/otel/).
