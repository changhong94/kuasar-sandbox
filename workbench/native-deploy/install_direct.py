#!/usr/bin/env python3
"""Install a new TLS scoring entry only; never restart an existing deployment."""
import argparse
import grp
import ipaddress
import json
import os
from pathlib import Path
import pwd
import secrets
import shutil
import socket
import subprocess as sp


def validate(ip, clients, port):
    host = ipaddress.IPv4Address(ip)
    peers = [str(ipaddress.IPv4Address(x)) for x in clients]
    if host.is_unspecified or host.is_multicast or host.is_loopback or not peers or not 1024 <= port <= 65535:
        raise ValueError('Require a specific host IPv4, explicit clients and unprivileged port')
    if any(ipaddress.IPv4Address(x).is_unspecified or ipaddress.IPv4Address(x).is_multicast for x in peers):
        raise ValueError('Invalid client address')
    return {'listen_ip': str(host), 'allowed_clients': sorted(set(peers)), 'port': port}


def rules(c):
    return ('add table inet fork2_e05_direct\nflush table inet fork2_e05_direct\n'
            'add chain inet fork2_e05_direct ingress { type filter hook input priority -10; policy accept; }\n'
            f"add rule inet fork2_e05_direct ingress ip daddr {c['listen_ip']} tcp dport {c['port']} "
            f"ip saddr != {{ {', '.join(c['allowed_clients'])} }} counter drop\n")


def create_certificate(root, ip):
    # Permit ordinary inter-host clock skew without disabling certificate checks.
    from datetime import datetime, timedelta, timezone
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key_path=root/'server.key'
    key=(serialization.load_pem_private_key(key_path.read_bytes(),password=None)
         if key_path.exists() else rsa.generate_private_key(public_exponent=65537,key_size=3072))
    now=datetime.now(timezone.utc)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, ip)])
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name)
          .public_key(key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now-timedelta(days=1)).not_valid_after(now+timedelta(days=365))
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.IPv4Address(ip))]),critical=False)
          .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
          .sign(key,hashes.SHA256()))
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    key_path.chmod(0o640)
    (root/'server.crt').write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def install(a):
    import cryptography  # Fail before mutations if the package is missing.
    assert os.geteuid() == 0, 'Run as root'
    c = validate(a.listen_ip, a.allow_client, a.port)
    user = pwd.getpwnam(a.user)
    root = Path('/etc/fork2-e05-direct')
    state = Path('/var/lib/fork2-e05-scorer')
    units = Path('/etc/systemd/system')
    assert not root.exists() and not state.exists(), 'Existing entry: refusing overwrite'
    for name in ['fork2-e05-direct.service', 'fork2-e05-scorer.service']:
        assert sp.check_output(['systemctl','show',name,'-p','LoadState','--value'], text=True).strip() == 'not-found', name
    assert sp.run(['nft','list','table','inet','fork2_e05_direct'], stdout=sp.DEVNULL, stderr=sp.DEVNULL).returncode != 0, 'Existing firewall table'
    for ip in ['127.0.0.1', c['listen_ip']]:
        with socket.socket() as sock:
            sock.bind((ip, c['port']))
    console = json.loads(Path(a.console).read_text())
    image = json.loads(Path(a.image).read_text())
    assert console['api'] == 'http://127.0.0.1:19210', 'This scorer profile requires the loopback fork2 API'
    assert Path(a.sdk_path).is_dir()
    root.mkdir(mode=0o750); os.chown(root, 0, user.pw_gid)
    state.mkdir(mode=0o700); os.chown(state, user.pw_uid, user.pw_gid)
    def put(name, value, mode=0o640):
        p=root/name; p.write_text(value); p.chmod(mode); os.chown(p,0,user.pw_gid)
    put('network.json',json.dumps(c,indent=2))
    put('access.nft',rules(c))
    put('backend.key',console['key'])
    put('score.key',secrets.token_hex(32))
    put('template',image['template_id'])
    for name in ['score_server.py','tls_entry.py']:
        put(name,(Path(__file__).parent/name).read_text())
    create_certificate(root, c['listen_ip'])
    for name in ['server.key','server.crt']:
        p=root/name;p.chmod(0o640 if name.endswith('key') else 0o644);os.chown(p,0,user.pw_gid)
    # Fail before enabling a listener if this ruleset cannot be installed.
    sp.run(['nft','--check','-f',str(root/'access.nft')],check=True)
    common=f'User={a.user}\nRestart=on-failure\nRestartSec=3\nNoNewPrivileges=true\nProtectSystem=strict\nProtectHome=read-only\nPrivateTmp=true\n'
    scorer=f'''[Unit]
Description=Independent fork2 scoring endpoint
After=fork2-conductor.service fork2-proxy.service
[Service]
{common}Environment=PYTHONPATH={a.sdk_path}
Environment=FORK2_SCORE_CONFIG={root}
Environment=FORK2_SCORE_STATE={state}
Environment=FORK2_SCORE_PORT={c['port']}
ReadWritePaths={state}
ExecStart=/usr/bin/python3 {root}/score_server.py
[Install]
WantedBy=multi-user.target
'''
    direct=f'''[Unit]
Description=Allowlisted direct TLS entry for fork2 scoring
After=network-online.target fork2-e05-scorer.service
Wants=network-online.target fork2-e05-scorer.service
[Service]
{common}Environment=FORK2_DIRECT_CONFIG={root}
ExecStartPre=+/usr/sbin/nft -f {root}/access.nft
ExecStart=/usr/bin/python3 {root}/tls_entry.py
[Install]
WantedBy=multi-user.target
'''
    for name,data in [('fork2-e05-scorer.service',scorer),('fork2-e05-direct.service',direct)]:
        (units/name).write_text(data)
    sp.run(['systemctl','daemon-reload'],check=True)
    sp.run(['systemctl','enable','--now','fork2-e05-scorer','fork2-e05-direct'],check=True)
    # The endpoint is not considered deployed until local invariants pass.
    from postflight import check
    import time
    deadline=time.monotonic()+30
    while True:
        try:
            check(direct_ip=c['listen_ip'], clients=c['allowed_clients'], timeout=1)
            break
        except (AssertionError, sp.CalledProcessError, TimeoutError):
            if time.monotonic()>=deadline:raise
            time.sleep(.5)
    print(json.dumps({'endpoint':f"https://{c['listen_ip']}:{c['port']}/v1/score",'allowed_clients':c['allowed_clients'],'certificate':str(root/'server.crt'),'token_file':str(root/'score.key')}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--listen-ip',required=True);p.add_argument('--allow-client',action='append',required=True)
    p.add_argument('--port',type=int,default=19355);p.add_argument('--user',default='hong')
    p.add_argument('--console',default='/srv/fork2/console.json');p.add_argument('--image',default='/srv/fork2/data/registry/python.json')
    p.add_argument('--sdk-path',default='/home/hong/deploy/comparison/sdk')
    install(p.parse_args())
