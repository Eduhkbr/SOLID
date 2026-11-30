"""Executa as collections reais e os comandos de falha em projeto descartável.

Credenciais e relatórios brutos do Newman ficam em private/, fora do artefato CI.
O relatório público contém somente nomes, status e resultados das asserções.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import time

p=argparse.ArgumentParser()
p.add_argument('--project',required=True)
p.add_argument('--env-file',type=Path,required=True)
p.add_argument('--evidence-dir',type=Path,required=True)
args=p.parse_args()
if not re.fullmatch(r'aula-verify-[a-z0-9-]+',args.project):
    p.error('Somente projeto descartável aula-verify-.')
repo=Path(__file__).resolve().parents[1]
expected=repo/'.validation'/args.project
if args.evidence_dir.resolve()!=expected.resolve():
    p.error('Use o diretório de evidências exclusivo do projeto.')
private=expected/'private'
private.mkdir(parents=True,exist_ok=True)
env=dict(line.split('=',1) for line in args.env_file.read_text(encoding='utf-8-sig').splitlines() if '=' in line and not line.startswith('#'))
process_env={**os.environ,'POSTMAN_PROJECT':args.project,
             'POSTMAN_UID':str(getattr(os,'getuid',lambda:1000)()),
             'POSTMAN_GID':str(getattr(os,'getgid',lambda:1000)())}
base=['docker','compose','--env-file',str(args.env_file.resolve()),'-p',args.project,'-f',str(repo/'docker-compose.yml')]
overlay=base+['-f',str(repo/'compose.tests.yml')]
results=[]
versions={}

def dc(*parts,overlay_file=False):
    r=subprocess.run((overlay if overlay_file else base)+list(parts),env=process_env,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=1200)
    if r.returncode:raise RuntimeError('Docker/runner falhou: '+r.stderr[-2000:]+'\n'+r.stdout[-2000:])
    return r.stdout

def run(collection,folder=None):
    number=len(results)+1
    raw=f'newman-{number:02d}.json'
    (private/raw).unlink(missing_ok=True)
    definition=json.loads((repo/'postman'/(collection+'.postman_collection.json')).read_text(encoding='utf8'))
    selected=definition['item'] if folder is None else [next(i for i in definition['item'] if i['name']==folder)]
    def identifiers(items):
        return {item['id'] for item in items if 'request' in item} | set().union(*(identifiers(item.get('item',[])) for item in items))
    expected_ids=identifiers(selected)
    command=['run','/etc/newman/'+collection+'.postman_collection.json','-e','/state/environment.json',
             '--reporters','cli,json','--reporter-json-export','/state/'+raw,
             '--export-environment','/state/environment.json','--timeout','900000',
             '--timeout-request','35000','--timeout-script','15000','--delay-request','150','--bail']
    if folder:command+=['--folder',folder]
    started=time.monotonic()
    r=subprocess.run(overlay+['run','--rm','--no-deps','postman-tests']+command,env=process_env,capture_output=True,text=True,encoding='utf8',errors='replace',timeout=1200)
    with (expected/'newman.log').open('a',encoding='utf8') as output:output.write(r.stdout+'\n'+r.stderr+'\n')
    report=json.loads((private/raw).read_text(encoding='utf8')) if (private/raw).exists() else {}
    stats=report.get('run',{}).get('stats',{})
    cases=[]
    actual_ids=set()
    for execution in report.get('run',{}).get('executions',[]):
        actual_ids.add(execution['item']['id'])
        cases.append(dict(requestId=execution['item']['id'],name=execution['item']['name'],httpStatus=(execution.get('response') or {}).get('code'),
                          assertions=[dict(name=a['assertion'],passed=not bool(a.get('error')),error=a.get('error',{}).get('message')) for a in execution.get('assertions',[])]))
    passed=r.returncode==0 and bool(expected_ids) and expected_ids==actual_ids and stats.get('assertions',{}).get('total',0)>0
    result=dict(collection=collection,folder=folder,status='passed' if passed else 'failed',seconds=round(time.monotonic()-started,2),expectedRequests=len(expected_ids),coveredRequests=len(actual_ids),stats=stats,cases=cases)
    results.append(result)
    if not passed:raise AssertionError('Collection reprovada ou incompleta: '+collection+' / '+str(folder)+'; consulte newman.json e newman.log.')
    print('PASS Postman '+collection+(' / '+folder if folder else ''),flush=True)

urls=dict(baseUrl='http://nginx-lb',grafanaUrl='http://grafana:3000',prometheusUrl='http://prometheus:9090',lokiUrl='http://loki:3100',tempoUrl='http://tempo:3200',alertmanagerUrl='http://alertmanager:9093',rabbitmqUrl='http://rabbitmq:15672',grafanaUser=env['GRAFANA_USER'],grafanaPassword=env['GRAFANA_PASSWORD'],rabbitmqUser=env['RABBITMQ_USER'],rabbitmqPassword=env['RABBITMQ_PASS'])
environment=dict(name='Execução descartável',values=[dict(key=k,value=v,enabled=True) for k,v in urls.items()],_postman_variable_scope='environment')
(private/'environment.json').write_text(json.dumps(environment),encoding='utf8')
try:
    dc('build','postman-tests',overlay_file=True)
    version=dc('run','--rm','--no-deps','postman-tests','--version',overlay_file=True).strip()
    if version!='6.2.3':raise AssertionError('Versão inesperada do Newman: '+version)
    versions['newman']=version
    versions['node']=dc('run','--rm','--no-deps','--entrypoint','node','postman-tests','--version',overlay_file=True).strip()
    if not versions['node'].startswith('v24.'):raise AssertionError('O runner deve usar Node 24 LTS.')
    run('01-API-Payment-Receipt')
    run('02-Observabilidade')
    try:
        dc('stop','rabbitmq')
        run('03-Experimentos-Falhas','01 Broker parado')
    finally:
        dc('start','rabbitmq')
    run('03-Experimentos-Falhas','02 Broker recuperado')
    try:
        dc('stop','receipt-api')
        run('03-Experimentos-Falhas','03 Receipt parado')
    finally:
        dc('start','receipt-api')
        dc('up','-d','--no-deps','--wait','--wait-timeout','360','receipt-api')
    run('03-Experimentos-Falhas','04 Receipt recuperado')
    try:
        dc('up','-d','--no-deps','--scale','payment-api=1','payment-api')
        run('03-Experimentos-Falhas','05 Réplica reduzida')
    finally:
        dc('up','-d','--no-deps','--scale','payment-api=2','--wait','--wait-timeout','360','payment-api')
    run('03-Experimentos-Falhas','06 Réplica restaurada')
finally:
    summary=dict(project=args.project,timestamp=dt.datetime.now(dt.timezone.utc).isoformat(),versions=versions,runs=results,
                 note='Relatórios brutos e credenciais ficam em private/ e não devem ser publicados.')
    (expected/'newman.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
