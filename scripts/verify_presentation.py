"""Consulta os painéis provisionados pelo backend do Grafana, com dados reais.

Valida também os atalhos Explore e as consultas configuradas em traces-to-logs.
Retorno HTTP 200 com frame vazio/erro não é tratado como prova de funcionamento.
"""
import argparse
import base64
import datetime as dt
import json
import math
from pathlib import Path
import re
import subprocess
import time
import urllib.parse
import urllib.request

p=argparse.ArgumentParser()
p.add_argument('--project',required=True)
p.add_argument('--env-file',type=Path,required=True)
p.add_argument('--evidence-dir',type=Path,required=True)
args=p.parse_args()
if not re.fullmatch(r'aula-verify-[a-z0-9-]+',args.project):p.error('Somente projeto descartável.')
repo=Path(__file__).resolve().parents[1]
env=dict(x.split('=',1) for x in args.env_file.read_text(encoding='utf-8-sig').splitlines() if '=' in x and not x.startswith('#'))
auth=base64.b64encode((env['GRAFANA_USER']+':'+env['GRAFANA_PASSWORD']).encode()).decode()
grafana='http://127.0.0.1:'+env['GRAFANA_PORT']
results=[]

def api(path,body=None):
    request=urllib.request.Request(grafana+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':'Basic '+auth,'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=30) as r:return json.load(r)

def wait(check,timeout=120):
    end=time.monotonic()+timeout
    last=None
    while time.monotonic()<end:
        try:
            last=check()
            if last:return last
        except (OSError,ValueError,KeyError,AssertionError) as e:last=str(e)
        time.sleep(2)
    raise AssertionError('Sem dados válidos no prazo: '+str(last))

def query(target,source,instant=None):
    t={**target,'datasource':source,'intervalMs':10000,'maxDataPoints':300}
    if source['uid']=='prometheus':
        current=bool(target.get('instant',False)) if instant is None else instant
        t.update(instant=current,range=not current,format=target.get('format','time_series'))
    if source['uid']=='loki':t.update(queryType='range',maxLines=100,direction='backward')
    data=api('/api/ds/query',{'from':'now-15m','to':'now','queries':[t]})
    result=data['results'][t['refId']]
    assert not result.get('error'),result
    assert result.get('status',200)<400,result
    frames=result.get('frames',[])
    values=[value for frame in frames for field,column in zip(frame.get('schema',{}).get('fields',[]),frame.get('data',{}).get('values',[])) if field.get('type') not in ('time',) for value in column if value is not None]
    if not values:return None
    if source['uid']=='prometheus' and not any(isinstance(v,(int,float)) and math.isfinite(v) for v in values):return None
    return {'frames':len(frames),'values':len(values)}

def record(name,action,details=None):
    try:
        data=action()
        results.append(dict(check=name,status='passed',details=details,result=data))
        print('PASS apresentação '+name,flush=True)
    except Exception as e:
        results.append(dict(check=name,status='failed',details=details,error=str(e)))
        raise

try:
    for path in sorted((repo/'grafana/dashboards').glob('*.json')):
        local=json.loads(path.read_text(encoding='utf8'))
        # Lê o que o Grafana realmente provisionou, não apenas o arquivo local.
        def current_dashboard():
            data=api('/api/dashboards/uid/'+local['uid'])['dashboard']
            expected={x['id']:x for x in local['panels']}
            if {x.get('id') for x in data['panels']}!=set(expected):return None
            for panel in data['panels']:
                source_panel=expected[panel['id']]
                if panel['title']!=source_panel['title']:return None
                for key in ('unit','color'):
                    value=source_panel.get('fieldConfig',{}).get('defaults',{}).get(key)
                    if value is not None and panel.get('fieldConfig',{}).get('defaults',{}).get(key)!=value:return None
                actual=[(t.get('refId'),t.get('expr')) for t in panel.get('targets',[])]
                wanted=[(t.get('refId'),t.get('expr')) for t in expected[panel['id']].get('targets',[])]
                if actual!=wanted:return None
            return data
        deployed=wait(current_dashboard)
        ids=[panel.get('id') for panel in deployed.get('panels',[])]
        assert all(isinstance(i,int) and i>0 for i in ids) and len(set(ids))==len(ids),ids
        for panel in deployed.get('panels',[]):
            for target in panel.get('targets',[]):
                if target.get('hide'):continue
                source=target.get('datasource') or panel['datasource']
                if source['uid']=='prometheus' and panel.get('type') in ('stat','gauge'):
                    assert target.get('instant') and target.get('range') is False,target
                record(deployed['title']+' / '+panel['title']+' / '+target['refId'],
                       lambda t=target,s=source:wait(lambda:query(t,s)),
                       dict(datasource=source['uid'],expression=target.get('expr')))
        for link in deployed.get('links',[]):
            if '/explore?' not in link.get('url',''):continue
            panes=json.loads(urllib.parse.parse_qs(urllib.parse.urlsplit(link['url']).query)['panes'][0])
            for pane in panes.values():
                for target in pane['queries']:
                    source=target.get('datasource') or {'uid':pane['datasource'],'type':pane['datasource']}
                    record('Atalho Explore / '+link['title'],lambda t=target,s=source:wait(lambda:query(t,s)))
    golden=json.loads((args.evidence_dir/'golden-path.json').read_text(encoding='utf8'))
    tempo=api('/api/datasources/uid/tempo')
    config=tempo['jsonData']['tracesToLogsV2']
    assert config['datasourceUid']=='loki' and config['customQuery']
    mappings={tag['key']:tag['value'] for tag in config.get('tags', [])}
    assert mappings.get('service.name')=='service_name', 'Grafana precisa mapear service.name do span para service_name do Loki.'
    template=config['query']
    assert '${__tags}' in template and '${__trace.traceId}' in template, template
    for service in ('payment-api','receipt-api'):
        expr=template.replace('${__tags}',f'{mappings["service.name"]}="{service}"').replace('${__trace.traceId}',golden['traceId'])
        assert '${' not in expr, expr
        def correlated(expr=expr):
            logs=api('/api/datasources/proxy/uid/loki/loki/api/v1/query_range?'+urllib.parse.urlencode(dict(query=expr,since='15m',limit=100)))
            return {'streams':len(logs['data']['result'])} if logs['data']['result'] else None
        record('Tempo -> logs / '+service,lambda:wait(correlated),dict(query=expr))
    loki=api('/api/datasources/uid/loki')
    fields=loki['jsonData']['derivedFields']
    assert any(f.get('matcherType')=='label' and f.get('matcherRegex')=='trace_id' and f.get('datasourceUid')=='tempo' for f in fields)
    # Prova de ausência exige antes comprovar ingestão do pagamento de cartão.
    # Os valores abaixo são os dados fictícios da própria collection, nunca segredos do usuário.
    raw=json.loads((args.evidence_dir/'private/newman-01.json').read_text(encoding='utf8'))
    card=next(e for e in raw['run']['executions'] if e['item']['name']=='Criar CREDIT_CARD')
    card_id=json.loads(bytes(card['response']['stream']['data']))['paymentId']
    def logs_for(expression):
        return api('/api/datasources/proxy/uid/loki/loki/api/v1/query_range?'+urllib.parse.urlencode(dict(query=expression,since='1h',limit=100)))['data']['result']
    record('Logs do pagamento fictício de cartão chegaram',lambda:wait(lambda:{'streams':len(data)} if (data:=logs_for('{service_name="payment-api"} |= "'+card_id+'"')) else None))
    def no_card_data():
        for expression in ('{service_name=~"payment-api|receipt-api"} |= "4111111111111111"',
                           '{service_name=~"payment-api|receipt-api"} |~ "(?i)cvv.{0,5}123"'):
            assert not logs_for(expression),'Dado fictício de cartão apareceu nos logs'
        return {'matchingStreams':0,'window':'1h','scope':'dados fictícios da collection'}
    record('PAN e CVV fictícios não aparecem nos logs',no_card_data)
    record('Service graph gerado pelo Tempo',lambda:wait(lambda:query({'refId':'A','expr':'traces_service_graph_request_total > 0'},{'uid':'prometheus','type':'prometheus'},True)))
    compose=['docker','compose','--env-file',str(args.env_file.resolve()),'-p',args.project,'-f',str(repo/'docker-compose.yml')]
    def queues():
        r=subprocess.run(compose+['exec','-T','rabbitmq','rabbitmqctl','list_queues','name','messages_ready','messages_unacknowledged','consumers'],capture_output=True,text=True,timeout=40)
        assert r.returncode==0,r.stderr
        assert 'payment.receipt.queue' in r.stdout
        return r.stdout.strip()
    record('Comando RabbitMQ mostrado em aula',queues)
finally:
    args.evidence_dir.mkdir(parents=True,exist_ok=True)
    (args.evidence_dir/'presentation.json').write_text(json.dumps(dict(project=args.project,timestamp=dt.datetime.now(dt.timezone.utc).isoformat(),checks=results),ensure_ascii=False,indent=2),encoding='utf8')
