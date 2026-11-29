#!/usr/bin/env python3
"""Read-only deployment checks; no restarts, policy changes or sandbox creation."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import subprocess as sp
import time


def output(*cmd):return sp.check_output(cmd,text=True).strip()

def check(require_performance=False, direct_ip=None, clients=(), timeout=180):
    services=['fork2-conductor','fork2-shared-controller','fork2-proxy','fork2-store','fork2-switch']
    for unit in services:assert output('systemctl','is-active',unit)=='active',unit
    runner=output('systemctl','show','fork2-runner@postflight.service','-p','ExecStart','--value')
    assert '/srv/fork2/bin/node-register register-shared ' in runner, 'Runner is not the shared registrar'
    env=output('systemctl','show','fork2-runner@postflight.service','-p','Environment','--value')
    for value in ['KUASAR_SHARED_RUN_SOCKET=/run/fork2-shared/runs.sock','KUASAR_TEMPLATE_MEMORY_CACHE=1','KUASAR_IMMUTABLE_INDEX_CACHE=','KUASAR_PREPARED_ARTIFACT_CACHE=']:
        assert value in env, 'Missing runner policy '+value
    sha=hashlib.sha256(Path('/srv/fork2/bin/sandbox-ctl').read_bytes()).hexdigest()
    for unit in ['fork2-runner@postflight.service','fork2-shared-controller.service']:
        assert 'KUASAR_EMBEDDED_SANDBOX_SHA256='+sha in output('systemctl','show',unit,'-p','Environment','--value'), 'Embedded binary proof mismatch'
    pid=int(output('systemctl','show','fork2-shared-controller','-p','MainPID','--value'))
    lib=ctypes.CDLL(None,use_errno=True);cookie=ctypes.c_uint64()
    assert lib.prctl(62,0,pid,0,ctypes.byref(cookie))==0 and cookie.value, 'Core scheduling preparation missing'
    live_env=(Path('/proc')/str(pid)/'environ').read_bytes().split(b'\0')
    assert ('KUASAR_EMBEDDED_SANDBOX_SHA256='+sha).encode() in live_env, 'Running controller uses stale environment'
    assert b'KUASAR_TEMPLATE_MEMORY_CACHE=1' in live_env
    deadline=time.monotonic()+timeout
    while True:
        pressure=json.loads(output('curl','--max-time','3','-fsS','--unix-socket','/run/fork2/node.sock','http://localhost/internal/admin/resource-pressure'))
        if any(x['name']=='prepared' and x['states']=={'idle':64} for x in pressure['runner_pools']):break
        if time.monotonic()>deadline:raise TimeoutError('Expected 64 idle slots; do not delete user sandboxes to satisfy this check')
        time.sleep(.2)
    live_units=output('systemctl','list-units','--no-legend','--plain','fork2-runner@*.service').splitlines()
    assert live_units, 'No running slot units'
    for line in live_units:
        name=line.split()[0]
        if not name.startswith('fork2-runner@'):continue
        lease_pid=int(output('systemctl','show',name,'-p','MainPID','--value'))
        cmd=(Path('/proc')/str(lease_pid)/'cmdline').read_bytes().split(b'\0')
        assert cmd[0]==b'/srv/fork2/bin/node-run-lease', 'Live slot still uses per-instance controller: '+name
    c=json.loads(Path('/srv/fork2/conductor.json').read_text())
    assert c['api']['listen'].startswith('127.0.0.1:')
    assert json.loads(Path('/srv/fork2/proxy.json').read_text())['data_listen'].startswith('127.0.0.1:')
    pools=[x for x in c['units']['runner_pools'] if x.get('name')=='prepared']
    assert len(pools)==1 and pools[0]['size']==64 and pools[0]['prepare_concurrency']==8 and pools[0]['prepared_restore']
    assert c['image_template_catalogs'],'No image catalogs'
    for file in c['image_template_catalogs']:
        t=json.loads(Path(file).read_text())
        assert t['application_started'] is False and t['language_specific_preparation'] is False
        assert t['cache']['application_executed'] is False and not t['cache']['errors']
    if require_performance:
        assert all(p.read_text().strip()=='performance' for p in Path('/sys/devices/system/cpu/cpufreq').glob('policy*/scaling_governor'))
    if direct_ip:
        for u in ['fork2-e05-direct','fork2-e05-scorer']:assert output('systemctl','is-active',u)=='active'
        root=Path('/etc/fork2-e05-direct');net=json.loads((root/'network.json').read_text())
        assert net['listen_ip']==direct_ip and set(net['allowed_clients'])==set(clients)
        firewall=output('nft','list','table','inet','fork2_e05_direct')
        assert direct_ip in firewall and all(ip in firewall for ip in clients) and 'drop' in firewall
        assert output('openssl','x509','-in',str(root/'server.crt'),'-noout','-checkip',direct_ip).endswith('does match certificate')
        assert not (root/'server.key').stat().st_mode & 0o007
        # Auth rejection is read-only and must not allocate a sandbox.
        assert output('curl','-sS','-o','/dev/null','-w','%{http_code}','-X','POST',f"http://127.0.0.1:{net['port']}/v1/score")=='403'
    return {'status':'passed','shared_runner':True,'prepared_slots':64,'prepare_workers':8,'controller_core_cookie_nonzero':True,'image_catalogs':len(c['image_template_catalogs']),'performance_required':require_performance,'direct_ip':direct_ip}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--require-performance',action='store_true');p.add_argument('--direct-ip');p.add_argument('--allow-client',action='append',default=[]);p.add_argument('--timeout',type=float,default=180)
    a=p.parse_args();print(json.dumps(check(a.require_performance,a.direct_ip,a.allow_client,a.timeout),indent=2))
