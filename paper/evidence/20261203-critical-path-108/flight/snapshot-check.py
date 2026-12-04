import os,json,pathlib,time,urllib.request
os.environ.update(NO_PROXY='*',no_proxy='*')
from e2b import Sandbox
R=pathlib.Path(__file__).parent
c=json.loads(pathlib.Path('/srv/fork2/console.json').read_text())
opts=dict(api_key=c['key'],api_url=c['api'],sandbox_url='http://127.0.0.1:19211',request_timeout=120)
t=json.loads((R/'snapshots.json').read_text())['remote']['template']
s=child=None
try:
 s=Sandbox.create(t['templateID'],metadata=t['metadata'],timeout=600,**opts)
 z=s.commands.run('echo snapshot-proof >/tmp/async-snapshot-proof; sync',user='root',cwd='/',timeout=30);assert z.exit_code==0
 for endpoint,body in [('pause',{'memory':True}),('export',{'toTemplate':True,'keepSource':True})]:
  req=urllib.request.Request(c['api'].rstrip('/')+'/sandboxes/'+s.sandbox_id+'/'+endpoint,data=json.dumps(body).encode(),headers={'X-API-Key':c['key'],'Content-Type':'application/json'})
  with urllib.request.urlopen(req,timeout=300) as response:raw=response.read()
 saved=json.loads(raw)['result']
 (R/'snapshot-artifact.json').write_text(json.dumps({'template':saved}))
 child=Sandbox.create(saved,metadata={'kuasar-sandbox.restore':json.dumps({'fork_identity':True})},timeout=600,**opts)
 z=child.commands.run('cat /tmp/async-snapshot-proof; /tmp/ram-probe client CHECK',user='root',cwd='/',timeout=30)
 assert z.exit_code==0 and 'snapshot-proof' in z.stdout and 'generation=0 bad=0' in z.stdout,z.stdout
 s.kill();s=None
 z=child.commands.run('cat /tmp/async-snapshot-proof',user='root',cwd='/',timeout=30);assert z.stdout.strip()=='snapshot-proof'
 (R/'snapshot-check.json').write_text(json.dumps({'save_and_restore':True,'parent_delete_survived':True,'saved_artifact_retained':True}))
finally:
 for x in [s,child]:
  if x:x.kill()
print('snapshot save/restore and independent deletion passed')
