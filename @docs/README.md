# Documentação do laboratório

O projeto acompanha um pagamento desde a entrada HTTP até a gravação do comprovante. Os capítulos apresentam a arquitetura, a implantação local e a investigação dessa jornada com métricas, logs, traces e alertas.

| Capítulo | Conteúdo |
|---|---|
| [00 — SonarQube Cloud](00-sonarcloud.md) | Análise estática, cobertura e configuração do workflow |
| [01 — Implantação e arquitetura](01-Implantacao_observabilidade.md) | Serviços, redes, persistência, instrumentação e primeira operação |
| [02 — Interfaces web](02-interfaces-web-observabilidade.md) | Endereços, credenciais locais, navegação e consultas por ferramenta |
| [03 — Grafana e dashboards](03-manual-basico-grafana-dashboards.md) | Leitura de painéis, PromQL, LogQL, TraceQL e criação de um painel |
| [04 — Runbook](04-runbook-observabilidade.md) | Diagnóstico, recuperação e confirmação do resultado |
| [05 — Exercícios](05-exercicios.md) | Práticas de arquitetura, coleta, correlação e falhas |
| [06 — Referências](06-referencias.md) | Documentação das ferramentas e dashboards do catálogo |

Os comandos usam **PowerShell**, executado na raiz do repositório, Docker Desktop com Engine Linux/WSL2 e as portas de `.env.example`. A aplicação usa Java 25 e Spring Boot 4.1.2. Java e Maven são executados nos contêineres durante o build; a análise Sonar local é uma alternativa que exige essas ferramentas no host.

As [collections Postman](../postman/README.md) acompanham as práticas. O capítulo 01 contém a preparação do ambiente e o capítulo 05 define a sequência dos experimentos.
