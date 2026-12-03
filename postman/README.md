# Collections da aula

Os arquivos estão no formato **Postman Collection v2.1**, importável no Postman e executável no Newman. Cada requisição tem objetivo, variáveis e testes. O environment contém apenas exemplos fictícios de acesso local.

Os comandos deste guia são executados na raiz do [repositório de código da aula](https://github.com/Eduhkbr/SOLID/pull/6), branch `aula/orquestracao-observabilidade-mensageria`. No acervo do professor, esse checkout é `materiais/aulas/repo-work-pr6-fix/`; a pasta de materiais e slides é um diretório diferente.

## Importar e executar no Postman

1. Em **Import**, selecione os três arquivos `*.postman_collection.json` e `Aula-local.postman_environment.json` desta pasta.
2. Selecione o environment **Aula local — exemplos fictícios**. Ajuste URLs e credenciais se seu `.env` difere do exemplo. As URLs publicadas usam `localhost`; o nome do serviço Docker só funciona dentro da rede do projeto.
3. Com a stack saudável e duas réplicas por API, execute **01-API-Payment-Receipt** com **Run collection**, uma iteração, na ordem original. A collection cria IDs próprios; não precisa copiar IDs de outra aula.
4. Execute **02-Observabilidade**, também inteira e na ordem original. O POST gera um `traceId` W3C próprio; as próximas leituras usam essa identidade para encontrar o recibo, os logs e o trace.
5. Para **03-Experimentos-Falhas**, execute uma pasta de cada vez, alternando os comandos Docker da tabela abaixo. No Runner, habilite **Keep variable values** para preservar os IDs entre execuções. A suíte automática exporta esse estado para um arquivo privado.

As repetições automáticas dos GETs funcionam em **Run/Runner/Newman**. **Send** executa uma requisição isolada e não segue `setNextRequest`: nesse modo, aguarde e repita o GET manualmente. Um POST repetido pode criar outro pagamento; nunca o repita para procurar um recibo.

O simulador admite BOLETO, CREDIT_CARD e PIX. Somente BOLETO e CREDIT_CARD admitem estorno nesta regra didática. Não há cobrança financeira real. Os números de cartão dos testes são fictícios; não coloque dados reais no Postman.

## O que cada collection verifica

| Collection | Conteúdo |
|---|---|
| 01 — API | Gateway, identidades de réplicas, criação/consulta/recibo dos três métodos, estorno permitido/proibido/repetido, precisão monetária, campos incompatíveis, JSON/UUID inválidos, recursos ausentes e Actuator não publicado |
| 02 — Observabilidade | Prontidão das ferramentas; uma jornada própria; scrapes das quatro réplicas; PostgreSQL/RabbitMQ; histogramas, p95, JVM, Hikari e outbox; logs de ambas as APIs pelo mesmo trace; TraceQL; dashboards/datasources e leitura dos backends através do Grafana; regras carregadas e consumidores da fila |
| 03 — Falhas | Broker parado/recuperado, Receipt parado/recuperado e redução/restauração de réplica, com persistência de IDs e consultas limitadas por prazo |

As verificações de erro aceitam o status **esperado pelo contrato**, por exemplo 400 para uma entrada inválida. Um teste negativo aprovado não significa que a chamada deveria retornar 200.

## Experimentos da collection 03

Execute os comandos na raiz do repositório, no PowerShell, com o mesmo `.env` e projeto da sua aula. Faça uma experiência por vez. As ações alteram temporariamente a disponibilidade do laboratório.

| Antes da pasta | Comando completo |
|---|---|
| 01 Broker parado | `docker compose stop rabbitmq` |
| 02 Broker recuperado | `docker compose start rabbitmq` |
| 03 Receipt parado | `docker compose stop receipt-api` |
| 04 Receipt recuperado | `docker compose start receipt-api` |
| 05 Réplica reduzida | `docker compose up -d --scale payment-api=1 payment-api` |
| 06 Réplica restaurada | `docker compose up -d --scale payment-api=2 --wait --wait-timeout 360 payment-api` |

Quando RabbitMQ para, Payment ainda consegue gravar a intenção no outbox. Quando Receipt para, seu consumidor **e sua API HTTP** param juntos: o GET pelo gateway pode responder 502/504. A fila mostra a mensagem esperando. Depois da recuperação, a prova é o recibo do **mesmo** pagamento, não um POST novo.

Os alertas têm janelas de avaliação e de envio: não espere uma notificação no mesmo instante do comando. O teste de réplica observa a regra real. A verificação de `firing/resolved` e de agrupamento no webhook é feita também pelo verificador Python; esse receptor não publica uma porta no host.

## Executar tudo automaticamente, em isolamento

Requisitos: Docker Desktop Linux/WSL2, PowerShell 7 e Python 3.11+. Dentro do repositório:

```powershell
./scripts/verify-lab.ps1 -Python python
```

O script cria um projeto exclusivo com portas livres, compila/testa as APIs, executa as três collections pelo **Newman 6.2.3 em Node 24 LTS**, provoca/restaura as falhas e verifica sinais, consultas dos painéis, atalhos Explore e correlação entre ferramentas. A imagem do runner é separada das imagens Java. Não precisa instalar Node, Maven ou Java no computador.

Aguarde o encerramento. A suíte falha se uma asserção falhar, se um backend não responder ou se uma consulta esperada não tiver dados válidos no prazo. Depois remove somente seus recursos descartáveis. Ela não executa limpeza global do Docker. A imagem/cache do runner pode ser reutilizada em outra execução.

Relatórios públicos: `.validation/aula-verify-.../newman.json`, `presentation.json`, `observability.json`, `runtime.json` e `newman.log`. As contagens do Newman incluem GETs repetidos pelo polling. Não confunda quantidade de requisições executadas com quantidade de casos diferentes.

**Não publique `private/`**: ali ficam environment resolvido e relatório bruto do Newman, que podem conter credenciais e respostas. O resumo público guarda resultados de asserções sem headers de autenticação. O workflow exclui explicitamente essa pasta.

## Limites e diagnóstico

- 204 no recibo é ausência neste contrato; pode ser processamento pendente ou ID inexistente. Correlacione o pagamento e o período.
- Um `up=1` comprova scrape, não a conclusão do pagamento. A jornada correlacionada comprova a operação específica exercitada.
- Métricas chegam em scrapes; logs/traces passam por buffers. Os testes aguardam condições observáveis, com prazo máximo.
- Uma consulta de erros pode retornar vazia num cenário saudável; as consultas da jornada devem retornar dados.
- A collection 03 não apaga filas, bindings ou volumes. Duplicatas AMQP, DLQ, concorrência, persistência e encerramento gracioso têm testes específicos em `scripts/verify_lab.py`.
- O laboratório não comprova capacidade de produção, SLO mensal ou disponibilidade entre hosts.
- Preserve os JSON v2.1 do repositório para Newman. Se editar/exportar em versões do Postman que geram collection v3, confira o formato: Newman executa v2.1.

## Referências verificadas em 30/11/2026

- [Workflows e setNextRequest](https://learning.postman.com/docs/tests-and-scripts/running-collections/building-workflows/)
- [Runner e Keep variable values](https://learning.postman.com/docs/tests-and-scripts/running-collections/intro-to-collection-runs/configure-collection-run/)
- [Newman, Postman CLI e formatos de collection](https://learning.postman.com/docs/reference/newman-cli/migrate-to-postman-cli/)
- [Código oficial Newman](https://github.com/postmanlabs/newman)
