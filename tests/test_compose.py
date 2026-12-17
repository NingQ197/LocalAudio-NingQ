"""Check rendered listeners, TLS and relay ranges without running Docker."""
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Compose(unittest.TestCase):
    def test_published_ports_and_container_environment_agree(self):
        # Only use local, standalone Compose or an installed CLI plugin.
        if shutil.which('docker-compose'):
            cli = ['docker-compose']
        elif shutil.which('docker'):
            cli = ['docker', 'compose']
        else:
            self.skipTest('Docker Compose v2 is not installed')

        with tempfile.TemporaryDirectory(prefix='localaudio-compose-') as directory:
            folder = Path(directory)
            for source in ROOT.glob('compose*.yaml'):
                shutil.copy2(source, folder / source.name)
            (folder / 'server').mkdir()
            template = (ROOT / '.env.example').read_text()
            # Never read the actual deployment .env or inherit its overrides.
            modes = {'ipv4': ['0.0.0.0'], 'dual': ['0.0.0.0', '::'], 'ipv6': ['::']}
            for mode, tls, override in itertools.product(modes, (False, True), (False, True)):
                with self.subTest(mode=mode, tls=tls, override=override):
                    text = template.replace('TURN_IP_MODE=ipv4', f'TURN_IP_MODE={mode}')
                    text = text.replace('TURN_TLS_ENABLE=0', f'TURN_TLS_ENABLE={int(tls)}')
                    (folder / '.env').write_text(text)
                    files = ['compose.yaml']
                    if mode != 'ipv4':
                        files.append('compose.ipv6.yaml')
                    if mode == 'ipv6':
                        files.append('compose.ipv6only.yaml')
                    if tls and mode != 'ipv6':
                        files.append('compose.tls.yaml')
                    if tls and mode != 'ipv4':
                        files.append('compose.tls.ipv6.yaml')
                    env = {'PATH': os.environ['PATH'], 'HOME': directory}
                    if override:
                        env.update(TURN_PORT='24500', TURN_TLS_PORT='34500', TURN_TLS_PUBLIC_PORT='443',
                                   TURN_MIN_PORT='53001', TURN_MAX_PORT='53006', TURN_CPU_LIMIT='1.25')
                    command = cli + [part for file in files for part in ('-f', file)]
                    output = subprocess.check_output(
                        command + ['config', '--format', 'json'], cwd=folder, env=env, timeout=30)
                    rendered = json.loads(output)
                    self.assertEqual(rendered['name'], 'localaudio-ningq-preview')
                    service = rendered['services']['turn']
                    self.assertEqual(service['image'], 'localaudio-ningq:2.1.1-preview.1')
                    settings = service['environment']
                    self.assertEqual(service['pull_policy'], 'never')
                    self.assertEqual(float(service['cpus']), float(settings['TURN_CPU_LIMIT']))
                    for name, value in env.items():
                        if name.startswith('TURN_'):
                            self.assertEqual(settings[name], value)
                    ports = {(p['host_ip'], int(p['published']), int(p['target']), p['protocol'])
                             for p in service['ports']}
                    expected = set()
                    for host in modes[mode]:
                        port = int(settings['TURN_PORT'])
                        expected.update((host, port, port, protocol) for protocol in ('udp', 'tcp'))
                        first, last = int(settings['TURN_MIN_PORT']), int(settings['TURN_MAX_PORT'])
                        expected.update((host, p, p, 'udp') for p in range(first, last + 1))
                        if tls:
                            expected.add((host, int(settings['TURN_TLS_PUBLIC_PORT']),
                                          int(settings['TURN_TLS_PORT']), 'tcp'))
                    self.assertEqual(ports, expected)


if __name__ == '__main__':
    unittest.main()
