import json,re,statistics,pathlib
R=pathlib.Path(__file__).parent
messages=[json.loads(l).get('MESSAGE','') for l in (R/'formal-journal.jsonl').open()]
messages=[m for m in messages if isinstance(m,str)]
events={}
for m in messages:
 match=re.search(r'(?:sid|id)=(sr-[a-f0-9-]+)',m)
 if not match:continue
 sid=match[1]
 if 'STORE_ADMISSION op=commit_running' in m or 'CURRENT_PLAN sid=' in m:
  if 'STORE_ADMISSION' in m:
   a=re.search(r'start_ns=(\d+).*total_ns=(\d+)',m);end=int(a[1])+int(a[2]) if a else None
  else:
   # CURRENT_PLAN lacks start; use exact CURRENT_PERSIST publish start+duration below.
   end=None
  if end:events.setdefault(sid,{})['metadata']=end
 # current disk publication log has path not sid=; handled separately below
for m in messages:
 if 'CURRENT_PERSIST op=publish' not in m:continue
 sid=re.search(r'/sandboxes/(sr-[a-f0-9-]+)/',m)
 a=re.search(r'start_ns=(\d+).*total_ns=(\d+)',m)
 if sid and a:events.setdefault(sid[1],{})['disk']=int(a[1])+int(a[2])
out={}
rowsall=[]
for mode in ['historical','stale','fixed']:
 rows=[]
 for p in R.glob(mode+'-b*-remote-samples.json'):
  rows.extend(x for x in json.loads(p.read_text()) if not x['warmup'])
 assert len(rows)==50,len(rows)
 for x in rows:
  e=events[x['sandbox_id']]
  assert set(e)=={'metadata','disk'},e
  x['durable_ms']=(max(e.values())-x['start_unix_ns'])/1e6
  x['mode']=mode
 def summary(k):
  a=[x[k] for x in rows]
  return {'median':statistics.median(a),'max':max(a)}
 out[mode]={k:summary(k) for k in ['api_ms','ready_ms','print_ms','durable_ms','pss_bytes','memory_current_bytes']}
 rowsall.extend(rows)
(R/'summary.json').write_text(json.dumps(out,indent=2))
(R/'joined-samples.json').write_text(json.dumps(rowsall,indent=2))
print(json.dumps(out,indent=2))
