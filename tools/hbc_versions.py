"""Shared helpers for tools/check-versions.py and tools/set-version.py (HBC+ version check, v1.3).

Where HBC+ keeps its version, per part:
  packages   packages/hbc_plus/hbc_<name>.yaml  sensor 'HBC version hbc_<name>'   state: "X.Y.Z"
             (not packages/hbc_config.yaml: that file is the user's own)
  flows      node-red/*.json                 const VERSION = 'X.Y.Z' (every 'HBC+ version' node and
                                             'HBC+ health'), tab names '<tab> vX.Y.Z', and the
                                             EXPECTED_PACKAGES list in 'HBC+ health'
  dashboard  dashboards/hbc_plus.yaml        (and the Dutch dashboards/hbc_plus.nl.yaml, same numbers)
                                             {%- set dash = 'X.Y.Z' -%} in every card that needs it (the
                                             header, the version card, the update card, the Versions
                                             table), the Overview heading 'Status & control (vX.Y.Z)',
                                             and the numbers in two visibility conditions:
                                             sensor.hbc_release_number (major x 100 + minor) and
                                             sensor.hbc_release_dashboard_number (major x 10000 +
                                             minor x 100 + patch); a card shown for exactly this
                                             release uses the range above: N-1 / below: N+1
  drivers    custom_components/hbc_plus_drivers/   "version" in manifest.json and VERSION = "X.Y.Z" in
                                             its const.py (v2.0: HomePower's battery drivers; the vendored homepower/
                                             folder has no HBC+ version of its own)
  manifest   versions.json                   every part and its version; Home Assistant reads it from
                                             GitHub at the release tag (update check)
Only the Python standard library is used, so the scripts also run in a GitHub Action.
"""
import json
import os
import re

VER = r'\d+\.\d+\.\d+'


def mm(v):
    return '.'.join(str(v).split('.')[:2])


def key(v):
    return tuple(int(x) for x in str(v).split('.'))


def num(v):
    a, b = (int(x) for x in str(v).split('.')[:2])
    return a * 100 + b


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def write(p, s):
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(s)


FLOWS_COPY = os.path.join('packages', 'hbc_plus', 'hbc-plus-all-flows.json')   # v1.4: the copy hbc_update_flows.py installs
PKG_DIR = os.path.join('packages', 'hbc_plus')   # the HBC+ package files; packages/hbc_config.yaml is the user's own


def _package_files(root):
    """name -> path of every HBC+ package file under packages/hbc_plus/, subfolders included (v2.0: drivers
    may sit in a folder of their own, e.g. modbus/hbc_driver_marstek.yaml). Home Assistant's
    !include_dir_named also reads subfolders and names a package by its file name, so names stay unique."""
    d = os.path.join(root, PKG_DIR)
    out = {}
    for base, dirs, files in os.walk(d):
        dirs[:] = sorted(x for x in dirs if not x.startswith(('.', '__')))
        for f in files:
            if f.startswith('hbc_') and f.endswith('.yaml') and f != 'hbc_config.yaml':
                if f[:-5] in out:
                    raise SystemExit(f'two package files named {f}: {out[f[:-5]]} and {os.path.join(base, f)}')
                out[f[:-5]] = os.path.join(base, f)
    return out


def package_path(root, name):
    return _package_files(root).get(name, os.path.join(root, PKG_DIR, name + '.yaml'))


def package_rel(root, name):
    """'packages/hbc_plus/modbus/hbc_driver_marstek.yaml' style path, for messages and release notes."""
    return os.path.relpath(package_path(root, name), root).replace(os.sep, '/')


def package_names(root):
    return sorted(_package_files(root))


def package_re(name):
    return re.compile(r'(unique_id: hbc_version_' + re.escape(name) +
                      r'\n(?:[ \t]+[^\n]*\n)*?[ \t]+state: ")(' + VER + r')(")')


DRIVERS_DIR = os.path.join('custom_components', 'hbc_plus_drivers')   # v2.0: the HBC+ battery drivers integration
DRIVERS_PART = 'hbc_plus_drivers'
MANIFEST_VER_RE = re.compile(r'("version":\s*")(' + VER + r')(")')
CONST_PY_RE = re.compile(r'^(VERSION = ")(' + VER + r')(")', re.M)


def drivers_versions(root):
    """{place: version} of the HBC+ battery drivers integration; {} when the repository has none."""
    d = os.path.join(root, DRIVERS_DIR)
    if not os.path.isdir(d):
        return {}
    out = {}
    for f, rx in (('manifest.json', MANIFEST_VER_RE), ('const.py', CONST_PY_RE)):
        p = os.path.join(d, f)
        m = rx.search(read(p)) if os.path.exists(p) else None
        out[f'{DRIVERS_DIR}/{f}'.replace(os.sep, '/')] = m.group(2) if m else None
    return out


def flow_files(root):
    d = os.path.join(root, 'node-red')
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith('.json'))


CONST_RE = re.compile(r"(const VERSION = ')(" + VER + r")(';)")
EXPECTED_RE = re.compile(r'(const EXPECTED_PACKAGES = )(\[[^\]]*\])(;)')
PKG_LIST_RE = re.compile(r'(\{%- set hbc_packages = )(\[[^\]]*\])( -%\})')   # hbc_control.yaml, sensor.hbc_package_version
DASH_RE = re.compile(r"(\{%-? set dash = ')(" + VER + r")(' -?%\})")
CARD_NUM_RE = re.compile(r'(entity: sensor\.hbc_release_number\n\s+(?:below|above): )(\d+)(?!\d|\n\s+below:)')
# 'Exactly this release' (sensor.hbc_release_number = N): above: N-1 / below: N+1
CARD_RANGE_RE = re.compile(r'(entity: sensor\.hbc_release_number\n\s+above: )(\d+)(\n\s+below: )(\d+)')
HEADING_RE = re.compile(r'(heading: Status & (?:control|bediening) \(v)(' + VER + r')((?: - [^)\n]+)?\)\n)')   # optional ' - RC3' while in development
SUFFIX_RE = re.compile(r'heading: Status & (?:control|bediening) \(v' + VER + r'( - [^)\n]+)\)')
ANY_HEADING_RE = re.compile(r'(heading: Status & (?:control|bediening)\b[^\n]*)')   # every version heading, read or not
DASHBOARDS = ['hbc_plus.yaml', 'hbc_plus.nl.yaml']   # English and Dutch dashboard: same version numbers
DASH_NUM_RE = re.compile(r'(entity: sensor\.hbc_release_dashboard_number\n\s+above: )(\d+)')


def full_num(v):
    a, b, c = (int(x) for x in str(v).split('.'))
    return a * 10000 + b * 100 + c


def load_flows(path):
    """A Node-RED export as a list of nodes, and whether writing it back keeps the file byte for byte."""
    raw = read(path)
    data = json.loads(raw)
    return data, dump_flows(data) == raw


def dump_flows(data):
    return json.dumps(data, indent=4, ensure_ascii=False)


def strings(node):
    """The text fields of a node that can carry code or a version."""
    return [k for k, v in node.items() if isinstance(v, str)]


def tab_labels(data):
    return [n.get('label', '') for n in data if isinstance(n, dict) and n.get('type') == 'tab']


def collect(root):
    """Every version HBC+ carries, as {part: {place: version}}."""
    out = {'packages': {}, 'flows': {}, 'dashboard': {}, 'drivers': drivers_versions(root)}
    for name in package_names(root):
        m = package_re(name).search(read(package_path(root, name)))
        out['packages'][name] = m.group(2) if m else None
    for p in flow_files(root):
        data, _ = load_flows(p)
        f = os.path.basename(p)
        i = 0
        for n in data:
            for k in strings(n):
                for m in CONST_RE.finditer(n[k]):
                    i += 1
                    out['flows'][f'{f} VERSION #{i}'] = m.group(2)
                m = EXPECTED_RE.search(n[k])
                if m:
                    out['flows'][f'{f} EXPECTED_PACKAGES'] = json.loads(m.group(2))
        for lab in tab_labels(data):
            m = re.search(r' v(\d+\.\d+\.\d+)$', lab)
            out['flows'][f'{f} tab "{lab}"'] = m.group(1) if m else None
    out['package_lists'] = [json.loads(m.group(2)) for m in PKG_LIST_RE.finditer(
        read(package_path(root, 'hbc_control')))]
    for d in DASHBOARDS:
        dp = os.path.join(root, 'dashboards', d)
        if not os.path.exists(dp):
            continue
        s = read(dp)
        t = '' if d == 'hbc_plus.yaml' else f' ({d})'
        for i, m in enumerate(DASH_RE.finditer(s)):
            out['dashboard'][f'dash constant{t} #{i + 1}'] = m.group(2)
        for i, m in enumerate(CARD_NUM_RE.finditer(s)):
            out['dashboard'][f'version card number{t} #{i + 1}'] = int(m.group(2))
        for i, m in enumerate(CARD_RANGE_RE.finditer(s)):
            out['dashboard'][f'release range{t} #{i + 1}'] = (int(m.group(2)), int(m.group(4)))
        for i, m in enumerate(DASH_NUM_RE.finditer(s)):
            out['dashboard'][f'update card number{t} #{i + 1}'] = int(m.group(2))
        for i, m in enumerate(HEADING_RE.finditer(s)):
            out['dashboard'][f'dash heading{t} #{i + 1}'] = m.group(2)
        # v1.3: a heading HEADING_RE cannot read would otherwise be skipped silently; a development suffix such as
        # ' - RC3' is read (and only refused when tagging, see check-versions.py --tag)
        out.setdefault('bad_headings', []).extend(
            f'dashboards/{d}: {h.strip()}' for h in ANY_HEADING_RE.findall(s) if not HEADING_RE.search(h + '\n'))
        out.setdefault('heading_suffixes', []).extend(
            f'dashboards/{d}: {m.group(0)}' for m in SUFFIX_RE.finditer(s))
    return out


def parts(root):
    """{part: version} as a release ships it: each package file, 'flows' and 'dashboard'.
    None for a part whose places disagree (tools/check-versions.py says where)."""
    v = collect(root)
    out = {}
    fl = {x for k, x in v['flows'].items() if 'VERSION' in k}
    out['flows'] = fl.pop() if len(fl) == 1 else None
    da = {x for k, x in v['dashboard'].items() if k.startswith('dash')}
    out['dashboard'] = da.pop() if len(da) == 1 else None
    out.update(v['packages'])
    if v['drivers']:
        dv = set(v['drivers'].values())
        out[DRIVERS_PART] = dv.pop() if len(dv) == 1 and None not in dv else None
    return out


def manifest(root):
    """The content of versions.json."""
    p = parts(root)
    ok = [x for x in p.values() if x]
    return {'release': max(ok, key=key) if ok else None,
            'parts': {k: p[k] for k in sorted(p, key=lambda k: (k.startswith('hbc_'), k))}}


def manifest_text(root):
    return json.dumps(manifest(root), indent=2) + '\n'


def check_flow_files(root):
    """Every tab sits in hbc-plus-all-flows.json and in its own file under node-red/; both must hold the same
    nodes. Node-RED's 'global-config' export nodes are ignored: every export writes its own."""
    errors = []
    d = os.path.join(root, 'node-red')
    allp = os.path.join(d, 'hbc-plus-all-flows.json')
    if not os.path.exists(allp):
        return ['node-red: hbc-plus-all-flows.json missing']
    cp = os.path.join(root, FLOWS_COPY)
    if not os.path.exists(cp) or read(cp) != read(allp):
        errors.append(f'{FLOWS_COPY} is not the same as node-red/hbc-plus-all-flows.json: copy that file over it')
    allf = [n for n in json.loads(read(allp)) if n.get('type') != 'global-config']
    by_id = {n['id']: n for n in allf}
    tabs = {n['id']: n.get('label', '') for n in allf if n.get('type') == 'tab'}
    seen = {}
    for p in flow_files(root):
        f = os.path.basename(p)
        if f == 'hbc-plus-all-flows.json':
            continue
        nodes = [n for n in json.loads(read(p)) if n.get('type') != 'global-config']
        tids = [n['id'] for n in nodes if n.get('type') == 'tab']
        for t in tids:
            if t in seen:
                errors.append(f'node-red: tab {tabs.get(t, t)!r} is in {seen[t]} and in {f}')
            seen[t] = f
        ids = {n['id'] for n in nodes}
        for n in nodes:
            if n['id'] not in by_id:
                errors.append(f'node-red/{f}: node {n.get("name") or n["type"]} ({n["id"]}) is not in hbc-plus-all-flows.json')
            elif n != by_id[n['id']]:
                errors.append(f'node-red/{f}: node {n.get("name") or n["type"]} ({n["id"]}) differs from hbc-plus-all-flows.json')
        for n in allf:
            if n.get('z') in tids and n['id'] not in ids:
                errors.append(f'node-red/{f}: node {n.get("name") or n["type"]} ({n["id"]}) of hbc-plus-all-flows.json is missing')
    for t, lab in tabs.items():
        if t not in seen:
            errors.append(f'node-red: tab {lab!r} has no file of its own')
    return errors


# Files a user copies from a release, and the part each belongs to (None = no version of its own)
def part_of(path):
    if path in ('packages/hbc_config.yaml', 'packages/hbc_plus/hbc_config.yaml'):
        return 'hbc_config (yours: compare by hand)'
    if path.startswith('packages/hbc_plus/') and path.endswith('.yaml') and path.rsplit('/', 1)[1].startswith('hbc_'):
        return path.rsplit('/', 1)[1][:-5]   # v2.0: also files in a subfolder (drivers)
    # releases before the merge (v1.3) kept every package file directly in packages/
    if path.startswith('packages/hbc_') and '/' not in path[len('packages/'):] and path.endswith('.yaml'):
        return path[len('packages/'):-5]
    if path == 'packages/hbc_plus/hbc_update_flows.py':
        return 'hbc_control'   # its scripts and version are there
    if path == 'packages/hbc_plus/hbc-plus-all-flows.json':
        return 'flows'
    if path.startswith('node-red/') and path.endswith('.json') and '/examples/' not in path:
        return 'flows'
    if path in ('dashboards/hbc_plus.yaml', 'dashboards/hbc_plus.nl.yaml'):
        return 'dashboard'
    if path.startswith('www/hbc-plus/'):
        return 'www'
    if path.startswith('custom_components/hbc_plus_drivers/'):
        return DRIVERS_PART
    return None


# ---- release-day wording (HBC+ v1.3) ---------------------------------------------------------------------
# While a release is in development the docs say 'planned' / 'gepland' / 'in development' / 'in ontwikkeling'.
# tools/set-version.py --released YYYY-MM-DD rewrites those lines; check-versions.py --tag refuses a tag while any
# of them is left. Each rule: (file, regex with the release's major.minor or full version, replacement).
MONTHS_EN = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
             'November', 'December']
MONTHS_NL = ['januari', 'februari', 'maart', 'april', 'mei', 'juni', 'juli', 'augustus', 'september', 'oktober',
             'november', 'december']
PLANNED_RE = re.compile(r'planned|gepland|in development|in ontwikkeling', re.I)


def release_rules(rel, date):
    """[(file, pattern, replacement)] that turn the 'planned' wording of release rel into 'released on date'."""
    y, m, d = (int(x) for x in date.split('-'))
    en, nl = f'{d} {MONTHS_EN[m - 1]} {y}', f'{d} {MONTHS_NL[m - 1]} {y}'
    v, mmv = re.escape(rel), re.escape(mm(rel))
    mmd = mm(rel).replace('.', '')
    return [
        # README: 'Current version' line becomes this release; the 'Next:' line goes
        ('README.md', r'^\*\*Current version: v[^\n]*\n', f'**Current version: v{rel}** ({en}) · '
         f'[Download](https://github.com/CodeRubbere/HASS-HBC-Plus/releases/latest) · '
         f'[What\'s new in v{mm(rel)}](docs/user-guide.en.md#whats-new-in-hbc-v{mmd}) · '
         f'[Release notes](docs/release-notes/v{mm(rel)}.md) · [Changelog](CHANGELOG.md)\n'),
        ('README.md', r'^\*\*Next: v' + mmv + r'\*\*, planned[^\n]*\n\n', ''),
        ('README.md', r'^\*\*Coming in v' + mmv + r'\*\* \(in development, planned for [^)]*\):', f'**New in v{mm(rel)}**:'),
        ('README.nl.md', r'^\*\*Huidige versie: v[^\n]*\n', f'**Huidige versie: v{rel}** ({nl}) · '
         f'[Download](https://github.com/CodeRubbere/HASS-HBC-Plus/releases/latest) · '
         f'[Nieuw in v{mm(rel)}](docs/gebruikershandleiding.nl.md#nieuw-in-hbc-v{mmd}) · '
         f'[Release notes](docs/release-notes/v{mm(rel)}.nl.md) · [Changelog](CHANGELOG.nl.md)\n'),
        ('README.nl.md', r'^\*\*Volgende: v' + mmv + r'\*\*, gepland[^\n]*\n\n', ''),
        ('README.nl.md', r'^\*\*Komt in v' + mmv + r'\*\* \(in ontwikkeling, gepland voor [^)]*\):', f'**Nieuw in v{mm(rel)}**:'),
        ('CHANGELOG.md', r'^(## \[' + v + r'\]) – planned [^\n]*', r'\1 – ' + en),
        ('CHANGELOG.nl.md', r'^(## \[' + v + r'\]) – gepland [^\n]*', r'\1 – ' + nl),
        ('docs/user-guide.en.md', r'^\*In development — release planned for [^*]*\*', f'*Released {en}*'),
        ('docs/gebruikershandleiding.nl.md', r'^\*In ontwikkeling — release gepland op [^*]*\*', f'*Uitgebracht op {nl}*'),
        ('node-red/README.md', r'\(v' + mmv + r', release planned [0-9-]+\)', f'(v{mm(rel)}, released {date})'),
    ]


def planned_leftovers(root, rel):
    """Lines that still announce release rel as planned / in development, or a README whose 'Current version' is
    not rel (empty list = ready to tag)."""
    out = []
    for f, rx, _ in release_rules(rel, '2000-01-01'):
        p = os.path.join(root, f)
        if os.path.exists(p):
            out += [f'{f}: {m.group(0).strip()[:90]}' for m in re.finditer(rx, read(p), re.M)
                    if PLANNED_RE.search(m.group(0))]
    for d in DASHBOARDS:
        p = os.path.join(root, 'dashboards', d)
        if os.path.exists(p):
            out += [f'dashboards/{d}: {m.group(0)} (development suffix)' for m in SUFFIX_RE.finditer(read(p))]
    for f, word in (('README.md', 'Current version'), ('README.nl.md', 'Huidige versie')):
        p = os.path.join(root, f)
        if os.path.exists(p) and not re.search(r'^\*\*' + word + r': v' + re.escape(rel) + r'\*\*', read(p), re.M):
            out.append(f'{f}: "{word}" is not v{rel}')
    return out
