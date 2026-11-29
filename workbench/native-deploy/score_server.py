import base64,hmac,json,os,secrets,threading,time
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
D=Path(os.environ['FORK2_SCORE_CONFIG'])
os.environ.update(E2B_API_KEY=(D/'backend.key').read_text().strip(),E2B_API_URL='http://127.0.0.1:19210',E2B_SANDBOX_URL='http://127.0.0.1:19211',NO_PROXY='*',no_proxy='*')
from e2b import Sandbox
from e2b.sandbox.commands.command_handle import CommandExitException
key=(D/'score.key').read_text().strip()
tpl=(D/'template').read_text().strip()
slots=threading.BoundedSemaphore(64)
from contextlib import contextmanager
loglock=threading.Lock()
@contextmanager
def measure(row,phase):
 start=time.monotonic()
 try:yield
 finally:row[phase]=time.monotonic()-start
def record(row):
 with loglock,(Path(os.environ['FORK2_SCORE_STATE'])/'timings.jsonl').open('a') as fp:fp.write(json.dumps(row)+'\n')
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a): pass
 def do_POST(self):
  if self.path!='/v1/score' or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+key):return self.send_error(403)
  if not slots.acquire(False):return self.send_error(503)
  self.connection.settimeout(30)
  start=time.monotonic();row={};req={}
  try:
   n=int(self.headers.get('Content-Length',0))
   if not 0<n<=2000000:return self.send_error(400)
   req=json.loads(self.rfile.read(n)); enc=base64.b64encode(req['script'].encode()).decode()
   row.update(task_id=req["task_id"],script_bytes=len(req["script"].encode()))
   with measure(row,"create"):sb=Sandbox.create(tpl,timeout=120)
   try:
    with measure(row,"upload"):
     for off in range(0,len(enc),48000):
      sb.commands.run("echo "+enc[off:off+48000]+" | base64 -d "+(">" if off==0 else ">>")+"/tmp/sc.py",user='root',cwd='/',timeout=25)
    cmd="(ulimit -f 1024; ulimit -v 524288; timeout -k 1 10 python3 /tmp/sc.py >/dev/null 2>/tmp/sc.err)"
    with measure(row,"execute"):
     try:code=sb.commands.run(cmd,user='root',cwd='/',timeout=25).exit_code
     except CommandExitException as ex:code=ex.exit_code
   finally:
    with measure(row,"cleanup"):sb.kill()
   row["exit_code"]=code
   result=dict(task_id=req['task_id'],status='completed',cleanup_confirmed=True,passed=code==0,exit_code=code)
  except Exception as ex:
   print('score_error',req.get('task_id'),type(ex).__name__,flush=True);result=dict(error=type(ex).__name__,detail='See server journal for diagnosis')
  finally:
   slots.release()
   if "task_id" in row:
    row["total"]=time.monotonic()-start;record(row)
  data=json.dumps(result).encode();self.send_response(500 if 'error' in result else 200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
class Server(ThreadingHTTPServer):request_queue_size=128
Server(('127.0.0.1',int(os.environ.get('FORK2_SCORE_PORT','19355'))),Handler).serve_forever()
