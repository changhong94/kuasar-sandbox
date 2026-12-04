import os,json,pathlib
os.environ.update(NO_PROXY='*',no_proxy='*')
from e2b import Sandbox
R=pathlib.Path(__file__).resolve().parent;c=json.loads(pathlib.Path('/srv/fork2/console.json').read_text());opts=dict(api_key=c['key'],api_url=c['api'],sandbox_url='http://127.0.0.1:19211',request_timeout=600);saved=json.loads((R/'snapshots.json').read_text());out=[]
for mode in ['local','remote']:
 a=b=None;t=saved[mode]['template']
 try:
  a=Sandbox.create(t['templateID'],metadata=t['metadata'],timeout=120,**opts);b=Sandbox.create(t['templateID'],metadata=t['metadata'],timeout=120,**opts)
  def cmd(s,text):
   r=s.commands.run(text,user='root',cwd='/',timeout=120);assert r.exit_code==0;return r.stdout.strip()
  assert cmd(a,'/tmp/ram-probe client CHECK')==saved[mode]['state'];assert cmd(b,'/tmp/ram-probe client CHECK')==saved[mode]['state']
  assert 'generation=1 bad=0' in cmd(a,'/tmp/ram-probe client CHANGE');assert cmd(b,'/tmp/ram-probe client CHECK')==saved[mode]['state']
  for s,value in [(a,'first'),(b,'second')]:
   assert cmd(s,'sha256sum /tmp/expanded-data').split()[0]==saved[mode]['digest']
   assert cmd(s,'test ! -e /tmp/service-private && echo '+value+' >/tmp/service-private; sync; cat /tmp/service-private')==value
  a.kill();a=None;assert cmd(b,'cat /tmp/service-private')=='second';assert cmd(b,'/tmp/ram-probe client CHECK')==saved[mode]['state']
  out.append({'mode':mode,'memory_isolation':True,'file_isolation':True,'peer_delete_survived':True,'captured_state_verified':True})
 finally:
  for s in [a,b]:
   if s:s.kill()
(R/'validation.json').write_text(json.dumps(out,indent=2));print(out)
