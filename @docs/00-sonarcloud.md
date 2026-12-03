# Integração com SonarQube Cloud

O SonarQube Cloud, anteriormente chamado SonarCloud, analisa o código-fonte e importa relatórios de cobertura. Os testes continuam sendo executados pelo Maven; o scanner envia os resultados para análise. Um job concluído e a aprovação do Quality Gate são resultados distintos.

## Configuração do projeto

O workflow está em [`.github/workflows/sonarcloud.yml`](../.github/workflows/sonarcloud.yml). Ele usa JDK Temurin 25, executa `clean verify` em `PaymentSolidApi` e analisa o projeto `Eduhkbr_SOLID`. O token é lido do secret `SONAR_TOKEN` do GitHub Actions.

Os dois `pom.xml` fixam o `sonar-maven-plugin` em `5.2.0.4988`. A configuração existente substitui a necessidade de adicionar outro bloco de plugin. No Payment, a organização é `eduhkbr`, e o JaCoCo produz o relatório XML em `PaymentSolidApi/target/jacoco/jacoco.xml`.

O workflow atual analisa **PaymentSolidApi**. A presença do plugin no Receipt não configura, por si só, uma análise desse segundo módulo. As suítes do laboratório testam as duas APIs.

## Configurar uma cópia do repositório

1. Entre em [SonarQube Cloud](https://sonarcloud.io), vincule a conta GitHub e importe o repositório que será analisado.
2. Anote a organização e a chave atribuídas ao projeto. Em uma cópia própria, atualize `sonar.organization` no POM e `sonar.projectKey` no workflow para os valores dessa conta.
3. Crie um token com permissão para analisar o projeto. No GitHub, abra **Settings → Secrets and variables → Actions** e cadastre `SONAR_TOKEN` como secret.
4. Consulte as instruções de análise por CI do projeto no SonarQube Cloud e evite manter análise automática concorrente com a análise Maven da mesma revisão.
5. Execute o workflow e consulte o resultado da análise e o Quality Gate no SonarQube Cloud.

O token não deve aparecer em `pom.xml`, arquivos de propriedades, comandos salvos ou capturas de tela. O workflow lê a variável de ambiente `SONAR_TOKEN`; o parâmetro antigo `sonar.login` não é necessário.

## Executar com Maven no host

Esta alternativa exige JDK 25, Maven e `SONAR_TOKEN` já definido no ambiente. Para analisar o projeto original, execute na raiz do repositório:

```powershell
Push-Location .\PaymentSolidApi
mvn -B clean verify org.sonarsource.scanner.maven:sonar-maven-plugin:sonar "-Dsonar.projectKey=Eduhkbr_SOLID" "-Dsonar.coverage.jacoco.xmlReportPaths=target/jacoco/jacoco.xml"
Pop-Location
```

Em um fork, substitua a chave e a organização pelos valores cadastrados na própria conta antes da execução. Não há um POM agregador na raiz: o comando Maven deve ser executado dentro do módulo.

## Interpretar os resultados

No GitHub Actions, abra o job **Build and analyze**. Primeiro confira se a compilação e os testes passaram; depois consulte a etapa de análise. No SonarQube Cloud, examine os problemas apontados, a cobertura e o resultado do Quality Gate para a revisão correspondente.

Cobertura ausente exige conferir o arquivo XML e o caminho informado ao scanner. Cobertura de linhas não mede cenários de integração, recuperação do broker ou correlação de telemetria; essas verificações estão na [suíte do laboratório](../scripts/verify-lab.ps1).

| Falha | Verificação |
|---|---|
| Autenticação recusada | Existência do secret, validade e permissão do token no projeto |
| Projeto ou organização incorretos | Correspondência entre chave, organização e conta no SonarQube Cloud |
| Relatório de cobertura ausente | Execução do JaCoCo e existência de `target/jacoco/jacoco.xml` após `verify` |
| Compilação incompatível | JDK 25 selecionado no job e versão Java declarada no POM |
| Análise em fork sem secret | Política de secrets do evento do workflow e configuração da conta proprietária do fork |

Referências: [SonarScanner for Maven](https://docs.sonarsource.com/sonarqube-cloud/analyzing-source-code/scanners/sonarscanner-for-maven/) e [workflow do projeto](../.github/workflows/sonarcloud.yml).
