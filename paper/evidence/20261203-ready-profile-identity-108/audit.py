import pathlib,json,re,statistics
r=pathlib.Path(__file__).parent;rows=json.loads((r/'joined-samples.json').read_text());by={x['sandbox_id']:x for x in rows};verified=set();prefill={};expiry=set()
for line in (r/'formal-journal.jsonl').open():
 d=json.loads(line);m=d.get('MESSAGE','');u=d.get('_SYSTEMD_UNIT','');s=re.search(r'sr-[0-9a-f-]{36}',u)
 if not isinstance(m,str) or not s or s[0] not in by:continue
 sid=s[0]
 if 'source prefill identity verified' in m:verified.add(sid)
 if 'source prefill mode=cipher' in m:
  z=re.search(r'bytes=(\d+) ranges=(\d+) duration_ns=(\d+) error=(.*)',m);assert z and z[4]=='<nil>',m;prefill[sid]={'bytes':int(z[1]),'ranges':int(z[2]),'ms':int(z[3])/1e6}
 if 'source prefill expiry armed' in m:
  assert 'delay_ns=1000000000' in m;expiry.add(sid)
assert set(by)==verified==set(prefill)==expiry, [len(by),len(verified),len(prefill),len(expiry)]
out={'verified_samples':len(verified),'budget_bytes':32<<20,'release_delay_ms':1000,'groups':{}}
def summ(a):return {'median':statistics.median(a),'max':max(a)}
for mode in ['historical','stale','fixed']:
 a=[x for x in rows if x['mode']==mode];p=[prefill[x['sandbox_id']] for x in a]
 out['groups'][mode]={'count':len(a),'prefill_bytes':summ([x['bytes'] for x in p]),'prefill_ms':summ([x['ms'] for x in p]),'pre_total_mib':summ([sum(v['current'] for v in x['pre_memory'].values())/2**20 for x in a]),'increment_total_mib':summ([(x['memory_current_bytes']-sum(v['current'] for v in x['pre_memory'].values()))/2**20 for x in a])}
(r/'audit.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
