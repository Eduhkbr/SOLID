# Referências da aula

Documentação das ferramentas usadas no laboratório e referências de arquitetura e operação. Os arquivos do repositório definem as versões e configurações executáveis.

- [Código da aula e PR 6](https://github.com/Eduhkbr/SOLID/pull/6)
- [Código original da aula feat/lb](https://github.com/Eduhkbr/SOLID/tree/feat/lb)
- [Docker Engine](https://docs.docker.com/engine/)
- [Docker Compose](https://docs.docker.com/compose/)
- [Prometheus conceitos](https://prometheus.io/docs/introduction/overview/)
- [Alertas com Prometheus](https://prometheus.io/docs/alerting/latest/overview/)
- [Exporters Prometheus](https://prometheus.io/docs/instrumenting/exporters/)
- [Micrometer](https://micrometer.io/docs/)
- [Spring Boot Actuator](https://docs.spring.io/spring-boot/4.1/reference/actuator/index.html)
- [Documentação Grafana](https://grafana.com/docs/)
- [Alloy e OpenTelemetry](https://grafana.com/docs/alloy/latest/collect/opentelemetry-to-lgtm-stack/)
- [Loki com OTLP nativo](https://grafana.com/docs/loki/latest/send-data/otel/)
- [Tempo](https://grafana.com/docs/tempo/latest/)
- [Agente OpenTelemetry Java](https://opentelemetry.io/docs/zero-code/java/agent/)
- [Google SRE monitoramento](https://sre.google/sre-book/monitoring-distributed-systems/)
- [Google SRE toil](https://sre.google/sre-book/eliminating-toil/)
- [Google SRE alertas por SLO](https://sre.google/workbook/alerting-on-slos/)
- [Integração PagerDuty e Prometheus](https://www.pagerduty.com/docs/guides/prometheus-integration-guide/)
- [Nginx balanceamento HTTP](https://docs.nginx.com/nginx/admin-guide/load-balancer/http-load-balancer/)
- [Nginx upstream e DNS](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#upstream)
- [Cloudflare algoritmos de balanceamento](https://www.cloudflare.com/pt-br/learning/performance/types-of-load-balancing-algorithms/)
- [RabbitMQ confirmação do consumidor](https://www.rabbitmq.com/tutorials/tutorial-two-java)
- [RabbitMQ confirmações de entrega](https://www.rabbitmq.com/docs/confirms)

## Links do material original

- [https://sonarcloud.io](https://sonarcloud.io)
- [https://sonarcloud.io/documentation](https://sonarcloud.io/documentation)
- [https://docs.sonarqube.org/latest/analysis/scan/sonarscanner-for-maven/](https://docs.sonarqube.org/latest/analysis/scan/sonarscanner-for-maven/)
- [https://prometheus.io/docs/](https://prometheus.io/docs/)
- [https://prometheus.io/docs/alerting/latest/alertmanager/](https://prometheus.io/docs/alerting/latest/alertmanager/)
- [https://docs.spring.io/spring-boot/docs/current/actuator-api/htmlsingle/](https://docs.spring.io/spring-boot/docs/current/actuator-api/htmlsingle/)
- [https://micrometer.io/docs](https://micrometer.io/docs)
- [https://grafana.com/grafana/dashboards/9628](https://grafana.com/grafana/dashboards/9628)
- [https://grafana.com/grafana/dashboards/10991](https://grafana.com/grafana/dashboards/10991)
- [https://grafana.com/grafana/dashboards/10280](https://grafana.com/grafana/dashboards/10280)
- [https://grafana.com/grafana/dashboards](https://grafana.com/grafana/dashboards)

## Consultas e configuração

- [PromQL: funções e histogramas](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Provisionamento Grafana](https://grafana.com/docs/grafana/latest/administration/provisioning/)
- [Metadata estruturada Loki](https://grafana.com/docs/loki/latest/get-started/labels/structured-metadata/)
- [Correlacionar traces e logs](https://grafana.com/docs/grafana/latest/datasources/tempo/configure-tempo-data-source/configure-trace-to-logs/)
- [SonarScanner Maven — documentação atual](https://docs.sonarsource.com/sonarqube-cloud/analyzing-source-code/scanners/sonarscanner-for-maven/)

O dashboard 10280 foi criado para Spring Boot 2.1; requer adaptação de métricas e variáveis para o projeto atual. O [manual Grafana](03-manual-basico-grafana-dashboards.md) descreve a importação e diferencia esses templates dos painéis provisionados. Os antigos endereços SonarCloud/SonarQube acima foram mantidos como referência histórica; use a documentação atual para configuração.
