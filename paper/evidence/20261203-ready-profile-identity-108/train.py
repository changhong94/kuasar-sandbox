import os,pathlib,json,base64,time,subprocess,re
os.environ.update(NO_PROXY='*',no_proxy='*')
from e2b import Sandbox
R=pathlib.Path(__file__).parent;c=json.loads(pathlib.Path('/srv/fork2/console.json').read_text());saved=json.loads((R/'new-snapshots.json').read_text());t=saved['remote']['template'];part=t['templateID'].split('-',2)[2];ref=base64.urlsafe_b64decode(part+'='*(-len(part)%4)).decode();start=time.time_ns();s=None
try:
 s=Sandbox.create(t['templateID'],metadata=t.get('metadata'),timeout=300,api_key=c['key'],api_url=c['api'],sandbox_url='http://127.0.0.1:19211',request_timeout=300)
 sid=s.sandbox_id
 result=s.commands.run("printf 'PROFILE_READY\\n'",user='root',cwd='/',timeout=120)
 assert result.exit_code==0 and 'PROFILE_READY' in result.stdout
 raw=subprocess.check_output(['journalctl','--since','@'+str(start//10**9),'-o','json','--no-pager'],text=True);(R/'training-journal.jsonl').write_text(raw);cut=None;verified=False
 for l in raw.splitlines():
  d=json.loads(l);m=d.get('MESSAGE','')
  if not isinstance(m,str) or sid not in d.get('_SYSTEMD_UNIT',''):continue
  if 'source prefill identity verified' in m:verified=True
  if 'source prefill expiry armed' in m:cut=int(re.search(r'ready_ns=(\d+)',m)[1])
 assert cut and verified,'missing matching source profile / readiness evidence'
 intervals=[]
 for l in (R/'training-pages.log').open():
  if sid not in l:continue
  v=dict(re.findall(r'(\w+)=([^ ]+)',l))
  if int(v['ns'])<=cut:intervals.append((int(v['offset']),int(v['offset'])+int(v['bytes'])))
 merged=[]
 for a,b in sorted(intervals):
  if merged and a<=merged[-1][1]:merged[-1][1]=max(b,merged[-1][1])
  else:merged.append([a,b])
 ranges=[[a,b-a] for a,b in merged];assert ranges and sum(v[1] for v in ranges)<=32<<20
 (R/'fixed-profile.json').write_text(json.dumps({'version':1,'snapshot_ref':ref,'ranges':ranges}))
 (R/'profile-training.json').write_text(json.dumps({'sid':sid,'snapshot_ref':ref,'cutoff':'host_guest_ready_before_first_exec','cutoff_ns':cut,'total_ms':(time.time_ns()-start)/1e6,'range_bytes':sum(v[1] for v in ranges),'ranges':len(ranges),'guest_command':"printf 'PROFILE_READY\\n'",'python_executed':False},indent=2))
 print('profile generated',len(ranges),sum(v[1] for v in ranges),flush=True)
finally:
 if s:s.kill()
