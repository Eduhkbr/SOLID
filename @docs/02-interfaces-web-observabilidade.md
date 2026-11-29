# Interfaces e acesso

As interfaces, portas e credenciais vigentes estão na [tabela do README](../README.md#preparar-e-executar). O Grafana exige as credenciais do .env; Prometheus, Loki, Tempo e Alertmanager estão restritos ao loopback local e não implementam autenticação neste laboratório.

Use http://localhost:18080 para as APIs. O gateway publica somente as rotas de negócio; não publica Actuator nem Swagger. Para verificar readiness e métricas internamente:

```powershell
docker compose exec payment-api curl --fail http://localhost:8082/actuator/health/readiness
docker compose exec payment-api curl --fail http://localhost:8082/actuator/prometheus
docker compose exec receipt-api curl --fail http://localhost:8083/actuator/health/readiness
```

No Prometheus, abra http://localhost:9090/targets. No Grafana, selecione os painéis da pasta SOLID. Ajuste todos os endereços se tiver alterado portas no .env. Use apenas dados fictícios.
