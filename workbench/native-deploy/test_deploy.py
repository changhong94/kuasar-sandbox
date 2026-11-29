import tempfile
import unittest
from pathlib import Path
from install_direct import validate, rules
from runtime_bundle import paths, UNITS, REQUIRED

class DeploymentTests(unittest.TestCase):
    def test_acl_is_endpoint_scoped(self):
        c=validate('10.193.241.54',['7.150.15.118','7.150.11.200'],19355)
        text=rules(c)
        self.assertNotIn('flush ruleset',text)
        self.assertIn('ip daddr 10.193.241.54 tcp dport 19355',text)
        self.assertIn('7.150.15.118',text)
        self.assertIn('7.150.11.200',text)
        self.assertIn('policy accept',text)
    def test_reject_wildcard_and_injection(self):
        for ip in ['0.0.0.0','127.0.0.1','10.1.1.1; flush ruleset']:
            with self.assertRaises(ValueError):validate(ip,['7.150.11.200'],19355)
        with self.assertRaises(ValueError):validate('10.193.241.54',[],19355)
    def test_missing_dropin_fails_export(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            names=['srv/fork2/'+n for n in ('bin','app','sdk-tls-verified','conductor.json','console.json','manifest.json','proxy.json','store.json','service.env','data/registry/python.json')]
            names+=['etc/systemd/system/'+u for u in UNITS]
            for n in names:
                p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.touch()
            with self.assertRaises(ValueError):paths(root)
            for n in REQUIRED:
                p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.touch()
            self.assertIn('etc/systemd/system/fork2-runner@.service.d',paths(root))

if __name__=='__main__':unittest.main()
