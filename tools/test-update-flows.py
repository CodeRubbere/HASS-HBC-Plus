#!/usr/bin/env python3
"""Test packages/hbc_plus/hbc_update_flows.py against a pretend Node-RED (HBC+ v1.4).

  python3 tools/test-update-flows.py

The pretend Node-RED answers GET /flows, GET /nodes and POST /flows on a free local port, with the revision check
of the real one. It does not run flows. Nothing outside a temporary folder is written.
"""
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'packages', 'hbc_plus', 'hbc_update_flows.py')
RELEASE = os.path.join(ROOT, 'packages', 'hbc_plus', 'hbc-plus-all-flows.json')
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location('hbc_update_flows', SCRIPT)
FLOWS = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(FLOWS)
with open(RELEASE, encoding='utf-8') as f:
    REL = json.load(f)
TYPES = sorted({n['type'] for n in REL} - {'tab', 'group', 'junction', 'global-config'})
VERSION = next(n['label'] for n in REL if n['type'] == 'tab').rsplit(' v', 1)[1]
# the package files can be newer than the flows: a patch release only replaces what changed (v1.4.2)
with open(os.path.join(os.path.dirname(SCRIPT), 'hbc_control.yaml'), encoding='utf-8') as _f:
    CONTROL_VERSION = re.search(r'unique_id: hbc_version_hbc_control\n.*\n\s*state: "([\d.]+)"', _f.read()).group(1)


def rev(flows):
    return hashlib.sha256(json.dumps(flows).encode()).hexdigest()


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        s = self.server
        if s.login:
            return self.answer(401, {})
        if self.path == '/flows':
            return self.answer(200, {'flows': s.flows, 'rev': rev(s.flows)})
        if self.path == '/nodes':
            return self.answer(200, [{'id': 'all', 'enabled': True, 'types': s.types}])
        self.answer(404, {})

    def do_POST(self):
        s = self.server
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        s.posts.append((self.headers.get('Node-RED-Deployment-Type'), self.headers.get('Node-RED-API-Version'), body))
        if s.mode == 'drop':            # connection lost before anything was saved
            return self.connection.close()
        if s.mode == 'conflict' or body['rev'] != rev(s.flows):
            return self.answer(409, {'code': 'version_mismatch'})
        s.flows = body['flows']
        if s.mode == 'save_drop':       # saved, but the answer never came
            return self.connection.close()
        self.answer(200, {'rev': rev(s.flows)})


def old_release(version='1.3.2'):
    """The flows of this release as an older one: other version, one changed node, one node that is gone now."""
    flows = json.loads(json.dumps(REL).replace(f'v{VERSION}', f'v{version}').replace(f"'{VERSION}'", f"'{version}'"))
    tab = next(n['id'] for n in flows if n['type'] == 'tab')
    flows.append({'id': 'goneinnew', 'type': 'comment', 'z': tab, 'name': 'only in the old one', 'wires': []})
    return flows


OWN = [{'id': 'owntab', 'type': 'tab', 'label': 'My lights', 'disabled': False, 'info': '', 'env': []},
       {'id': 'own1', 'type': 'inject', 'z': 'owntab', 'name': 'Go', 'wires': [['own2']]},
       {'id': 'own2', 'type': 'api-call-service', 'z': 'owntab', 'name': 'Light', 'server': '176d29a.6f648d6', 'wires': [[]]},
       {'id': 'owncfg', 'type': 'mqtt-broker', 'name': 'Broker'}]


HBC_LABELS = ['Home Battery Master Switch', 'Home Battery PID presets', 'Home Battery Start - deprecated ',
              'Home Battery Start v4.15.1'] + [f'Strategy {n} v4.15.1' for n in (
                  'Partials', 'Charge', 'Dynamic', 'Full stop', 'Self-consumption', 'Sell', 'Timed')]


def original_hbc():
    """The tabs of HBC v4.15.1 (the names of its all-flows-in-one-file.json), each with one node."""
    out = [{'id': f'hbc{i}', 'type': 'tab', 'label': n, 'disabled': 'deprecated' in n, 'info': '', 'env': []}
           for i, n in enumerate(HBC_LABELS)]
    return out + [{'id': f'hbcn{i}', 'type': 'api-current-state', 'z': f'hbc{i}', 'name': 'Read', 'server': 'hbcserver',
                   'entity_id': 'input_select.house_battery_strategy', 'wires': [[]]} for i in range(len(HBC_LABELS))
                  ] + [{'id': 'hbcserver', 'type': 'server', 'name': 'Home Assistant', 'enableGlobalContextStore': True}]


def second_copy(flows):
    """What a second import in Node-RED adds: every HBC+ tab again, with ids of its own."""
    part = [n for n in flows if n['type'] == 'tab' or n.get('z')]
    ids = {n['id'] for n in part}
    return json.loads(re.sub(r'"([\w.]+)"', lambda m: f'"dup{m[1]}"' if m[1] in ids else m[0], json.dumps(part)))


def labels(flows):
    return [n['label'] for n in flows if n['type'] == 'tab']


class Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.backups = os.path.join(self.tmp.name, 'backup')
        s = self.nr = HTTPServer(('127.0.0.1', 0), Fake)
        s.flows, s.types, s.posts, s.mode, s.login = OWN[:1] + old_release() + OWN[1:], TYPES, [], '', False
        threading.Thread(target=s.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.url = f'http://127.0.0.1:{s.server_port}'

    def run_it(self, *args, release=RELEASE):
        argv, out = sys.argv, io.StringIO()
        sys.argv = [SCRIPT, *args, '--url', self.url, '--release', release, '--backups', self.backups]
        try:
            with contextlib.redirect_stdout(out):
                FLOWS.main()
        finally:
            sys.argv = argv
        return json.loads(out.getvalue())

    def test_as_a_command(self):
        r = subprocess.run([sys.executable, SCRIPT, 'check', '--url', self.url, '--backups', self.backups],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stderr, json.loads(r.stdout)['code']), (0, '', 'ready'))

    def update(self):
        return self.run_it('update', '--rev', self.run_it('check')['rev'])

    def node(self, i):
        return next((n for n in self.nr.flows if n['id'] == i), None)

    def refused(self, out, code):
        self.assertEqual((out['ok'], out['code'], out['changed']), (False, code, 'no'), out)
        self.assertEqual(self.nr.flows, self.before)

    def test_files_in_the_folder(self):
        out = self.run_it('files')
        self.assertEqual((out['code'], out['version'], out['flows'], len(out['files'])), ('files', max(out['files'].values(), key=lambda v: [int(x) for x in v.split('.')]), VERSION, 6))
        self.assertEqual(out['files']['hbc_control'], CONTROL_VERSION)
        self.assertEqual(self.run_it('check')['files'], out['files'])
        self.assertEqual(self.nr.posts, [])

    def test_a_copy_of_a_package_file_does_not_count(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.dirname(SCRIPT)
            for name in os.listdir(src):
                if name.endswith(('.yaml', '.py', '.json')):
                    shutil.copy(os.path.join(src, name), d)
            with open(os.path.join(d, 'hbc_control.yaml'), encoding='utf-8') as f:
                old = f.read().replace(f'state: "{CONTROL_VERSION}"', 'state: "1.3.2"')
            with open(os.path.join(d, 'hbc_control_old.yaml'), 'w', encoding='utf-8') as f:
                f.write(old)
            out = json.loads(subprocess.run([sys.executable, os.path.join(d, os.path.basename(SCRIPT)), 'files'],
                                            capture_output=True, text=True, check=True).stdout)
            self.assertEqual(out['files']['hbc_control'], CONTROL_VERSION)

    def test_what_the_editor_changes_does_not_count(self):
        self.nr.flows = copy.deepcopy(REL) + copy.deepcopy(OWN)
        for n in self.nr.flows[:len(REL)]:
            if n['type'] == 'tab':
                n.setdefault('env', [])
                n.pop('disabled')
            elif n['type'] == 'group':
                n['nodes'].reverse()
                n['style'] = {}
            elif n['type'] == 'debug':
                n['active'] = not n['active']
            elif n['type'] == 'link in':
                n['links'] = n['links'] + ['own1']
            elif n['type'] == 'link out':
                n['links'] = n['links'][::-1]
            if 'x' in n:
                n['x'] += 20
        out = self.run_it('check')
        self.assertEqual((out['code'], out['differs']), ('current', []))

    def test_a_real_difference_at_the_same_version(self):
        self.nr.flows = copy.deepcopy(REL) + copy.deepcopy(OWN)
        f = next(n for n in self.nr.flows if n['type'] == 'function' and n.get('name'))
        f['func'] += '\n// mine'
        out = self.run_it('check')
        self.assertEqual((out['code'], out['differs_count']), ('ready', 1))
        self.assertTrue(out['differs'][0].endswith(': ' + f['name']), out['differs'])
        self.assertTrue(self.update()['ok'])
        self.assertEqual(self.run_it('check')['code'], 'current')

    def test_files_changed_since_the_check(self):
        self.before = self.nr.flows
        self.refused(self.run_it('update', '--rev', self.run_it('check')['rev'], '--to', '9.9.9'), 'files_changed')

    def test_check_only_reads(self):
        out = self.run_it('check')
        self.assertEqual((out['code'], out['from_version'], out['to_version'], out['own_tabs']), ('ready', '1.3.2', VERSION, 1))
        self.assertEqual(self.nr.posts, [])
        self.assertFalse(os.path.exists(self.backups))

    def test_update(self):
        self.node('176d29a.6f648d6')['name'] = 'My server'
        out = self.update()
        self.assertEqual((out['ok'], out['changed'], len(out['expect'])), (True, 'yes', 16), out)
        self.assertEqual(self.nr.posts[0][:2], ('flows', 'v2'))
        self.assertTrue(all(o in self.nr.flows for o in OWN))
        self.assertEqual([x for x in labels(self.nr.flows) if x != 'My lights'], labels(REL))
        self.assertIsNone(self.node('goneinnew'))
        self.assertEqual([n['name'] for n in self.nr.flows if n['type'] == 'server'], ['My server'])
        again = self.run_it('check')
        self.assertEqual((again['code'], again['previous']), ('current', '1.3.2'))
        self.assertEqual(os.stat(os.path.join(self.backups, out['backup'])).st_mode & 0o777, 0o600)

    def test_duplicates_go(self):
        self.nr.flows += second_copy(self.nr.flows[1:])
        self.assertGreaterEqual(len(self.run_it('check')['duplicates']), 16)
        self.assertTrue(self.update()['ok'])
        got = labels(self.nr.flows)
        self.assertEqual(len(got), len(set(got)))
        self.assertEqual(len(got), 17)

    def test_old_names(self):
        for t in self.nr.flows:
            if t['type'] == 'tab':
                t['label'] = t['label'].replace('Strategy Price', 'Strategy Dynamic').replace('Strategy Schedule', 'Strategy Timed')
        self.assertTrue(self.update()['ok'])
        self.assertEqual(len(labels(self.nr.flows)), 17)

    def test_tab_settings_stay(self):
        guard = next(n for n in self.nr.flows if 'Oscillation' in n.get('label', ''))
        guard['env'][0]['value'] = '999'
        price = next(n for n in self.nr.flows if 'Strategy Price' in n.get('label', ''))
        price['env'] = [{'name': 'GRIDCLOCK_FEED_URL', 'value': 'x', 'type': 'str'}]
        helios = next(n for n in self.nr.flows if 'Strategy Helios' in n.get('label', ''))
        helios['disabled'] = True
        out = self.update()
        self.assertEqual(self.node(guard['id'])['env'][0]['value'], '999')
        self.assertEqual(self.node(price['id'])['env'][0]['value'], 'x')
        self.assertTrue(self.node(helios['id'])['disabled'])
        self.assertNotIn('HBC+ Strategy Helios', out['expect'])

    def test_other_server(self):
        self.node('176d29a.6f648d6')['id'] = 'myserver'
        for n in self.nr.flows:
            if n.get('server'):
                n['server'] = 'myserver'
        self.assertTrue(self.update()['ok'])
        self.assertEqual({n['server'] for n in self.nr.flows if n.get('server')}, {'myserver'})
        self.assertIsNone(self.node('176d29a.6f648d6'))

    def test_restore(self):
        start = copy.deepcopy(self.nr.flows)
        self.update()
        self.nr.flows.append({'id': 'own3', 'type': 'comment', 'z': 'owntab', 'name': 'added later', 'wires': []})
        out = self.run_it('restore')
        self.assertEqual((out['ok'], out['to_version']), (True, '1.3.2'), out)
        self.assertIsNotNone(self.node('own3'))
        by = lambda f: sorted((n for n in f if n['id'] != 'own3'), key=lambda n: n['id'])
        self.assertEqual(by(self.nr.flows), by(start))
        self.assertIsNone(self.run_it('check')['previous'])
        self.assertTrue(self.update()['ok'])

    def test_restore_takes_out_a_new_tab(self):
        gone = next(n['id'] for n in self.nr.flows if 'Self-test' in n.get('label', ''))
        self.nr.flows = [n for n in self.nr.flows if gone not in (n['id'], n.get('z'))]
        self.assertEqual(self.run_it('check')['added'], ['HBC+ Self-test'])
        self.update()
        self.assertIsNotNone(self.node(gone))
        self.assertTrue(self.run_it('restore', '--failed')['ok'])
        self.assertIsNone(self.node(gone))

    def test_own_changes(self):
        self.assertFalse(self.run_it('check')['own_changes_known'])
        self.update()
        n = next(n for n in self.nr.flows if n['type'] == 'function' and n.get('name') == 'Trace')
        n['x'] += 20
        self.assertEqual(self.run_it('check')['own_changes'], [])
        n['func'] += '// mine'
        out = self.run_it('check')
        self.assertEqual((out['code'], len(out['own_changes'])), ('ready', 1), out)

    def test_link_to_a_copy(self):
        self.nr.flows += second_copy(self.nr.flows[1:])
        goal = next(n['id'] for n in self.nr.flows if n['type'] == 'link in' and n['id'].startswith('dup'))
        self.nr.flows.append({'id': 'ownlink', 'type': 'link call', 'z': 'owntab', 'name': 'Ask HBC', 'links': [goal], 'wires': [[]]})
        self.assertEqual(self.run_it('check')['broken_links'], ['Ask HBC'])

    def test_refusals(self):
        self.before = copy.deepcopy(self.nr.flows)
        r = self.run_it('check')['rev']
        self.nr.types = [t for t in TYPES if t != 'time-range-switch']
        self.refused(self.run_it('update', '--rev', r), 'types')
        self.nr.types = TYPES
        self.refused(self.run_it('update', '--rev', 'other'), 'changed')
        self.nr.login = True
        self.refused(self.run_it('check'), 'unreachable')
        self.nr.login = False
        self.refused(self.run_it('restore'), 'no_backup')
        bad = os.path.join(self.tmp.name, 'bad.json')
        with open(bad, 'w') as f:
            f.write(json.dumps(REL)[:5000])
        self.refused(self.run_it('check', release=bad), 'no_release')
        self.refused(self.run_it('check', release=bad + 'x'), 'no_release')
        self.assertEqual(self.nr.posts, [])
        self.nr.mode = 'conflict'
        self.refused(self.run_it('update', '--rev', r), 'changed')

    def test_backup_impossible(self):
        self.before = copy.deepcopy(self.nr.flows)
        with open(self.backups, 'w') as f:
            f.write('a file where the folder should be')
        self.refused(self.update(), 'backup')
        self.assertEqual(self.nr.posts, [])

    def test_renamed_tab(self):
        for n in self.nr.flows:
            if n['type'] == 'tab' and n['label'].startswith('HBC+ Home Battery Start'):
                n['label'] = 'My battery start'
        self.before = copy.deepcopy(self.nr.flows)
        self.refused(self.run_it('check'), 'clash')

    def test_from_the_original_hbc(self):
        self.nr.flows = start = copy.deepcopy(OWN[:1] + original_hbc() + OWN[1:2])
        # only the name is like HBC: a tab of the user
        self.nr.flows += [{'id': 'like', 'type': 'tab', 'label': 'Strategy Charge', 'disabled': False, 'info': '', 'env': []},
                          {'id': 'like1', 'type': 'inject', 'z': 'like', 'name': 'Car', 'wires': []},
                          {'id': 'ownlink', 'type': 'link call', 'z': 'owntab', 'name': 'Ask HBC', 'links': ['hbcn5'], 'wires': [[]]}]
        start = copy.deepcopy(start)
        out = self.run_it('check')
        self.assertEqual((out['code'], out['from_version'], out['from_name'], out['own_tabs']), ('ready', None, 'HBC v4.15.1', 2), out)
        self.assertEqual(out['hbc_tabs'], [n.strip() for n in HBC_LABELS])
        self.assertEqual(out['broken_links'], ['Ask HBC'])
        out = self.update()
        self.assertEqual((out['ok'], out['changed'], out['previous'], len(out['expect'])), (True, 'yes', 'HBC v4.15.1', 16), out)
        self.assertEqual(labels(self.nr.flows), ['My lights'] + labels(REL) + ['Strategy Charge'])
        self.assertEqual({n['server'] for n in self.nr.flows if n.get('server')}, {'hbcserver'})
        again = self.run_it('check')
        self.assertEqual((again['code'], again['hbc_tabs'], again['previous']), ('current', [], 'HBC v4.15.1'))
        out = self.run_it('restore')
        self.assertEqual((out['ok'], out['to_version'], out['to_name'], out['expect']), (True, None, 'HBC v4.15.1', []), out)
        by = lambda f: sorted(f, key=lambda n: n['id'])
        self.assertEqual(by(self.nr.flows), by(start))

    def test_original_hbc_next_to_hbc_plus(self):
        self.nr.flows = [n for n in copy.deepcopy(REL)] + original_hbc()
        out = self.run_it('check')
        self.assertEqual((out['code'], out['from_name'], len(out['hbc_tabs'])), ('ready', VERSION, 11), out)
        self.assertTrue(self.update()['ok'])
        self.assertEqual(labels(self.nr.flows), labels(REL))
        self.assertEqual(self.run_it('check')['code'], 'current')
        self.assertTrue(self.run_it('restore')['ok'])
        self.assertEqual(len(labels(self.nr.flows)), 27)

    def test_no_tabs_and_newer(self):
        self.nr.flows = self.before = copy.deepcopy(OWN)
        self.refused(self.run_it('check'), 'no_tabs')
        self.nr.flows = self.before = old_release('99.0.0')
        self.refused(self.run_it('check'), 'older')

    def test_connection_lost(self):
        start = copy.deepcopy(self.nr.flows)
        self.nr.mode = 'drop'
        out = self.update()
        self.assertEqual((out['ok'], out['code'], out['changed']), (False, 'unconfirmed', 'unknown'))
        self.assertEqual(self.nr.flows, start)
        self.nr.mode = 'save_drop'
        self.assertEqual(self.update()['changed'], 'yes')

    def test_backups_are_pruned(self):
        for _ in range(7):
            self.nr.flows = old_release()
            self.assertTrue(self.update()['ok'])
        self.assertEqual(len([f for f in os.listdir(self.backups) if f.startswith('before-')]), 5)
        self.assertFalse([f for f in os.listdir(self.backups) if f.endswith('.tmp')])


if __name__ == '__main__':
    unittest.main()
