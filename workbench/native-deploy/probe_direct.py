#!/usr/bin/env python3
"""Run on an allowlisted client; verify TLS, auth rejection, sandbox execution."""
import argparse
import json
from pathlib import Path
import ssl
import time
import urllib.error
import urllib.request
import uuid

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url',required=True);p.add_argument('--ca',type=Path,required=True);p.add_argument('--token-file',type=Path,required=True)
    a=p.parse_args()
    assert a.url.startswith('https://')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(a.ca))))
    try:
        opener.open(urllib.request.Request(a.url,data=b'{}'),timeout=10)
        raise AssertionError('Unauthenticated request accepted')
    except urllib.error.HTTPError as e:assert e.code==403,e.code
    request=urllib.request.Request(a.url,data=json.dumps({'task_id':'deployment-'+uuid.uuid4().hex,'script':'assert sum([1,2,3]) == 6'}).encode(),headers={'Authorization':'Bearer '+a.token_file.read_text().strip(),'Content-Type':'application/json'})
    start=time.monotonic()
    with opener.open(request,timeout=90) as response:body=json.load(response)
    assert body.get('passed') and body.get('cleanup_confirmed'),body
    print(json.dumps({'tls_verified':True,'unauthorized_rejected':True,'score_passed':True,'elapsed_ms':(time.monotonic()-start)*1000,'task_id':body['task_id']}))
