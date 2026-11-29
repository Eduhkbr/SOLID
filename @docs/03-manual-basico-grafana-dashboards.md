# Uso dos painéis no Grafana

Entre em http://localhost:3000 com GRAFANA_USER e GRAFANA_PASSWORD do seu .env. Abra a pasta SOLID. Os arquivos em grafana/provisioning e grafana/dashboards configuram fontes de dados, painéis e links; mudanças duradouras devem ser revisadas no Git.

SOLID Observability apresenta alvos, RED, JVM, Hikari, outbox e filas. SOLID Logs reúne logs das duas APIs. O painel Explore contém consultas editáveis em PromQL, LogQL e TraceQL. Selecione a janela em que a experiência ocorreu. Painel vazio pode indicar falta de tráfego, filtro incorreto ou falha de coleta; não conclua sucesso automaticamente.

No Loki use service_name para selecionar o serviço e trace_id para localizar uma operação. No Tempo abra a operação e navegue para os logs. O [guia principal](../README.md#sinais-e-painéis) contém consultas completas e explica as limitações. Logs de infraestrutura são consultados com docker compose logs.
