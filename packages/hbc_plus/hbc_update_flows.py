#!/usr/bin/env python3
"""HBC+ v1.4 - replace the HBC+ tabs in Node-RED with those of this release.

Home Assistant runs this file through shell_command.hbc_flows (hbc_control.yaml); the buttons are on the Setup
view. A Node-RED import cannot replace a tab, it adds a copy, and two copies stop the battery control. This
script reads all flows from Node-RED, swaps the HBC+ tabs for those in hbc-plus-all-flows.json (next to this
file) and sends everything back in one request, as the Node-RED editor does on Deploy.

  hbc_update_flows.py check                 reads only: what would change, and what stands in the way
  hbc_update_flows.py update --rev REV      backup, then replace; REV is the 'rev' that check returned
  hbc_update_flows.py files                 reads only this folder: the versions of the package files and the flows
  hbc_update_flows.py restore               put the HBC+ tabs of the newest backup back
  hbc_update_flows.py restore --failed      the same, right after an update that did not work

It prints one JSON object: ok, code, message, changed ('no', 'yes' or 'unknown': did Node-RED get new flows),
and details per command. The exit code is 0 whenever that JSON is there.

What stays: tabs that are not HBC+, the Home Assistant server node, credentials (they never leave Node-RED), and
of every HBC+ tab its environment variables and whether it is disabled. Changes inside HBC+ tabs are replaced;
the backup has them.

The tabs of the original HBC (CodeBob) go as well, also when there are no HBC+ tabs yet: with both, two control loops
write to the same batteries. A tab counts as such by its exact name and by what is in it (see hbc_tabs).

Only for the Node-RED app (add-on): that one listens on 127.0.0.1:46836 without a login of its own, because
Home Assistant guards the way in. The address is not documented by the app; when it changes, the script changes
nothing and says so. Only the Python standard library is used.
"""
import argparse
import copy
import datetime
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
URL = 'http://127.0.0.1:46836'
RELEASE = os.path.join(HERE, 'hbc-plus-all-flows.json')
BACKUPS = '/config/hbc_plus_backup'
KEEP = 5                 # backups of each kind that stay
READ_TIMEOUT = 8         # seconds; Home Assistant ends a shell command after 60 seconds
WRITE_TIMEOUT = 30

# names a tab had in older releases -> its name now
OLD_NAMES = {'HBC+ Strategy Dynamic': 'HBC+ Strategy Price',
             'HBC+ Strategy Timed': 'HBC+ Strategy Schedule',
             'HBC+ Strategy Helios (placeholder)': 'HBC+ Strategy Helios'}
# the tabs of the original HBC, as in the node-red folder of HBC v4.15.1; there with a version or '- deprecated' behind it
HBC_TAB = re.compile(r'(Home Battery (Master Switch|PID presets|Start)|Strategy (Charge|Dynamic|Full stop|Partials|'
                     r'Self-consumption|Sell|Timed))(\s+-\s+deprecated)?(\s+v\d+(\.\d+)*)?')
HBC_INSIDE = ('house_battery_', 'marstek_', 'solution_array')        # each of those tabs has at least one of these
NO_NODE = {'tab', 'group', 'subflow', 'junction', 'global-config'}   # types that are no installed node
LAYOUT = {'x', 'y', 'w', 'h'}                                        # moving a node is not a change
MANUAL = 'Replace the tabs by hand as in the installation guide, Updating HBC+.'


class Stop(Exception):
    """Ends the run with a message for the user."""

    def __init__(self, code, message, changed='no', **extra):
        super().__init__(message)
        self.out = dict(ok=False, code=code, message=message, changed=changed, **extra)


# ---- Node-RED ---------------------------------------------------------------------------------------------
_open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def request(url, path, body=None, timeout=READ_TIMEOUT):
    head = {'Accept': 'application/json', 'Node-RED-API-Version': 'v2'}
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8')
        # 'flows' stops and starts the changed nodes and what they are wired to, so other tabs keep running
        head.update({'Content-Type': 'application/json; charset=utf-8', 'Node-RED-Deployment-Type': 'flows'})
    with _open(urllib.request.Request(url + path, data=data, headers=head), timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def get_flows(url):
    try:
        d = request(url, '/flows')
        if isinstance(d, dict) and isinstance(d.get('flows'), list) and d.get('rev'):
            return d['flows'], str(d['rev'])
        why = 'an unexpected answer'
    except urllib.error.HTTPError as e:
        why = 'a login is needed' if e.code in (401, 403) else f'HTTP {e.code}'
    except (OSError, ValueError) as e:
        why = str(getattr(e, 'reason', e))
    raise Stop('unreachable', f'Home Assistant cannot reach the Node-RED app ({why}). Is it running? This button '
                              f'only works with the Node-RED app in Home Assistant. {MANUAL}', detail=why)


def missing_types(url, nodes):
    """Node types Node-RED does not have. With one missing it starts no flow at all, also not the user's own."""
    try:
        have = {t for s in request(url, '/nodes') if s.get('enabled') and not s.get('err') for t in s.get('types') or []}
    except (OSError, ValueError, AttributeError, TypeError) as e:
        raise Stop('unreachable', f'Node-RED did not list its nodes ({e}). Nothing was changed. Try again.')
    return sorted({n['type'] for n in nodes} - have - NO_NODE)


# ---- flows ------------------------------------------------------------------------------------------------
def tab_name(label):
    """'HBC+ Strategy Price v1.4.0' -> 'HBC+ Strategy Price', also from an older name."""
    name = re.sub(r'\s+v\d+(\.\d+)*.*$', '', str(label or '')).strip()
    return OLD_NAMES.get(name, name)


def tab_version(label):
    m = re.search(r'\sv(\d+(?:\.\d+)*)', str(label or ''))
    return m.group(1) if m else None


def ver(v):
    return ([int(x) for x in str(v).split('.')] + [0, 0, 0])[:3]


def newest(tabs):
    vs = [v for v in (tab_version(t.get('label')) for t in tabs) if v]
    return max(vs, key=ver) if vs else None


def tabs_of(nodes):
    return [n for n in nodes if n.get('type') == 'tab']


def hbc_tabs(nodes):
    """The tabs of the original HBC. A tab of the user that only has such a name stays."""
    tabs = {t['id']: t for t in tabs_of(nodes) if HBC_TAB.fullmatch(str(t.get('label') or '').strip())}
    text = dict.fromkeys(tabs, '')
    for n in nodes:
        if n.get('z') in tabs:
            text[n['z']] += json.dumps(n)
    return [t for i, t in tabs.items() if any(s in text[i] for s in HBC_INSIDE)]


def named(version, hbc):
    """What a set of tabs is called: '1.3.2', or 'HBC v4.15.1' when there are only tabs of the original HBC."""
    return version or (f'HBC v{newest(hbc)}' if newest(hbc) else 'HBC' if hbc else None)


def valid(nodes):
    return (isinstance(nodes, list) and nodes and all(isinstance(n, dict) and n.get('id') and n.get('type') for n in nodes)
            and len({n['id'] for n in nodes}) == len(nodes))


def load_release(path):
    try:
        with open(path, encoding='utf-8') as f:
            nodes = json.load(f)
    except (OSError, ValueError) as e:
        raise Stop('no_release', f'hbc-plus-all-flows.json is missing or damaged ({type(e).__name__}). Copy the whole '
                                 'folder packages/hbc_plus of the release again.')
    tabs = tabs_of(nodes) if valid(nodes) else []
    names = [tab_name(t.get('label')) for t in tabs]
    if (not tabs or len(set(names)) != len(names) or not all(n.startswith('HBC+ ') for n in names)
            or len({tab_version(t.get('label')) for t in tabs}) != 1 or not newest(tabs)):
        raise Stop('no_release', 'hbc-plus-all-flows.json is not a complete HBC+ release. Copy the whole folder '
                                 'packages/hbc_plus of the release again.')
    return nodes


def folder(release):
    """Versions of the files next to this script. Home Assistant reads package files only when it starts, so after
    copying a new release these are newer than what it runs."""
    files = {}
    # v2.0: also in subfolders (drivers/)
    for base, name in sorted((b, n) for b, _, names in os.walk(HERE) for n in names):
        if not re.fullmatch(r'hbc_\w+\.yaml', name):
            continue
        with open(os.path.join(base, name), encoding='utf-8') as f:
            m = re.search(r'name: "HBC version (hbc_\w+)"\n(?:[ \t]+[^\n]*\n)*?[ \t]+state: "([\d.]+)"', f.read())
        if m and name == m[1] + '.yaml':       # not a copy such as hbc_control_old.yaml
            files[m[1]] = m[2]
    try:
        with open(release, encoding='utf-8') as f:
            vs = re.findall(r'"label": *"HBC\+ [^"]* v(\d+(?:\.\d+)*)"', f.read())
    except (OSError, ValueError):
        vs = []
    return files, max(vs, key=ver) if vs else None


def content(n):
    return {k: v for k, v in n.items() if k not in LAYOUT}


def works(n):
    """What a node does, without what the Node-RED editor changes by itself or what is only for the eye: position, size,
    group and shown label, empty fields, whether a debug node is on, and the way back that a 'link in' keeps of a link
    from another tab. Two nodes with the same result work the same."""
    out = {k: v for k, v in content(n).items() if k not in ('g', 'l') and v not in (None, '', [], {})}
    if not out.get('disabled'):
        out.pop('disabled', None)
    if n['type'] == 'debug':
        out.pop('active', None)
    if n['type'] == 'link in':
        out.pop('links', None)
    elif 'links' in out:
        out['links'] = sorted(out['links'])
    return out


def differences(new, live):
    """Names of the nodes that work differently in live than in new; empty when the tabs are up to date."""
    a, b = ({n['id']: n for n in x if n['type'] != 'group'} for x in (new, live))
    label = {t['id']: tab_name(t.get('label')) for t in tabs_of(live) + tabs_of(new)}
    out = set()
    for i in a.keys() | b.keys():
        if i in a and i in b and works(a[i]) == works(b[i]):
            continue
        n = b.get(i) or a[i]
        out.add(label[i] if n['type'] == 'tab' else f'{label.get(n.get("z"), "?")}: {n.get("name") or n["type"]}')
    return sorted(out)


def digest(n):
    return hashlib.sha256(json.dumps(content(n), sort_keys=True).encode('utf-8')).hexdigest()[:16]


def inside(nodes, tab_ids):
    return [n for n in nodes if n['id'] in tab_ids or n.get('z') in tab_ids]


def swap(live, source, exact=False, names=()):
    """live with its HBC+ tabs replaced by those of source. exact (restore): source as it was, also with copies;
    otherwise each tab takes over the environment variables and the disabled state of the live one. names: more HBC+
    tabs to take out, for a restore of a release that did not have them. The tabs of the original HBC in live go; exact
    puts back those of source."""
    theirs = {t['id'] for t in hbc_tabs(source)}
    known = {tab_name(t.get('label')) for t in tabs_of(source) if t['id'] not in theirs} | set(names)
    src = {t['id'] for t in tabs_of(source) if tab_name(t.get('label')) in known} | theirs
    old_tabs = [t for t in tabs_of(live) if tab_name(t.get('label')) in known]
    plus = {t['id'] for t in old_tabs}
    old = plus | {t['id'] for t in hbc_tabs(live)}
    if not old and not exact:
        raise Stop('no_tabs', 'There are no HBC+ tabs in Node-RED yet. Import them once by hand as in the installation '
                              'guide, step 3.')
    keep = [n for n in live if n['id'] not in old and n.get('z') not in old]
    have = {n['id']: n for n in keep}
    new = copy.deepcopy(inside(source, src))

    clash = sorted({have[n['id']].get('label') or have.get(have[n['id']].get('z'), {}).get('label') or n['id']
                    for n in new if n['id'] in have})
    if clash:
        raise Stop('clash', f'These tabs use the same node ids as HBC+: {", ".join(clash[:5])}. They are renamed '
                            'tabs of the original HBC or of HBC+. Follow Migrating from HBC in the installation guide, or give '
                            'the tab its HBC+ name back.', detail=', '.join(clash[:5]))

    if not exact:
        for t in new:
            if t['type'] != 'tab':
                continue
            mine = [o for o in old_tabs if tab_name(o.get('label')) == tab_name(t.get('label'))]
            if not mine:
                continue
            # of several copies: an enabled one first, then the one with the id of the release
            best = sorted(mine, key=lambda o: (bool(o.get('disabled')), o['id'] != t['id']))[0]
            t['disabled'] = bool(best.get('disabled'))
            env = {e['name']: e for e in best.get('env') or [] if e.get('name')}
            names = [e['name'] for e in t.get('env') or []]
            merged = [env.get(e['name'], e) for e in t.get('env') or []] + [e for k, e in env.items() if k not in names]
            if merged:
                t['env'] = copy.deepcopy(merged)
        # the Home Assistant server the live HBC+ tabs use, or those of the original HBC; without one, the only one there is
        servers = [n['id'] for n in keep if n['type'] == 'server']
        used = ([n['server'] for n in inside(live, plus) if n.get('server') in servers]
                or [n['server'] for n in inside(live, old) if n.get('server') in servers])
        server = max(sorted(set(used)), key=used.count) if used else servers[0] if len(servers) == 1 else None
        if not server:
            raise Stop('server', 'The HBC+ tabs have no working Home Assistant server node, and it is not clear which '
                                 f'one to use ({len(servers)} found). {MANUAL}')
        release_servers = {n['id'] for n in source if n['type'] == 'server'}
        for n in new:
            if n.get('server') in release_servers:
                n['server'] = server
        # other config nodes of the release that Node-RED does not have yet (global-config: only export information)
        new += [copy.deepcopy(n) for n in source if not n.get('z') and n['id'] not in have
                and n['type'] not in ('tab', 'server', 'global-config')]

    # the new tabs take the place of the first tab that goes
    at = next((i for i, n in enumerate(live) if n['id'] in old), None)
    at = len(keep) if at is None else len([n for n in live[:at] if n['id'] in have])
    return keep[:at] + new + keep[at:], old_tabs


# ---- backups ----------------------------------------------------------------------------------------------
def save(folder, kind, nodes, version):
    """Write a backup, read it back, and keep the newest KEEP of this kind."""
    now = datetime.datetime.now()
    path = os.path.join(folder, f'{kind}-{now:%Y%m%d-%H%M%S-%f}-v{version or "unknown"}.json')
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        write(path, {'created': now.isoformat(timespec='seconds'), 'hbc_version': version, 'flows': nodes})
        with open(path, encoding='utf-8') as f:
            if json.load(f)['flows'] != nodes:
                raise ValueError('the copy differs')
    except (OSError, ValueError, KeyError) as e:
        raise Stop('backup', f'The backup in {folder} could not be made ({e}). Nothing was changed.', detail=str(e))
    for name in backups(folder, kind)[KEEP:]:
        try:
            os.remove(os.path.join(folder, name))
        except OSError:
            pass
    return path


def write(path, data):
    tmp = path + '.tmp'
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def backups(folder, kind):
    """File names, newest first."""
    try:
        return sorted((f for f in os.listdir(folder) if f.startswith(kind + '-') and f.endswith('.json')), reverse=True)
    except OSError:
        return []


def previous(folder, live, names):
    """What the newest backup has (see named) when its tabs differ from the live ones: there is something to go back to."""
    try:
        with open(os.path.join(folder, backups(folder, 'before')[0]), encoding='utf-8') as f:
            old = json.load(f)
        a, b = ({n['id']: content(n) for n in inside(x, {t['id'] for t in tabs_of(x) if tab_name(t.get('label')) in names}
                                                     | {t['id'] for t in hbc_tabs(x)})}
                for x in (old['flows'], live))
        return named(old.get('hbc_version'), hbc_tabs(old['flows'])) if a != b else None
    except (IndexError, OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def own_changes(folder, live, old_tabs):
    """Names of nodes changed since the last update with this script; None when it did not install these tabs."""
    try:
        with open(os.path.join(folder, 'installed.json'), encoding='utf-8') as f:
            data = json.load(f)
        was, version = data['nodes'], data['version']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    ids = {t['id'] for t in old_tabs}
    now = {n['id']: n for n in inside(live, ids)}
    if not ids & set(was) or version != newest(old_tabs):
        return None
    label = {t['id']: tab_name(t.get('label')) for t in old_tabs}
    out = []
    for i, n in now.items():
        if n['type'] in ('tab', 'group'):       # tab settings are kept; a group is only a frame
            continue
        if was.get(i, {}).get('hash') != digest(n):
            out.append(f'{label.get(n.get("z"), "?")}: {n.get("name") or n["type"]}')
    out += [f'{w["tab"]}: {w["name"]} (deleted)' for i, w in was.items() if i not in now and w['type'] not in ('tab', 'group')]
    return sorted(out)


def remember(folder, nodes, names):
    """What this script installed, so that the next check can name the user's own changes."""
    tabs = {t['id']: tab_name(t.get('label')) for t in tabs_of(nodes) if tab_name(t.get('label')) in names}
    data = {n['id']: {'hash': digest(n), 'type': n['type'], 'name': n.get('name') or n['type'],
                      'tab': tabs.get(n.get('z'), '')} for n in inside(nodes, set(tabs))}
    try:
        write(os.path.join(folder, 'installed.json'), {'version': newest([t for t in tabs_of(nodes) if t['id'] in tabs]), 'nodes': data})
    except OSError:
        pass


# ---- commands ---------------------------------------------------------------------------------------------
def send(url, nodes, rev):
    """One request with all flows; returns True, or None when Node-RED did not confirm it."""
    try:
        request(url, '/flows', {'rev': rev, 'flows': nodes}, WRITE_TIMEOUT)
    except urllib.error.HTTPError as e:
        if e.code == 409:
            raise Stop('changed', 'Somebody deployed in Node-RED in the meantime. Nothing was changed. Check again.')
        if e.code < 500:
            raise Stop('refused', f'Node-RED refused the new tabs (HTTP {e.code}). Nothing was changed. {MANUAL}')
    except (OSError, ValueError):
        pass   # no (readable) answer: look at what Node-RED has now
    try:
        now, _ = get_flows(url)
    except Stop:
        return None
    if {n['id']: content(n) for n in now} == {n['id']: content(n) for n in nodes}:
        return True
    return None


def expected(nodes, names):
    """The enabled HBC+ tabs: only those report their version to 'HBC+ health'."""
    return sorted({tab_name(t.get('label')) for t in tabs_of(nodes)
                   if tab_name(t.get('label')) in names and not t.get('disabled')})


def plan(a):
    release = load_release(a.release)
    live, rev = get_flows(a.url)
    if not valid(live):
        raise Stop('unreachable', f'Node-RED returned flows that cannot be read. {MANUAL}')
    names = {tab_name(t.get('label')) for t in tabs_of(release)}
    new, old_tabs = swap(live, release)
    hbc = hbc_tabs(live)
    to, frm = newest(tabs_of(release)), newest(old_tabs)
    if frm and ver(frm) > ver(to):
        raise Stop('older', f'Node-RED has HBC+ v{frm}, which is newer than the v{to} in packages/hbc_plus. Copy the '
                            'folder packages/hbc_plus of the newest release first.', detail=f'v{frm} / v{to}')
    ours = {n['id'] for n in release}
    lacking = missing_types(a.url, [n for n in new if n['id'] in ours])
    if lacking:
        raise Stop('types', f'Node-RED does not have these node types: {", ".join(lacking)}. Install them first: without '
                            'them Node-RED would start no flow at all.', detail=', '.join(lacking))
    count = {}
    for t in old_tabs:
        count[tab_name(t.get('label'))] = count.get(tab_name(t.get('label')), 0) + 1
    differs = differences(new, live)
    current = not differs
    server = {n['id']: n for n in new if n['type'] == 'server'}
    used = {n.get('server') for n in inside(new, {t['id'] for t in tabs_of(new) if tab_name(t.get('label')) in names})}
    no_global = any(not server[i].get('enableGlobalContextStore') for i in used if i in server)
    changes = own_changes(a.backups, live, old_tabs)
    ids = {n['id'] for n in new}
    was = {n['id'] for n in live}
    gone = was - ids
    # a link of a tab of the user that points to a node that goes, for example into a second copy
    mine = {n['id']: n for n in new if n['id'] in was and n['type'] in ('link out', 'link call')}
    broken = sorted({n.get('name') or n['type'] for n in mine.values() if set(n.get('links') or []) & gone
                     and tab_name(next((t.get('label') for t in tabs_of(new) if t['id'] == n.get('z')), '')) not in names})
    info = dict(rev=rev, from_version=frm, from_name=named(frm, hbc), to_version=to, current=current,
                differs=differs[:10] if frm == to else [], differs_count=len(differs),
                hbc_tabs=[str(t['label']).strip() for t in hbc],
                duplicates=[{'name': k, 'count': c} for k, c in sorted(count.items()) if c > 1],
                added=sorted(names - set(count)), tabs=len(names), own_tabs=len(tabs_of(live)) - len(old_tabs) - len(hbc),
                own_changes=(changes or [])[:20],
                own_changes_known=changes is not None,
                expect=expected(new, names), no_global=no_global, broken_links=broken[:5],
                previous=previous(a.backups, live, names), files=folder(a.release)[0])
    return live, new, names, info


def check(a):
    _, _, _, info = plan(a)
    msg = (f'The HBC+ tabs in Node-RED are up to date (v{info["to_version"]}).' if info['current']
           else f'Ready to install the HBC+ tabs v{info["to_version"]}. The tabs of the original HBC go: '
                f'{", ".join(info["hbc_tabs"])}.' if info['hbc_tabs']
           else f'The tabs are v{info["to_version"]} already, but not the same as in the release. Replacing puts them back.'
           if info['from_version'] == info['to_version']
           else f'Ready to replace the HBC+ tabs: v{info["from_version"] or "?"} to v{info["to_version"]}.')
    return dict(ok=True, code='current' if info['current'] else 'ready', message=msg, changed='no', **info)


def files(a):
    have, flows = folder(a.release)
    vs = [v for v in list(have.values()) + [flows] if v]
    return dict(ok=True, code='files', message='', changed='no', files=have, flows=flows,
                version=max(vs, key=ver) if vs else None)


def update(a):
    live, new, names, info = plan(a)
    if a.to and a.to != info['to_version']:
        raise Stop('files_changed', 'The files in packages/hbc_plus changed since the check. Nothing was changed. Check again.')
    if a.rev != info['rev']:
        raise Stop('changed', 'The flows in Node-RED changed since the check. Nothing was changed. Check again.')
    if info['current']:
        return dict(ok=True, code='current', message='The HBC+ tabs were up to date already.', changed='no', **info)
    path = save(a.backups, 'before', live, info['from_version'])
    info.update(backup=os.path.basename(path), previous=info['from_name'])
    if send(a.url, new, info['rev']) is None:
        raise Stop('unconfirmed', 'Node-RED did not confirm the new tabs.', 'unknown', **info)
    remember(a.backups, new, names)
    return dict(ok=True, code='sent', message=f'Node-RED has the tabs of v{info["to_version"]}.', changed='yes', **info)


def restore(a):
    files = backups(a.backups, 'before')
    if not files:
        raise Stop('no_backup', f'There is no backup in {a.backups}.')
    try:
        with open(os.path.join(a.backups, files[0]), encoding='utf-8') as f:
            old = json.load(f)
        nodes = old['flows']
    except (OSError, ValueError, KeyError, TypeError):
        nodes, old = None, {}
    if not valid(nodes):
        raise Stop('no_backup', f'The backup {files[0]} is damaged. Nothing was changed.')
    live, rev = get_flows(a.url)
    names = {tab_name(t.get('label')) for t in tabs_of(load_release(a.release))}
    hbc = {t['id'] for t in tabs_of(nodes) if tab_name(t.get('label')) in names}
    theirs = hbc_tabs(nodes)
    hbc |= {t['id'] for t in theirs}
    # only the tabs of HBC+ and the original HBC in the backup: changes to other tabs since then stay
    new, old_tabs = swap(live, inside(nodes, hbc), exact=True, names=names)
    servers = {n['id'] for n in new if n['type'] == 'server'}
    if any(n.get('server') and n['server'] not in servers for n in inside(new, hbc)):
        raise Stop('server', 'The Home Assistant server node of the previous tabs is gone. Nothing was changed.')
    lacking = missing_types(a.url, inside(new, hbc))
    if lacking:
        raise Stop('types', f'Node-RED does not have these node types any more: {", ".join(lacking)}. Nothing was changed.',
                   detail=', '.join(lacking))
    info = dict(from_version=newest(old_tabs), to_version=old.get('hbc_version'), backup=files[0],
                to_name=named(old.get('hbc_version'), theirs), hbc_tabs=[str(t['label']).strip() for t in theirs],
                expect=expected(new, names), previous=None)
    if not a.failed:
        save(a.backups, 'replaced', live, info['from_version'])
    if send(a.url, new, rev) is None:
        raise Stop('unconfirmed', 'Node-RED did not confirm the previous tabs.', 'unknown', **info)
    remember(a.backups, new, names)
    return dict(ok=True, code='sent', message=f'Node-RED has the previous tabs again '
                f'({"v" if info["to_version"] else ""}{info["to_name"] or "?"}).',
                changed='yes', **info)


def main():
    p = argparse.ArgumentParser(description='Replace the HBC+ tabs in Node-RED')
    p.add_argument('command', choices=['check', 'files', 'update', 'restore'])
    p.add_argument('--rev', default='')
    p.add_argument('--to', default='')
    p.add_argument('--failed', action='store_true')
    p.add_argument('--url', default=URL)
    p.add_argument('--release', default=RELEASE)
    p.add_argument('--backups', default=BACKUPS)
    a = p.parse_args()
    try:
        out = {'check': check, 'files': files, 'update': update, 'restore': restore}[a.command](a)
    except Stop as e:
        out = e.out
    except Exception as e:   # a bug: never leave Home Assistant without an answer
        out = dict(ok=False, code='error', message=f'Unexpected error: {type(e).__name__}: {e}', changed='unknown')
    print(json.dumps(out, ensure_ascii=False))


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    main()
