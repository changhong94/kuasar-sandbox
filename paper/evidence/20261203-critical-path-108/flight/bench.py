import pathlib,subprocess,time,sqlite3,json
r=pathlib.Path(__file__).parent;e=pathlib.Path('/srv/fork2/service.env');base=(r/'service.env.before').read_text();start=time.time()
def empty():
 with sqlite3.connect('file:/srv/fork2/state/node-ctl.db?mode=ro',uri=True) as c:assert c.execute('select count(*) from sandboxes').fetchone()[0]==0
try:
 for label in ['base-b0','auth-b0','flight-b0','flight-b1','auth-b1','base-b1']:
  mode=label.split('-')[0]
  empty();e.write_text(base+'\nKUASAR_SOURCE_PREFILL_HINT='+str(r/'profile.json')+'\nKUASAR_SOURCE_PREFILL_OVERLAP=guest\nKUASAR_SOURCE_PREFILL_EARLY=1\nKUASAR_ASYNC_STARTUP_DURABILITY=1\nKUASAR_SOURCE_PREFILL_AUTH='+str(int(mode in ['auth','flight']))+'\nKUASAR_SOURCE_FLIGHT_AUTH='+str(int(mode=='flight'))+'\nKUASAR_GUEST_ACK_TRACE=0\nKUASAR_GUEST_QUIET_INIT='+str(int(mode in ['quiet','both']))+'\nKUASAR_GUEST_COMPACT_EXECUTOR='+str(int(mode in ['compact','both']))+'\n')
  subprocess.run(['systemctl','restart','fork2-conductor'],check=True);time.sleep(35)
  with (r/(label+'.log')).open('w') as f:subprocess.run(['/home/huawei/src/.tools/test-venv/bin/python',str(r/'memory-startup.py'),'remote',label],stdout=f,stderr=subprocess.STDOUT,check=True)
  print(label,'DONE',flush=True)
finally:
 empty();e.write_text(base);subprocess.run(['systemctl','restart','fork2-conductor'],check=True)
 with (r/'journal.jsonl').open('w') as f:subprocess.run(['journalctl','--since','@'+str(int(start)),'-o','json','--no-pager'],stdout=f,check=True)
