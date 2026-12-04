import pathlib,sqlite3,subprocess,time
r=pathlib.Path(__file__).parent;e=pathlib.Path('/srv/fork2/service.env');base=(r/'service.env.before').read_text()
with sqlite3.connect('file:/srv/fork2/state/node-ctl.db?mode=ro',uri=True) as c:assert c.execute('select count(*) from sandboxes').fetchone()[0]==0
try:
 e.write_text(base+'\nKUASAR_SOURCE_PREFILL_HINT='+str(r/'profile.json')+'\nKUASAR_SOURCE_PREFILL_OVERLAP=guest\nKUASAR_SOURCE_PREFILL_EARLY=1\nKUASAR_ASYNC_STARTUP_DURABILITY=1\nKUASAR_SOURCE_PREFILL_AUTH=1\nKUASAR_SOURCE_FLIGHT_AUTH=1\nKUASAR_GUEST_ACK_TRACE=0\nKUASAR_GUEST_QUIET_INIT=0\nKUASAR_GUEST_COMPACT_EXECUTOR=0\n')
 subprocess.run(['systemctl','restart','fork2-conductor'],check=True);time.sleep(35)
 for script in ['validate.py','snapshot-check.py']:
  with (r/(script+'.log')).open('w') as out:subprocess.run(['/home/huawei/src/.tools/test-venv/bin/python',str(r/script)],stdout=out,stderr=subprocess.STDOUT,check=True)
finally:
 with sqlite3.connect('file:/srv/fork2/state/node-ctl.db?mode=ro',uri=True) as c:assert c.execute('select count(*) from sandboxes').fetchone()[0]==0
 e.write_text(base);subprocess.run(['systemctl','restart','fork2-conductor'],check=True)
