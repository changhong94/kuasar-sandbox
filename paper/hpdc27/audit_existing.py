"""Offline evidence audit. Reads archived files only; never starts services/tests."""
import argparse, hashlib, json, statistics
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--work-root',type=Path,default=Path('/home/huawei/codex-work'));p.add_argument('--output',type=Path,default=Path(__file__).with_name('audit-results.json'));a=p.parse_args()
r=a.work_root/'fork2-current-full-113';f=r/'report/collected/fork2/results';used={}
def read(path):
 raw=path.read_bytes();used[str(path.relative_to(a.work_root))]=hashlib.sha256(raw).hexdigest();return json.loads(raw)
def stats(v):return {'n':len(v),'median':statistics.median(v),'max':max(v)}
result={'scope':'Offline archived evidence; not a current remote service inspection','groups':{}}
for lang in ['python','node','ruby']:
 for mode in ['image','local_warm','local_cold','remote']:
  paths=[f/'startup'/f'{lang}-fork2-{i:02}.json' if mode=='image' else f/('snapshot-remote'if mode=='remote'else'snapshot-local')/lang/mode/f'{i:02}.json' for i in range(1,51)]
  rows=[read(x)for x in paths];assert all(x['success']and x['destroyed']and not x['warmup']for x in rows)
  ready='ready_ms'if mode=='image'else'native_ready_ms';end='print_ms'if mode=='image'else'interpreter_print_ms'
  assert all(x['api_ms']<=x[ready]<=x[end]for x in rows)
  result['groups'][lang+'/'+mode]={'ready_field':ready,'print_field':end,'ready_ms':stats([x[ready]for x in rows]),'print_ms':stats([x[end]for x in rows]),'unique_sandboxes':len({x['sandbox_id']for x in rows})}
  if mode!='image':result['groups'][lang+'/'+mode]['legacy_ready_equals_print']=all(x['ready_ms']==x[end]for x in rows)
for name,paths,pred in [
 ('resources',[f/'full-resources'/f'{i}.json'for i in range(1,51)],lambda x:x['success']and not x['owned_remaining']),
 ('pool',[f/'pool-preparation/current'/f'{i:02}.json'for i in range(1,21)],lambda x:x['success']and len(x['slots'])==64)]:
 rows=[read(x)for x in paths];assert all(pred(x)for x in rows);result[name]={'n':len(rows),'passed':True}
for name,rows,pred in [
 ('pause_restore',[x for x in read(f/'pause-restore.json')['samples']if not x['warmup']],lambda x:x['success']and x['file_verified']and x['process_continued']and x['delete_ack']),
 ('lifecycle',[x for x in read(f/'lifecycle.json')if not x['warmup']],lambda x:x['success'])]:
 assert len(rows)==50 and all(pred(x)for x in rows);result[name]={'n':len(rows),'passed':True}
for mode in ['local','remote']:
 d=read(f/f'storage-{mode}.json');rows=d['samples'];assert len(rows)==6 and all(x['all_test_sandboxes_destroyed']and x['independent_delete_verified']and x['restore_digests_verified']for x in rows)
 result['storage_'+mode]={'scope':d['scope'],'content_counts':{k:sum(x['content']==k for x in rows)for k in {x['content']for x in rows}},'passed':True}
b=read(f/'paced/0/result.json');assert b['batch_valid']and b['successes']==b['retained_verified']==256 and not b['owned_remaining'];result['burst']={k:b[k]for k in ['successes','retained_verified','all_256_print_ms','isolation_verified','send_span_ms','pool_size','prepare_concurrency']};result['burst']['independent_batches']=1
m=read(f/'fork2.json');assert m['success']and m['live_verified']==100 and not m['owned'];result['memory']=[]
for x in m['growth']:
 assert all(not v['races']for v in x['samples']);result['memory'].append({'instances':x['instances'],'pss_mib':x['median']['pss_mib'],'observations_same_cohort':len(x['samples']),'footprint_mib':x.get('footprint',{}).get('total_deduplicated_mib')})
prov=read(r/'report/collected/fork2/provenance.json');hashes=read(r/'binary-hashes.json');assert all(hashes[k]==v for k,v in prov['binary_sha256'].items());result['archived_binary_manifest_agrees']=True
result['source_commits']=read(r/'source-commits.json');assert result['source_commits']==read(r/'report/collected/fork2/source-commits.json')
result['images']=prov['images'];result['preparation']=read(r/'report/collected/fork2/preparation.json');read(r/'comparison/configuration-audit.json')
cleanup=read(f/'cleanup.json');assert cleanup['sandboxes_remaining']==0 and not cleanup['running_fork2_units'];result['archived_cleanup_passed']=True
# Validate public historical startup cohorts against the archived source manifest.
h=a.work_root/'sevenway-current-113';ha=read(h/'current-audit.json');manifest={x['file']:x['sha256']for x in ha['sources']};result['historical_public_startup']={}
for product in ['kuasar-off','kuasar-uffd','agentenv','cube']:
 for lang in ['python','node','ruby']:
  for mode in (['local_warm','local_cold','remote']if product.startswith('kuasar')else['product_default_warm']):
   rows=[]
   for i in range(1,51):
    path=h/'current-data/six/matrix'/lang/product/mode/f'{i:02}.json';x=read(path);assert hashlib.sha256(path.read_bytes()).hexdigest()==manifest[str(path.relative_to(h/'current-data'))];assert x['success']and x['destroyed'];rows.append(x)
   result['historical_public_startup']['/'.join([product,lang,mode])]={'n':50,'manifest_hashes_match':True}
result['limitations']=['Archived manifests are not live deployment attestation','Historical public baselines are not automatically comparable with latest asynchronous-startup RESTO','Memory observations are not independent repeated deployments','One burst batch cannot establish repeatability','Snapshot ready_ms aliases interpreter output; native_ready_ms used instead']
result['input_sha256']=used;a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print('AUDIT OK',len(used),'archived inputs;',len(result['groups']),'current startup groups;',len(result['historical_public_startup']),'historical public groups')
