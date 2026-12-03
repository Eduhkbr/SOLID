# Orquestração e observabilidade de aplicações Spring Boot

Laboratório local com Java 25, Spring Boot 4.1.2, PostgreSQL 17, RabbitMQ, duas réplicas de cada API e Nginx. Payment grava pagamentos fictícios e um outbox transacional; Receipt consome eventos e produz comprovantes. Prometheus coleta métricas; as APIs enviam logs e traces OTLP ao Alloy, que encaminha para Loki e Tempo. Grafana reúne as consultas. O Alertmanager envia notificações para um receptor local.

## Documentação

O diretório [`@docs/`](@docs/README.md) reúne os capítulos de implantação, interfaces web, Grafana, diagnóstico, exercícios e análise com SonarQube Cloud. As consultas e práticas seguem a configuração atual do projeto.

## Preparar e executar

Use Docker Desktop com Engine Linux/WSL2 e Docker Compose com `up --wait`. Reserve aproximadamente 10 GB de RAM para o Docker, além do Windows, e espaço para imagens e dependências do primeiro build. O limite somado dos serviços em execução é inferior a 8 GB; builds/testes precisam de margem adicional. Isso orienta a preparação do laboratório, não estima capacidade de produção. O build contém JDK 25 e Maven; o host não precisa instalá-los.

No PowerShell, dentro deste repositório, copie o exemplo somente se ainda não houver `.env`:

```powershell
Copy-Item .env.example .env
docker compose config --quiet
docker compose build payment-api receipt-api
docker compose up -d --wait --wait-timeout 360
docker compose ps
```

O exemplo contém credenciais fictícias. Não use dados financeiros reais. A API não implementa autenticação de negócio; todas as portas publicadas ficam em `127.0.0.1`. `.env` não é um cofre: quem administra o Docker pode consultar a configuração. Banco, AMQP, exporters, Actuator e receptor OTLP não publicam portas no host.

| Interface | Endereço padrão | Acesso |
|---|---|---|
| Entrada HTTP das APIs | http://localhost:18080 | Simulador local sem autenticação |
| Grafana | http://localhost:3000 | GRAFANA_USER e GRAFANA_PASSWORD do .env |
| Prometheus | http://localhost:9090 | Local sem autenticação |
| RabbitMQ Management | http://localhost:15672 | RABBITMQ_USER e RABBITMQ_PASS do .env |
| Alertmanager | http://localhost:9093 | Local sem autenticação |
| Loki API | http://localhost:3100 | Local sem autenticação |
| Tempo API | http://localhost:3200 | Local sem autenticação |

Se uma porta estiver ocupada ou reservada pelo Windows, altere sua variável no `.env` e use esse valor no navegador e nos comandos. Escolhemos 18080 para evitar a reserva de 8080 encontrada neste ambiente. Scripts de inicialização PostgreSQL e credenciais iniciais RabbitMQ só se aplicam a dados novos. Alterar `.env` não muda contas já existentes em volumes persistentes.

## Uma operação completa

```powershell
$body = @{ paymentMethod = "BOLETO"; amount = 42.50 } | ConvertTo-Json
$p = Invoke-RestMethod -Method Post -Uri "http://localhost:18080/api/payments" -ContentType "application/json" -Body $body
$p.paymentId
Invoke-RestMethod -Uri "http://localhost:18080/api/receipts/$($p.paymentId)"
```

O recibo é assíncrono; se ainda não existir, repita o GET após uma breve espera. O POST não possui chave de idempotência HTTP: repetir uma criação com resultado desconhecido pode criar outro pagamento.

Cada método tem validação: valores positivos, até duas casas decimais, campos obrigatórios e rejeição de campos incompatíveis. Dados de cartão ficam restritos à validação do simulador e não são persistidos nem publicados. O pagamento inicia em PENDING. BOLETO e CREDIT_CARD admitem um estorno para REFUNDED; PIX não admite estorno neste exemplo. Não há liquidação financeira real.

Pagamento e evento são gravados na mesma transação. O relay exige confirm e ausência de retorno sem rota, reserva eventos com proteção contra tentativas antigas e usa backoff. Receipt deduplica eventId e grava seu efeito na mesma transação PostgreSQL; versão e locks protegem contra regressão de estado e concorrência entre JVMs. Entrega pelo menos uma vez exige essas proteções. Confirmação do broker não confirma processamento do recibo. A fila principal não expira o backlog; falhas esgotadas seguem para DLQ com confirmação.

## Réplicas e falhas

Para usar o Postman, importe as três collections e o environment de [`postman/`](postman/README.md). Há testes de contratos, uma jornada correlacionada nas ferramentas e pastas de falhas com comandos Docker completos.

```powershell
1..6 | ForEach-Object { curl.exe -s http://localhost:18080/api/payments/host }
docker compose up -d --scale payment-api=1 payment-api
docker compose up -d --scale payment-api=2 --wait --wait-timeout 360 payment-api
docker compose stop rabbitmq
docker compose start rabbitmq
docker compose stop receipt-api
docker compose start receipt-api
docker compose exec rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged consumers
```

Faça uma experiência de cada vez e crie um pagamento durante a parada, guardando paymentId. Broker parado mantém o evento no outbox; consumidor parado pode manter mensagens na fila. Consulte o mesmo recibo após recuperar. Veja a [atividade do aluno](@docs/05-exercicios.md).

O Nginx usa DNS dinâmico e detecção passiva. Uma mudança pode causar erro transitório até a atualização do DNS/detecção; não há garantia de zero erro durante substituição de processos. GET pode seguir a outra réplica; não forçamos retry de POST já enviado. Duas réplicas neste host não protegem contra falha do host. Nginx, cada banco e RabbitMQ continuam sendo instâncias únicas.

O healthcheck marca o estado do contêiner e permite aguardar prontidão com `up --wait`. Ele não reinicia automaticamente um processo só porque ficou `unhealthy`. A política `restart` das APIs atua na saída do processo, respeitando uma parada manual.

## Sinais e painéis

Os painéis SOLID Observability, SOLID Logs e Explore ficam provisionados na pasta SOLID do Grafana. Prometheus coleta a cada 10 s e atualiza descoberta DNS a cada 5 s. Histogramas HTTP permitem somar buckets das réplicas antes do p95; não faça média dos percentis. Consultas RED filtram as rotas de API para não diluir sinais com sondas e scrapes.

Alloy recebe OTLP na rede interna, sem socket Docker. Loki usa `service_name` como label e `trace_id` como metadata estruturada. O contexto do trace fica no outbox e é restaurado no relay, para alcançar o consumidor. Nginx não gera spans nesta aula. Logs de infraestrutura permanecem no console: `docker compose logs --tail 100 nginx-lb rabbitmq postgres-payments postgres-receipts`.

Consultas de métricas:

```promql
up{job=~"payment-api|receipt-api"}
max(payment_outbox_pending)
max(payment_outbox_oldest_pending_seconds)
rabbitmq_detailed_queue_messages{queue="payment.receipt.queue"}
```

As réplicas leem o mesmo outbox: somar seus gauges duplica o total. Consultas Loki no Grafana:

```logql
{service_name="payment-api"}
{service_name="receipt-api"}
{service_name="payment-api"} | severity_text="ERROR"
```

Abra um trace no Tempo e siga para os logs. Para filtrar manualmente, use `{service_name="payment-api"} | trace_id="ID_DO_TRACE"`, substituindo pelo ID real. Não transforme identificadores de operações em labels indexadas.

Os alertas têm [procedimentos de diagnóstico](@docs/04-runbook-observabilidade.md). A regra de réplicas espera duas instâncias e também detecta ausência total de alvos. Um alvo sem scrape não prova indisponibilidade do negócio. O receiver local permite inspecionar firing e resolved sem canais externos.

## Executar a verificação completa

Requisitos adicionais: Python 3.11+ e PowerShell 7. Informe o nome do seu executável Python:

```powershell
./scripts/verify-lab.ps1 -Python python
```

A suíte cria projeto e portas exclusivos; executa validações de Compose, Alloy e todas as regras; compila/testa com JDK 25; usa PostgreSQL real; inicia réplicas e testa HTTP, mensagens, falhas, recuperação, persistência, encerramento gracioso, métricas, logs e traces. Executa os mesmos JSON do Postman pelo Newman, inclusive as fases de falha e recuperação. Consulta cada target dos dashboards pelo Grafana, testa atalhos Explore e as consultas provisionadas de Tempo para logs. Confere também o alerta real de perda de réplica, até a notificação resolved. Os relatórios ficam em `.validation/aula-verify-...` e nos `target/*-reports` das APIs. Consulte `newman.json`, `presentation.json`, `observability.json` e `runtime.json`; a presença de um teste não é evidência de aprovação. Credenciais e relatórios brutos do Newman permanecem em `private/`, excluído do artefato público do CI.

O script remove somente seus próprios containers, redes, volumes descartáveis e imagens das APIs criadas naquela execução. `-KeepResources` preserva o cenário para diagnóstico deliberado. Não use o mesmo nome de projeto em execuções concorrentes. Não execute a suíte em volumes com dados que deseja preservar.

## Retenção e encerramento

Prometheus retém 24 h com limite de dados de 512 MB; Loki, 24 h; Tempo, 1 h. A limpeza tem atraso e retenção não é cota rígida de disco. Docker rotaciona logs em três arquivos de 10 MB por container. Filas de exportação têm tamanho finito e ficam em memória; parada prolongada dos backends pode perder telemetria. Amostragem 100% é escolha didática de baixo volume.

```powershell
docker compose down
```

Esse encerramento preserva volumes. Não use `docker system prune` nem `down --volumes` como rotina. Volumes persistentes não substituem backups e restauração testada. TLS, autenticação, rotação de segredos, redundância entre hosts, capacidade e SLO de produção exigem trabalho próprio.

## Referências

Consulte as [fontes e links úteis](@docs/06-referencias.md). Os Dockerfiles e arquivos de infraestrutura mantêm comentários para leitura em aula. Imagens têm versão e digest fixados: a tag identifica a versão de forma legível; o digest identifica a revisão do conteúdo. O agente tem checksum publicado verificado durante o build.
