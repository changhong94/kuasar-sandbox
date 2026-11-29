#!/usr/bin/env python3
"""Explicit host-wide CPU policy; never applied implicitly by network setup."""
import argparse
import json
import os
from pathlib import Path

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['performance','restore'])
    p.add_argument('--backup',type=Path,default=Path('/srv/fork2/host-cpu-policy-original.json'))
    a=p.parse_args();assert os.geteuid()==0
    files=list(Path('/sys/devices/system/cpu/cpufreq').glob('policy*/scaling_governor'))
    assert files,'No cpufreq policies'
    if not a.backup.exists():
        assert a.mode=='performance','No rollback state'
        fd=os.open(a.backup,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as stream:json.dump({str(f):f.read_text().strip() for f in files},stream,indent=2)
    old=json.loads(a.backup.read_text())
    # Only write current kernel policy files, never arbitrary paths from a backup.
    assert set(old)=={str(f) for f in files},'CPU topology changed; inspect before applying'
    for f in files:
        value=old[str(f)] if a.mode=='restore' else 'performance'
        assert value in (f.parent/'scaling_available_governors').read_text().split()
    for f in files:f.write_text(old[str(f)] if a.mode=='restore' else 'performance')
    print('Applied',a.mode,'to',len(files),'host policies')
