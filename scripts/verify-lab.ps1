param(
    [string]$Project = ('aula-verify-' + [guid]::NewGuid().ToString('N').Substring(0,8)),
    [string]$Python = 'python3',
    [switch]$KeepResources,
    [switch]$SkipBuild
)
$ErrorActionPreference = 'Stop'
if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) { throw "Python não encontrado: $Python" }
if ($Project -notmatch '^aula-verify-[a-z0-9-]+$') { throw 'Use prefixo aula-verify- e somente letras minúsculas, números e hífens.' }
$repo = Split-Path $PSScriptRoot -Parent
$evidence = Join-Path $repo ".validation/$Project"
New-Item -ItemType Directory -Force $evidence | Out-Null
$envFile = Join-Path $evidence 'test.env'
Copy-Item (Join-Path $repo '.env.example') $envFile
Add-Content $envFile "`nPAYMENT_IMAGE=aula-payment:$Project`nRECEIPT_IMAGE=aula-receipt:$Project"
# Escolhe portas livres no host para não disputar com o ambiente da aula.
# Mantém os listeners reservados até selecionar todas, evitando repetições.
$listeners = @()
try {
    foreach ($key in @('HTTP_PORT','GRAFANA_PORT','PROMETHEUS_PORT','ALERTMANAGER_PORT','LOKI_PORT','TEMPO_PORT','RABBITMQ_MANAGEMENT_PORT')) {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
        $listener.Start()
        $listeners += $listener
        $port = $listener.LocalEndpoint.Port
        $content = [IO.File]::ReadAllText($envFile)
        $content = [regex]::Replace($content, "(?m)^${key}=.*$", "${key}=$port")
        [IO.File]::WriteAllText($envFile, $content)
    }
} finally {
    foreach ($listener in $listeners) { $listener.Stop() }
}
$base = @('compose','--env-file',$envFile,'-p',$Project,'-f',(Join-Path $repo 'docker-compose.yml'))
$testArgs = $base + @('-f',(Join-Path $repo 'compose.tests.yml'))
function Invoke-Docker([string[]]$Arguments) {
    & docker @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Docker falhou: $($Arguments[0..1] -join ' ')" }
}
# Nunca adotar um projeto de outra execução, nem sobrescrever seus dados.
$existing = & docker ps -aq --filter "label=com.docker.compose.project=$Project"
if ($LASTEXITCODE -ne 0) { throw 'Docker Engine inacessível. A suíte não pode ser aprovada sem executá-lo.' }
if ($existing) { throw 'Já existem contêineres com esse projeto. Escolha outro identificador.' }
$existingVolumes = & docker volume ls -q --filter "label=com.docker.compose.project=$Project"
if ($LASTEXITCODE -ne 0) { throw 'Não foi possível conferir os volumes existentes.' }
$existingNetworks = & docker network ls -q --filter "label=com.docker.compose.project=$Project"
if ($LASTEXITCODE -ne 0) { throw 'Não foi possível conferir as redes existentes.' }
if ($existingVolumes -or $existingNetworks) { throw 'Já existem volumes ou redes com esse projeto. Escolha outro identificador para preservar seus dados.' }
try {
    Invoke-Docker ($base + @('config','--quiet'))
    Invoke-Docker ($base + @('run','--rm','--no-deps','--entrypoint','/bin/promtool','prometheus','check','rules','/etc/prometheus/alert.rules.yml'))
    Invoke-Docker ($base + @('run','--rm','--no-deps','--entrypoint','/bin/promtool','prometheus','test','rules','/etc/prometheus/tests/alert.rules.test.yml'))
    Invoke-Docker ($base + @('run','--rm','--no-deps','alloy','validate','/etc/alloy/config.alloy'))
    if (-not $SkipBuild) {
        Invoke-Docker ($base + @('build','payment-api'))
        Invoke-Docker ($base + @('build','receipt-api'))
    }
    Invoke-Docker ($base + @('up','-d','--wait','postgres-payments','postgres-receipts'))
    # Sequenciais: as suítes usam bancos exclusivos desta execução e limpam fixtures.
    Invoke-Docker ($testArgs + @('run','--rm','payment-tests'))
    Invoke-Docker ($testArgs + @('run','--rm','receipt-tests'))
    Invoke-Docker ($base + @('up','-d','--no-build','--wait','--wait-timeout','360'))
    & $Python (Join-Path $PSScriptRoot 'verify_lab.py') --project $Project --env-file $envFile --evidence-dir $evidence
    if ($LASTEXITCODE -ne 0) { throw 'Regressão funcional reprovada; consulte runtime.json.' }
    & $Python (Join-Path $PSScriptRoot 'verify_postman.py') --project $Project --env-file $envFile --evidence-dir $evidence
    if ($LASTEXITCODE -ne 0) { throw 'Collections reprovadas; consulte newman.json.' }
    & $Python (Join-Path $PSScriptRoot 'verify_observability.py') --project $Project --env-file $envFile --evidence-dir $evidence
    if ($LASTEXITCODE -ne 0) { throw 'Observabilidade reprovada; consulte observability.json.' }
    & $Python (Join-Path $PSScriptRoot 'verify_presentation.py') --project $Project --env-file $envFile --evidence-dir $evidence
    if ($LASTEXITCODE -ne 0) { throw 'Demonstração de painéis reprovada; consulte presentation.json.' }
} finally {
    if (-not $KeepResources) {
        # O nome exclusivo identifica exatamente os volumes descartáveis desta suíte.
        # Ativar o perfil também no down inclui seu volume Maven na limpeza.
        Invoke-Docker ($testArgs + @('--profile','tests','down','--volumes','--remove-orphans'))
        if (-not $SkipBuild) { & docker image rm "aula-payment:$Project" "aula-receipt:$Project" }
    }
}
Write-Output "Suíte aprovada. Evidências: $evidence"
