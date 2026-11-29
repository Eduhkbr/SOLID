# Implantação do laboratório de observabilidade

Esta revisão usa Java 25, Spring Boot 4.1.2 e a configuração versionada no [guia principal](../README.md). Siga ali a preparação, os comandos completos, os requisitos e as portas. Não use os comandos de versões anteriores da aula.

## Caminho da operação

Nginx distribui chamadas entre duas réplicas Payment. Pagamento e outbox usam a mesma transação PostgreSQL. O relay publica após o commit, aguarda confirmação e trata retorno sem rota. RabbitMQ entrega a uma réplica Receipt, que registra eventId e recibo na mesma transação local. As versões impedem aplicar estado antigo. Não há transação única entre os dois bancos.

## Caminho da telemetria

Prometheus consulta Actuator e exporters. O plugin Prometheus nativo do RabbitMQ fornece métricas do broker e das filas. As APIs usam o agente OpenTelemetry 2.33.1, obtido com checksum verificado, e enviam logs/traces OTLP para Alloy. Alloy aplica limite de memória e lote, envia logs para Loki por OTLP HTTP e traces para Tempo. Nenhum coletor monta o socket Docker.

Loki recebe logs das APIs; logs do banco, broker e gateway ficam em docker compose logs. A metadata trace_id permite correlação sem indexar uma identidade por operação. O contexto atravessa o outbox e a mensagem. Grafana consulta os backends e oferece navegação de traces para logs. O Nginx não é instrumentado com spans.

## Falha e recuperação

Compare [os dois cenários do exercício](../docs/atividade-aluno.md). Use os [runbooks](../docs/runbooks.md) e confira a operação original depois da recuperação. A [suíte](../scripts/verify-lab.ps1) prova chegada dos sinais e ciclo de alerta, além das jornadas funcionais. Os limites e retenções são do laboratório, não de produção.

As [referências anteriores e novas](../docs/referencias.md) continuam disponíveis para aprofundamento.
