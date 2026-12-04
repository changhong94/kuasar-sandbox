import os,json,pathlib,time,uuid,sqlite3,subprocess,sys
os.environ.update(NO_PROXY='*',no_proxy='*')
from e2b import Sandbox
from languages import print_command
R=pathlib.Path(__file__).resolve().parent
c=json.loads(pathlib.Path('/srv/fork2/console.json').read_text());reg=json.loads(pathlib.Path('/srv/fork2/data/registry/python.json').read_text());opts=dict(api_key=c['key'],api_url=c['api'],sandbox_url='http://127.0.0.1:19211',request_timeout=600)
case=sys.argv[1] if len(sys.argv)>1 else 'image';target=R/(sys.argv[2]+'-'+case+'-samples.json');rows=json.loads(target.read_text()) if target.exists() else []
if case=='image':template={'templateID':reg['template_id']}
else:template=json.loads((R/'snapshots.json').read_text())[case]['template']
def gate():
 deadline=time.monotonic()+90
 while time.monotonic()<deadline:
  with sqlite3.connect('file:/srv/fork2/state/node-ctl.db?mode=ro',uri=True) as db:ids=[x[0] for x in db.execute('select run_id from prepared_vm_leases')]
  logs=subprocess.run(['journalctl','--since','10 minutes ago','--grep','prepared VM ready','-o','cat','--no-pager'],capture_output=True,text=True).stdout
  if len(ids)==2 and all(x in logs for x in ids):return
  time.sleep(.1)
 raise TimeoutError('prepared pool not ready')
def before_memory():
 out={}
 units=subprocess.check_output(['systemctl','list-units','--type=service','--state=running','--no-legend','--plain','fork2-*'],text=True)
 for line in units.splitlines():
  unit=line.split()[0];cg=subprocess.check_output(['systemctl','show',unit,'-p','ControlGroup','--value'],text=True).strip();base=pathlib.Path('/sys/fs/cgroup'+cg)
  if not cg or not base.exists():continue
  try:out[unit]={'current':int((base/'memory.current').read_text()),**{k:int(v) for k,v in (l.split() for l in (base/'memory.stat').read_text().splitlines()) if k in ['anon','file','kernel']}}
  except FileNotFoundError:pass
 return out
for i in range(28):
 if any(r['iteration']==i for r in rows):continue
 gate();pre_memory=before_memory();s=None;start=time.monotonic_ns();wall=time.time_ns()
 try:
  s=Sandbox.create(template['templateID'],metadata=template.get('metadata'),timeout=600,**opts);api=(time.monotonic_ns()-start)/1e6
  ready='READY_'+uuid.uuid4().hex;mark='PRINT_'+uuid.uuid4().hex;cmd=print_command('python',mark,ready)[0];chunks=[];times={}
  def got(x):
   chunks.append(x);txt=''.join(chunks)
   for k,v in [('ready_ms',ready),('print_ms',mark)]:
    if v+'\n' in txt and k not in times:times[k]=(time.monotonic_ns()-start)/1e6
  result=s.commands.run(cmd,user='root',cwd='/',on_stdout=got,timeout=120)
  assert result.exit_code==0 and len(times)==2,(result.exit_code,result.stdout,result.stderr,times)
  if case!='image':
   saved=json.loads((R/'snapshots.json').read_text())[case];state=s.commands.run('/tmp/ram-probe client CHECK',user='root',cwd='/',timeout=30).stdout.strip();assert state==saved['state'],state
  memory={};pss=0;memstats={};unitpss={}
  units=subprocess.check_output(['systemctl','list-units','--type=service','--state=running','--no-legend','--plain','fork2-*'],text=True)
  for line in units.splitlines():
   unit=line.split()[0];cg=subprocess.check_output(['systemctl','show',unit,'-p','ControlGroup','--value'],text=True).strip();base=pathlib.Path('/sys/fs/cgroup'+cg)
   if not cg or not base.exists():continue
   try:
    memory[unit]=int((base/'memory.current').read_text())
    memstats[unit]={k:int(v) for k,v in (l.split() for l in (base/'memory.stat').read_text().splitlines()) if k in ['anon','file','kernel','shmem','file_mapped']}
   except FileNotFoundError:continue
   for procs in base.rglob('cgroup.procs'):
    for pid in procs.read_text().split():
     try:
      for v in pathlib.Path('/proc/'+pid+'/smaps_rollup').read_text().splitlines():
       if v.startswith('Pss:'):
        amount=int(v.split()[1])*1024;pss+=amount;unitpss[unit]=unitpss.get(unit,0)+amount
     except (FileNotFoundError,ProcessLookupError):pass
  row={'pre_memory':pre_memory,'unit_pss_bytes':unitpss,'memory_stats':memstats,'memory_current_bytes':sum(memory.values()),'pss_bytes':pss,'memory_units':memory,'case':case,'iteration':i,'warmup':i<3,'start_unix_ns':wall,'sandbox_id':s.sandbox_id,'api_ms':api,**times};rows.append(row);target.write_text(json.dumps(rows,indent=2));print(row,flush=True)
 finally:
  if s:s.kill()
