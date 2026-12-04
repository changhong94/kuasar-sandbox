import json,re,pathlib,statistics,datetime
R=pathlib.Path(__file__).parent
rows=json.loads((R/'joined-samples.json').read_text())
by={x['sandbox_id']:dict(x,events={},durations={}) for x in rows}
def phasevals(m):return [(n,int(v)) for n,v in re.findall(r'\{(\w+) (\d+)\}',m.split('phases=',1)[-1].split('pid=',1)[0])]
for l in (R/'formal-journal.jsonl').open():
 d=json.loads(l);m=d.get('MESSAGE','')
 if not isinstance(m,str):continue
 sids=set(re.findall(r'sr-[0-9a-f-]{36}',m))&by.keys()
 for sid in sids:
  x=by[sid];e=x['events'];dur=x['durations'];t0=x['start_unix_ns']
  def put(k,ns):e[k]=(int(ns)-t0)/1e6
  a=re.search(r'start_ns=(\d+).*?total_ns=(\d+)',m)
  if 'CURRENT_PERSIST op=publish' in m and a:
   put('disk_start',a[1]);put('disk_end',int(a[1])+int(a[2]))
   for k,v in phasevals(m):dur[k]=v/1e6
  if 'STORE_ADMISSION' in m and a:
   op=re.search(r'op=(\w+)',m)[1];put(op+'_start',a[1]);put(op+'_end',int(a[1])+int(a[2]))
   dur[op]=int(a[2])/1e6
  if '[prepared restore submit]' in m:
   for key in ['start_ns','end_ns']:
    a=re.search(key+r'=(\d+)',m)
    if a:put('kvm_'+key.split('_')[0],a[1])
  if '[restore ready gate]' in m:
   a=re.search(r'end_ns=(\d+)',m);put('kvm_gate',a[1])
  if 'restore connection stages' in m:
   a=re.search(r'start_ns=(\d+) dial_ns=(\d+) request_ack_ns=(\d+)',m)
   put('connect_start',a[1]);put('dial_end',int(a[1])+int(a[2]));put('ack_end',sum(map(int,a.groups())))
  if 'source prefill expiry armed' in m:
   put('guest_ready',re.search(r'ready_ns=(\d+)',m)[1])
  if 'ORCH_ADMISSION op=ready_publish' in m:
   a=re.search(r'start_ns=(\d+)',m);ns=int(a[1])
   for k,v in phasevals(m):
    ns+=v
    if k=='publication':put('route_publish_end',ns)
  if 'forward stages' in m and 'exec_start' not in e:
   a=re.search(r'start_ns=(\d+).*request_ack_ns=(\d+)',m)
   put('exec_start',a[1]);put('exec_ack',int(a[1])+int(a[2]))
for x in by.values():
 e=x['events'];dur=x['durations']
 dur['disk_remaining_at_kvm']=max(0,e['disk_end']-e['kvm_end'])
 dur['kvm_to_connect']=e['connect_start']-e['kvm_end']
 dur['guest_dial']=e['dial_end']-e['connect_start']
 dur['guest_ack']=e['ack_end']-e['dial_end']
 dur['publish_to_exec']=e['exec_start']-e['route_publish_end']
 dur['exec_to_ready']=x['ready_ms']-e['exec_start']
 dur['ready_to_print']=x['print_ms']-x['ready_ms']
 e['client_ready']=x['ready_ms'];e['client_print']=x['print_ms']
out={}
for mode in ['historical','stale','fixed']:
 a=[x for x in by.values() if x['mode']==mode]
 out[mode]={k:{'median':statistics.median(x['durations'][k] for x in a),'max':max(x['durations'][k] for x in a)} for k in a[0]['durations']}
 out[mode]['disk_unfinished_at_kvm_count']=sum(x['durations']['disk_remaining_at_kvm']>0 for x in a)
 out[mode]['exec_before_commit_end']=sum(x['events']['exec_start']<x['events']['commit_running_end'] for x in a)
 selected=[('typical',sorted(a,key=lambda x:x['ready_ms'])[24]),('slowest',max(a,key=lambda x:x['ready_ms'])),('disk_slowest',max(a,key=lambda x:x['events']['disk_end']-x['events']['disk_start']))]
 for label,x in selected:print(mode,label,x['sandbox_id'],json.dumps(x['events']),json.dumps(x['durations']))
(R/'timeline-samples.json').write_text(json.dumps(list(by.values()),indent=2))
(R/'timeline-summary.json').write_text(json.dumps(out,indent=2))
print(json.dumps(out,indent=2))
