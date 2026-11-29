# Atividade de diagnóstico de pagamentos

Em duplas, escolha broker parado ou Receipt parado. Antes de executar, registre o que espera encontrar na resposta HTTP, no outbox, na fila e na consulta do comprovante. Use somente dados fictícios e o laboratório local.

Siga os comandos completos do [README](../README.md#réplicas-e-falhas), criando um pagamento durante a parada e guardando paymentId. Consulte os sinais, restaure o componente e confira o mesmo comprovante após recuperar. Não repita o POST para buscar um recibo nem limpe filas, outbox ou volumes.

Entregue o cenário, comandos, paymentId, janela de tempo, consultas e evidências antes/depois. Explique onde a operação esperou e por que os sinais sustentam sua conclusão. A avaliação considera coerência da hipótese, distinção das fronteiras, uso correto dos sinais e verificação da recuperação. É uma proposta do professor, sem rubrica institucional presumida.
