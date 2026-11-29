#!/usr/bin/env python3
"""Export the immutable runtime/config reference, including every unit drop-in.

Contains deployment secrets: keep private, never commit or publish the archive.
Does not export live databases, RAM, leases, or running sandboxes.
"""
import argparse
import os
from pathlib import Path
import tarfile

UNITS=('fork2-conductor.service','fork2-shared-controller.service','fork2-proxy.service',
       'fork2-store.service','fork2-switch.service','fork2-runner@.service')
REQUIRED=('etc/systemd/system/fork2-runner@.service.d/shared-controller.conf',
          'etc/systemd/system/fork2-runner@.service.d/template-memory.conf',
          'etc/systemd/system/fork2-shared-controller.service.d/core-scheduling-preparation.conf')

def paths(root):
    names=['srv/fork2/'+n for n in ('bin','app','sdk-tls-verified','conductor.json','console.json',
           'manifest.json','proxy.json','store.json','service.env','data/registry/python.json')]
    for name in UNITS:
        names.append('etc/systemd/system/'+name)
        drop='etc/systemd/system/'+name+'.d'
        if (root/drop).exists():names.append(drop)
    for n in names+list(REQUIRED):
        if not (root/n).exists():raise ValueError('Missing required runtime file: '+n)
    return names

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();names=paths(Path('/'))
    fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as stream,tarfile.open(fileobj=stream,mode='w:gz') as archive:
        for n in names:archive.add('/'+n,arcname=n)
    print('Exported private runtime archive; copy immutable publications/store separately.')
