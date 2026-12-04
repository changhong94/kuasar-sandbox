import pathlib,subprocess,json,base64,sqlite3,shutil,time
r=pathlib.Path(__file__).parent
p=pathlib.Path('/srv/fork2/service.env');p.write_text('\n'.join(l for l in p.read_text().splitlines() if not l.startswith('KUASAR_PAGE_COST_FILE='))+'\n')
subprocess.run(['systemctl','restart','fork2-conductor'],check=True);time.sleep(35)
start=time.time()
for b,order in enumerate([['historical','stale','fixed'],['fixed','stale','historical']]):
 for name in order:
  with sqlite3.connect('file:/srv/fork2/state/node-ctl.db?mode=ro',uri=True) as c:assert c.execute('select count(*) from sandboxes').fetchone()[0]==0
  profile=json.loads((r/(name+'-profile.json')).read_text());snap=r/('old-snapshots.json' if name=='historical' else 'new-snapshots.json');data=json.loads(snap.read_text());t=data['remote']['template']['templateID'].split('-',2)[2];ref=base64.urlsafe_b64decode(t+'='*(-len(t)%4)).decode()
  assert profile['version']==1 and profile['snapshot_ref']==ref and sum(x[1] for x in profile['ranges'])<=32<<20
  shutil.copyfile(snap,r/'snapshots.json');shutil.copyfile(r/(name+'-profile.json'),r/'active-profile.next');(r/'active-profile.next').replace(r/'active-profile.json')
  label=name+'-b'+str(b);print('START',label,flush=True)
  with (r/(label+'.log')).open('w') as out:subprocess.run(['/home/huawei/src/.tools/test-venv/bin/python',str(r/'memory-startup.py'),'remote',label],stdout=out,stderr=subprocess.STDOUT,check=True)
  print('DONE',label,flush=True)
with (r/'formal-journal.jsonl').open('w') as out:subprocess.run(['journalctl','--since','@'+str(int(start)),'-o','json','--no-pager'],stdout=out,check=True)
print('ALL_DONE',flush=True)
