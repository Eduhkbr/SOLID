# Diagnóstico de observabilidade

Os procedimentos vigentes, com comandos completos e critérios de recuperação, estão em [docs/runbooks.md](../docs/runbooks.md). As anotações das regras apontam para esse documento.

Comece pela operação e pelo período. Diferencie atraso no outbox, mensagem na fila, falha de consumo e telemetria ausente. Após intervir, confira o mesmo recibo e acompanhe o alerta até resolved. A [suíte completa](../scripts/verify-lab.ps1) verifica esses cenários em recursos descartáveis.
