"""Prova os sinais reais da jornada e a recuperação de réplica em Compose.

Use somente com projeto descartável da suíte. Não executa consultas em produção.
"""
import argparse
import base64
import datetime as dt
import json
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

p = argparse.ArgumentParser()
p.add_argument('--project', required=True)
p.add_argument('--env-file', type=Path, required=True)
p.add_argument('--evidence-dir', type=Path, required=True)
args = p.parse_args()
if not args.project.startswith('aula-verify-') and args.project != 'aula-obs-check':
    p.error('Use um projeto descartável de verificação.')
repo = Path(__file__).resolve().parents[1]
env = dict(line.split('=', 1) for line in args.env_file.read_text(encoding='utf-8-sig').splitlines()
           if line and not line.startswith('#') and '=' in line)
compose = ['docker','compose','--env-file',str(args.env_file.resolve()),'-p',args.project,'-f',str(repo/'docker-compose.yml')]
results = []
args.evidence_dir.mkdir(parents=True,exist_ok=True)

def dc(*parts):
    r = subprocess.run(compose+list(parts),capture_output=True,text=True,encoding='utf8',errors='replace',timeout=360)
    if r.returncode: raise RuntimeError(r.stderr[-2500:])
    return r.stdout.strip()

def get(port, path, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    h = {'Content-Type':'application/json',**(headers or {})}
    req = urllib.request.Request(f'http://127.0.0.1:{env.get(port,DEFAULT_PORTS[port])}{path}',data=data,headers=h)
    with urllib.request.urlopen(req,timeout=10) as r:
        raw = r.read().decode()
        try: return json.loads(raw)
        except json.JSONDecodeError: return raw

DEFAULT_PORTS={'HTTP_PORT':'18080','PROMETHEUS_PORT':'9090','TEMPO_PORT':'3200','LOKI_PORT':'3100','GRAFANA_PORT':'3000','ALERTMANAGER_PORT':'9093'}

def wait(check,timeout=120):
    end = time.monotonic()+timeout
    last = None
    while time.monotonic()<end:
        try:
            last=check()
            if last: return last
        except (OSError,ValueError,KeyError,RuntimeError) as e: last=str(e)
        time.sleep(2)
    raise AssertionError(f'Condição não atingida: {last}')

def query(expr):
    data=get('PROMETHEUS_PORT','/api/v1/query?'+urllib.parse.urlencode({'query':expr}))
    assert data['status']=='success',data
    return data['data']['result']

def targets():
    wait(lambda: len([x for x in query('up{job=~"payment-api|receipt-api"}') if x['value'][1]=='1'])==4)
    assert len(query('up{job="postgres-exporter"} == 1'))==2
    assert len(query('pg_up == 1'))==2
    assert query('up{job="rabbitmq"} == 1')
    assert query('up{job="rabbitmq-queues"} == 1')
    assert query('hikaricp_connections_max{job=~"payment-api|receipt-api"}')
    (args.evidence_dir/'targets.json').write_text(json.dumps(get('PROMETHEUS_PORT','/api/v1/targets'),indent=2),encoding='utf8')

def golden_path():
    trace=uuid.uuid4().hex
    payment=get('HTTP_PORT','/api/payments',{'paymentMethod':'BOLETO','amount':42.5},
                {'traceparent':f'00-{trace}-0123456789abcdef-01'})
    payment_id=payment['paymentId']
    wait(lambda: isinstance(get('HTTP_PORT','/api/receipts/'+payment_id),dict))
    def full_trace():
        data=get('TEMPO_PORT','/api/traces/'+trace)
        batches=data.get('batches',data.get('resourceSpans',[]))
        services=set()
        count=0
        for batch in batches:
            for a in batch.get('resource',{}).get('attributes',[]):
                if a['key']=='service.name': services.add(a['value'].get('stringValue'))
            for scope in batch.get('scopeSpans',batch.get('instrumentationLibrarySpans',[])):
                count+=len(scope.get('spans',[]))
        if {'payment-api','receipt-api'}<=services and count>=5: return data
    data=wait(full_trace)
    (args.evidence_dir/'trace.json').write_text(json.dumps(data,indent=2),encoding='utf8')
    for service in ('payment-api','receipt-api'):
        expr='{service_name="'+service+'"} | trace_id="'+trace+'"'
        def correlated_logs():
            logs=get('LOKI_PORT','/loki/api/v1/query_range?'+urllib.parse.urlencode({'query':expr,'limit':100,'since':'15m'}))
            return logs if logs.get('data',{}).get('result') else None
        logs=wait(correlated_logs)
        (args.evidence_dir/(service+'-correlated-logs.json')).write_text(json.dumps(logs,indent=2),encoding='utf8')
    wait(lambda: query('http_server_requests_seconds_bucket{job="payment-api",uri="/api/payments"}'))
    assert query('payment_outbox_pending')
    (args.evidence_dir/'golden-path.json').write_text(json.dumps({'paymentId':payment_id,'traceId':trace},indent=2),encoding='utf8')

def dashboards():
    auth=base64.b64encode(f"{env['GRAFANA_USER']}:{env['GRAFANA_PASSWORD']}".encode()).decode()
    headers={'Authorization':'Basic '+auth}
    for uid in ('prometheus','loki','tempo','alertmanager'):
        assert get('GRAFANA_PORT','/api/datasources/uid/'+uid,headers=headers)['uid']==uid
    for uid in ('solid-observability-main','solid-logs-loki','solid-explore-examples'):
        assert get('GRAFANA_PORT','/api/dashboards/uid/'+uid,headers=headers)['dashboard']['uid']==uid

def balance_and_dns():
    hosts={get('HTTP_PORT','/api/payments/host') for _ in range(12)}
    assert len(hosts)==2,hosts
    # Recriação muda IP/hostname: o upstream precisa se atualizar sem reload.
    dc('up','-d','--no-deps','--force-recreate','--wait','--wait-timeout','360','payment-api')
    new=wait(lambda: {get('HTTP_PORT','/api/payments/host') for _ in range(8)} if len({get('HTTP_PORT','/api/payments/host') for _ in range(8)})==2 else None)
    assert hosts.isdisjoint(new),(hosts,new)

def replica_alert():
    def notifications():
        return json.loads(dc('exec','-T','alert-webhook-sink','python','-c',
            'import urllib.request; print(urllib.request.urlopen("http://localhost:8080/notifications").read().decode())'))
    def previous_cycle_finished():
        if query('ALERTS{alertname="ReplicasPaymentInsuficientes",alertstate="firing"}'):
            return False
        previous=[n for n in notifications() if any(a.get('labels',{}).get('alertname')=='ReplicasPaymentInsuficientes' for a in n.get('alerts',[]))]
        return not previous or previous[-1].get('status')=='resolved'
    # Prometheus pode já ter resolvido enquanto o Alertmanager ainda agrupa o envio.
    wait(previous_cycle_finished,150)
    baseline=len(notifications())
    def received(status):
        # Só notificações desta experiência: cenários anteriores também param APIs.
        return any(n.get('status')==status and any(a.get('labels',{}).get('alertname')=='ReplicasPaymentInsuficientes' for a in n.get('alerts',[])) for n in notifications()[baseline:])
    try:
        dc('up','-d','--no-deps','--scale','payment-api=1','payment-api')
        wait(lambda: received('firing'),150)
        wait(lambda: get('HTTP_PORT','/api/payments/host'))
    finally:
        dc('up','-d','--no-deps','--scale','payment-api=2','--wait','--wait-timeout','360','payment-api')
    wait(lambda: received('resolved'),150)
    (args.evidence_dir/'notifications.json').write_text(json.dumps(notifications(),indent=2),encoding='utf8')

def notification_grouping():
    # Este cenário testa o roteamento do Alertmanager; a regra real é testada acima.
    now=dt.datetime.now(dt.timezone.utc)
    alert_name='AulaAgrupamento'+uuid.uuid4().hex[:8]
    def stamp(value): return value.isoformat().replace('+00:00','Z')
    def payload(ends):
        return [{'labels':{'alertname':alert_name,'job':'aula-probe','severity':'warning','instance':instance},
                 'annotations':{'summary':'Teste local de agrupamento'},'startsAt':stamp(now),'endsAt':stamp(ends)}
                for instance in ('replica-1','replica-2')]
    def notifications(status):
        raw=dc('exec','-T','alert-webhook-sink','python','-c',
            'import urllib.request; print(urllib.request.urlopen("http://localhost:8080/notifications").read().decode())')
        return [n for n in json.loads(raw) if n.get('status')==status and
                n.get('groupLabels',{}).get('alertname')==alert_name and
                {a['labels']['instance'] for a in n.get('alerts',[])}=={'replica-1','replica-2'}]
    try:
        get('ALERTMANAGER_PORT','/api/v2/alerts',payload(now+dt.timedelta(minutes=5)))
        wait(lambda:notifications('firing'))
    finally:
        resolved_at=dt.datetime.now(dt.timezone.utc)
        get('ALERTMANAGER_PORT','/api/v2/alerts',payload(resolved_at))
    def resolved_notification():
        # Clientes da API devem reenviar a resolução, como faz o Prometheus,
        # até a entrega. Um POST isolado não garante a notificação de recuperação.
        # https://prometheus.io/docs/alerting/latest/alerts_api/
        get('ALERTMANAGER_PORT','/api/v2/alerts',payload(resolved_at))
        return notifications('resolved')
    resolved=wait(resolved_notification,150)
    (args.evidence_dir/'grouped-notifications.json').write_text(json.dumps(resolved,indent=2),encoding='utf8')

try:
    for name,action in [('alvos das quatro réplicas e infraestrutura',targets),('pagamento recibo métricas logs e trace correlacionados',golden_path),('datasources e dashboards provisionados',dashboards),('balanceamento e DNS após recriação',balance_and_dns),('alerta real de réplica firing e resolved',replica_alert),('notificação agrupada de duas instâncias e resolved',notification_grouping)]:
        start=time.monotonic()
        try:
            action()
            results.append({'scenario':name,'status':'passed','seconds':round(time.monotonic()-start,2)})
            print('PASS '+name,flush=True)
        except Exception as e:
            results.append({'scenario':name,'status':'failed','error':str(e)})
            raise
finally:
    (args.evidence_dir/'observability.json').write_text(json.dumps({'project':args.project,'timestamp':dt.datetime.now(dt.timezone.utc).isoformat(),'scenarios':results},ensure_ascii=False,indent=2),encoding='utf8')
