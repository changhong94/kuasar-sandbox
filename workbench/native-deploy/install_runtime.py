#!/usr/bin/env python3
"""Install only the dedicated new-fork deployment on the new development host."""
from pathlib import Path
import hashlib,json,os,re,shlex,shutil,subprocess as sp,tarfile,time
import argparse
from runtime_bundle import REQUIRED
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--work-dir',type=Path,required=True)
p.add_argument('--cpu-policy',choices=['performance','preserve'],required=True,help='Explicit host-wide policy decision; performance matches the reference host')
p.add_argument('--python',type=Path,required=True,help='SDK venv Python path')
a=p.parse_args()
J=a.work_dir.resolve();I=J/'incoming';R=Path('/srv/fork2')
assert a.python.is_file()
assert ' ' not in str(J) and '\n' not in str(J)
assert os.geteuid()==0
assert not R.exists(), 'Refuse to overwrite an existing deployment'
ref=J/'reference';ref.mkdir(mode=0o700)
with tarfile.open(I/'runtime-reference.tgz') as t:
    members=set(t.getnames())
    assert all(x in members for x in REQUIRED), 'Incomplete systemd drop-ins: refuse deployment'
    t.extractall(ref,filter='data')
assert (ref/'etc/systemd/system/fork2-runner@.service.d/shared-controller.conf').is_file(), 'Missing shared runner drop-ins in deployment archive'
assert (ref/'etc/systemd/system/fork2-runner@.service.d/template-memory.conf').is_file(), 'Missing template memory policy'

R.mkdir(mode=0o700);(R/'data').mkdir(mode=0o700)
volume=J/'fork2-data.xfs'
with volume.open('xb') as f:f.truncate(512*1024**3)
sp.run(['mkfs.xfs','-q',str(volume)],check=True)
mount=Path('/etc/systemd/system/srv-fork2-data.mount')
assert not mount.exists()
mount.write_text(f'[Unit]\nDescription=New fork persistent CoW storage\n[Mount]\nWhat={volume}\nWhere={R}/data\nType=xfs\nOptions=loop,noatime\n[Install]\nWantedBy=local-fs.target\n')
sp.run(['systemctl','daemon-reload'],check=True)
sp.run(['systemctl','enable','--now','srv-fork2-data.mount'],check=True)
for name in ('bin','app','sdk-tls-verified'):shutil.copytree(ref/'srv/fork2'/name,R/name)
sdk=Path('/home/hong/deploy/comparison/sdk');sdk.parent.mkdir(parents=True,exist_ok=True)
assert sdk.exists(), 'SDK must be copied first'
for name in ('publications','store'):
    sp.run(['cp','-a','--reflink=auto',str(I/name),str(R/'data'/name)],check=True)
for name in ('base','registry','prepared-artifacts-final','template-memory-cache-v2','image-templates'):(R/'data'/name).mkdir(mode=0o700)
shutil.copy2(ref/'srv/fork2/data/registry/python.json',R/'data/registry/python.json')
for name in ('conductor.json','console.json','manifest.json','proxy.json','store.json','service.env'):
    shutil.copy2(ref/'srv/fork2'/name,R/name);(R/name).chmod(0o600)
c=json.loads((R/'conductor.json').read_text());c['image_template_catalogs']=[]
# Start an empty generic KVM restore reserve; cold slots create the image seed.
for p in c['units']['runner_pools']:
    if p.get('prepared_vm'):p.update(size=64,prepare_concurrency=8,prepared_restore=True)
(R/'conductor.json').write_text(json.dumps(c,indent=2))
Path(c['paths']['db_path']).parent.mkdir(parents=True,exist_ok=True)
env=os.environ.copy()
for line in (R/'service.env').read_text().splitlines():
    if '=' in line and not line.startswith('#'):
        k,v=line.split('=',1);env[k]=' '.join(shlex.split(v))
# The encrypted immutable source retains its manifest key. API credentials and
# local state are new, so this host does not inherit a live control-plane DB.
env['API_SECRET']=sp.check_output([str(R/'bin/e2b-key-ctl'),'derive-api-secret'],env=env,text=True).strip()
key=sp.check_output([str(R/'bin/e2b-key-ctl'),'gen-apikey'],env=env,text=True).strip()
text=(R/'service.env').read_text();text=re.sub(r'^API_SECRET=.*$', 'API_SECRET='+env['API_SECRET'],text,flags=re.M)
(R/'service.env').write_text(text)
console=json.loads((R/'console.json').read_text());console['key']=key;(R/'console.json').write_text(json.dumps(console,indent=2))
(R/'bin/python-sdk').write_text('#!/bin/sh\nexport PYTHONPATH=/srv/fork2/sdk-tls-verified:/home/hong/deploy/comparison/sdk\nexec '+shlex.quote(str(a.python))+' "$@"\n')
(R/'bin/python-sdk').chmod(0o755)
src=ref/'etc/systemd/system';dst=Path('/etc/systemd/system')
for p in src.iterdir():
    assert not (dst/p.name).exists(), p.name
    if p.is_dir():shutil.copytree(p,dst/p.name)
    else:shutil.copy2(p,dst/p.name)
(dst/'sandbox-runner.slice').write_text('[Unit]\nDescription=New fork owned VM runners\n[Slice]\n')
# Ensure reboot ordering creates /run/fork2 before the controller changes cwd.
d=dst/'fork2-shared-controller.service.d';(d/'new-host-order.conf').write_text('[Unit]\nRequires=fork2-switch.service fork2-store.service\nAfter=fork2-switch.service fork2-store.service\n')
for f in (R/'bin').iterdir():
    if f.is_file() and not f.name.endswith(('.bundle','.sha256')):f.chmod(0o755)
if a.cpu_policy=='performance':
    policy=R/'bin/host-cpu-policy.py'
    shutil.copyfile(Path(__file__).with_name('cpu_policy.py'),policy);policy.chmod(0o755)
    unit=dst/'fork2-host-cpu-policy.service'
    assert not unit.exists(), 'Existing host CPU policy'
    unit.write_text('[Unit]\nDescription=Fork2 development host CPU policy\nBefore=fork2-conductor.service fork2-shared-controller.service\n[Service]\nType=oneshot\nExecStart=/usr/bin/python3 /srv/fork2/bin/host-cpu-policy.py performance\nRemainAfterExit=yes\n[Install]\nWantedBy=multi-user.target\n')
sp.run(['systemctl','daemon-reload'],check=True)
if a.cpu_policy=='performance':sp.run(['systemctl','enable','--now','fork2-host-cpu-policy.service'],check=True)
sp.run(['systemctl','enable','--now','fork2-store','fork2-switch','fork2-conductor','fork2-proxy'],check=True)
for _ in range(300):
    if Path('/run/fork2/node.sock').exists():break
    time.sleep(.1)
sp.run([str(R/'bin/node-ctl'),'manifest-key','add','--socket','/run/fork2/node.sock'],env=env,check=True,stdout=sp.DEVNULL)
names=['node-ctl','node-vm-runner','sandbox-ctl','cloud-hypervisor','node-register','node-checkpoint','connector-ctl','vmlinux']
(J/'deployed-binaries.json').write_text(json.dumps({n:hashlib.sha256((R/'bin'/n).read_bytes()).hexdigest() for n in names},indent=2))
print('BASE INSTALLED: prepare/activate an image catalog, then run postflight.py and the client probe before declaring deployment ready',flush=True)
