import pathlib,json,re
r=pathlib.Path(__file__).parent
hint=json.loads((r/'legacy-ranges.json').read_text());out={}
for label,base in [('historical','/home/huawei/codex-work/guest-ack-detail-108'),('new','/home/huawei/codex-work/executor-handoff-108/compact/diag-base')]:
 p=pathlib.Path(base);cuts={};rows={}
 for line in (p/'journal.jsonl').open():
  d=json.loads(line);m=d.get('MESSAGE','');sid=re.search(r'sr-[0-9a-f-]{36}',d.get('_SYSTEMD_UNIT',''))
  if sid and isinstance(m,str) and 'source prefill expiry armed' in m:cuts[sid[0]]=int(re.search(r'ready_ns=(\d+)',m)[1])
 for line in (p/'pager-events.log').open():
  v=dict(re.findall(r'(\w+)=([^ ]+)',line));match=re.search(r'sr-[0-9a-f-]{36}',line);sid=match[0] if match else None;cut=cuts.get(sid)
  if cut and int(v['ns'])<=cut:
   a=int(v['offset']);b=a+int(v['bytes']);hit=any(x<=a and b<=x+y for x,y in hint)
   row=rows.setdefault(sid,{'requests':0,'covered':0});row['requests']+=1;row['covered']+=hit
 for row in rows.values():row['coverage_percent']=100*row['covered']/row['requests']
 out[label]=rows
(r/'coverage.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
