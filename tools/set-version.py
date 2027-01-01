#!/usr/bin/env python3
"""Set the HBC+ version for a release (HBC+ v1.3).

  python3 tools/set-version.py 1.4.0                               minor release: every part
  python3 tools/set-version.py 1.3.1 hbc_phase_guard dashboard     patch release: only these parts
  python3 tools/set-version.py 1.3.1 flows                         patch release: only the flows
  python3 tools/set-version.py --released 2026-12-22              release day: 'planned' -> released

Parts: 'flows' (all Node-RED files together), 'dashboard', or a package file name
(hbc_phase_guard or hbc_phase_guard.yaml); 'all' = every part. A new major or minor version
always sets every part. hbc_config.yaml is never touched. Run tools/check-versions.py after it,
then write the CHANGELOG and the guides by hand.

What it changes:
  packages   the state of sensor hbc_version_<name>
  flows      const VERSION in every 'HBC+ version' node and in 'HBC+ health'; the EXPECTED_PACKAGES
             list (kept in step with packages/); every tab name '<tab> vX.Y.Z' and references
             to it (also in the packages and the current docs), and 'Part of **HBC+ vX.Y.Z**' /
             'HBC+ vX.Y.Z (open the'
  dashboard  the dash constants (header, version card, update card, Versions table), the version in the
             Overview heading 'Status & control (vX.Y.Z)', and the numbers in
             the visibility conditions of the version card and the update card (incl. the
             'exactly this release' range above: N-1 / below: N+1), and in Info & guides the links
             'Release Notes vX.Y' and 'Change log vX.Y.Z', and the upgrade popup (its release and the version of
             every part). Every release sets the dashboard: its version opens the popup (v1.5). The text 'Only for
             this release' in the popup is written by hand, next to its 'upgrade-extra vX.Y.Z' comment
  manifest   versions.json, written from all of the above

--released YYYY-MM-DD (release day, for the release in versions.json): the README 'Current version' line
(EN/NL) becomes that release and the 'Next:' line goes, 'Coming in vX.Y (in development, ...)' becomes
'New in vX.Y', the CHANGELOG headings (EN/NL), the 'In development' line under What's new in both guides and
the node-red/README.md title lose 'planned', and the Overview heading loses a suffix such as ' - RC3'. tools/check-versions.py --tag refuses the tag until this ran.
"""
import json
import os
import re
import sys

TAB_VER_RE = re.compile(r' v\d+\.\d+(?:\.\d+)?$')
# files outside node-red/ that quote tab names (history: CHANGELOGs and release notes are left alone)
TAB_REF_FILES = ['README.md', 'README.nl.md', 'node-red/README.md', 'docs/user-guide.en.md',
                 'docs/gebruikershandleiding.nl.md', 'docs/installation.en.md', 'docs/installatie.nl.md',
                 'docs/hbc-plus-for-beginners.en.md', 'docs/hbc-plus-voor-beginners.nl.md',
                 'dashboards/hbc_plus.yaml', 'dashboards/hbc_plus.nl.yaml']

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hbc_versions import (planned_leftovers, release_rules, manifest, CHANGELOG_RE, NOTES_RE, NOTES_URL_RE, CARD_NUM_RE, CARD_RANGE_RE, CONST_RE, DASH_NUM_RE, DASH_RE, DASHBOARDS, EXPECTED_RE, UPGRADE_PARTS_RE, UPGRADE_RES, upgrade_parts, FLOWS_COPY, HEADING_RE, PKG_LIST_RE, collect,  # noqa: E402
                          dump_flows, flow_files, full_num, load_flows, manifest_text, mm, num, package_names,
                          package_path, package_re, read, strings, tab_labels, write)


def released(root, date):
    """Rewrite the 'planned' wording of the release in versions.json to 'released on date'."""
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date or ''):
        sys.exit('--released needs a date: YYYY-MM-DD')
    rel = manifest(root)['release']
    changed = []
    for f, rx, rep in release_rules(rel, date):
        p = os.path.join(root, f)
        if not os.path.exists(p):
            continue
        s0 = read(p)
        s1 = re.sub(rx, (lambda m, rep=rep: m.expand(rep)) if '\\1' in rep else (lambda m, rep=rep: rep), s0,
                    count=1, flags=re.M)
        if s1 != s0:
            write(p, s1)
            changed.append(f)
    for d in DASHBOARDS:   # drop a development suffix such as ' - RC3' from the Overview heading
        p = os.path.join(root, 'dashboards', d)
        if os.path.exists(p):
            s0 = read(p)
            s1 = HEADING_RE.sub(lambda m: m.group(1) + m.group(2) + ')\n', s0)
            if s1 != s0:
                write(p, s1)
                changed.append('dashboards/' + d)
    print(f'v{rel} released {date}:\n  ' + '\n  '.join(sorted(set(changed)) or ['nothing to change']))
    left = planned_leftovers(root, rel)
    if left:
        print('Still to do by hand:\n  ' + '\n  '.join(left))
        sys.exit(1)


def main():
    args = sys.argv[1:]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if args[:1] == ['--released']:
        return released(root, args[1] if len(args) > 1 else None)
    if not args or not re.fullmatch(r'\d+\.\d+\.\d+', args[0]):
        sys.exit(__doc__)
    new, parts = args[0], [p[:-5] if p.endswith('.yaml') else p for p in args[1:]] or ['all']
    pk = package_names(root)
    for p in parts:
        if p not in pk + ['flows', 'dashboard', 'all']:
            sys.exit(f'Unknown part: {p}. Parts: flows, dashboard, all, ' + ', '.join(pk))
    cur = collect(root)
    current = max([x for x in cur['packages'].values() if x] +
                  [x for k, x in cur['flows'].items() if 'VERSION' in k] +
                  [x for k, x in cur['dashboard'].items() if k.startswith('dash')],
                  key=lambda v: tuple(int(i) for i in v.split('.')))
    minor = mm(new) != mm(current)
    if minor and parts != ['all']:
        print(f'{current} -> {new} is a new minor version: setting every part.')
    if minor or 'all' in parts:
        parts = pk + ['flows', 'dashboard']
    if 'dashboard' not in parts:   # v1.5: the upgrade popup opens for a new dashboard version, so every release has one
        print('Adding the dashboard: its version opens the upgrade popup.')
        parts = parts + ['dashboard']
    changed = []
    # packages
    for name in pk:
        if name in parts:
            p = package_path(root, name)
            s, n = package_re(name).subn(lambda m: m.group(1) + new + m.group(3), read(p))
            if n != 1:
                sys.exit(f'{p}: no (or more than one) sensor hbc_version_{name}')
            write(p, s)
            changed.append(f'packages/hbc_plus/{name}.yaml')
    # the package list in sensor.hbc_package_version follows packages/hbc_plus/ on every run
    p = package_path(root, 'hbc_control')
    s0 = read(p)
    s1 = PKG_LIST_RE.sub(lambda m: m.group(1) + json.dumps(pk) + m.group(3), s0)
    if s1 != s0:
        write(p, s1)
        changed.append('packages/hbc_plus/hbc_control.yaml (package list)')
    # flows (one part)
    if 'flows' in parts:
        old_mm = mm([x for k, x in cur['flows'].items() if 'VERSION' in k][0])
        # Tab names of ALL flow files: a node can refer to a tab that lives in another file, and every file
        # must get the same renames as hbc-plus-all-flows.json (tools/check-versions.py compares them).
        all_labels = sorted({lab for f in flow_files(root) for lab in tab_labels(load_flows(f)[0])})
        for p in flow_files(root):
            data, exact = load_flows(p)
            if not exact:
                sys.exit(f'{p}: writing it back would reformat the file; export it from Node-RED again first')
            subs = [(CONST_RE, lambda m: m.group(1) + new + m.group(3)),
                    (EXPECTED_RE, lambda m: m.group(1) + json.dumps(pk) + m.group(3))]
            pairs = []   # (regex, replacement): tab names carry the full flows version (vX.Y.Z), on every flows bump
            for lab in all_labels:
                base = TAB_VER_RE.sub('', lab)
                pairs.append((re.compile(re.escape(base) + r' v\d+\.\d+(?:\.\d+)?(?![\d.]*\d)'), f'{base} v{new}'))
            pairs += [(re.compile(r'Part of \*\*HBC\+ v\d+\.\d+(?:\.\d+)?\*\*'), f'Part of **HBC+ v{new}**'),
                      (re.compile(r'HBC\+ v\d+\.\d+(?:\.\d+)? \(open the'), f'HBC+ v{new} (open the')]
            for n in data:
                for k in strings(n):
                    v = n[k]
                    for rx, fn in subs:
                        v = rx.sub(fn, v)
                    for rx, b in pairs:
                        v = rx.sub(lambda m, b=b: b, v)
                    n[k] = v
            write(p, dump_flows(data))
        write(os.path.join(root, FLOWS_COPY), read(os.path.join(root, 'node-red', 'hbc-plus-all-flows.json')))
        changed.append('node-red/*.json, ' + FLOWS_COPY)
        # tab names quoted in the packages and the current docs follow the flows
        tab_pairs = pairs[:len(all_labels)]
        for f in TAB_REF_FILES + [os.path.relpath(package_path(root, x), root) for x in pk]:
            p = os.path.join(root, f)
            if not os.path.exists(p):
                continue
            s0 = read(p)
            s1 = s0
            for rx, b in tab_pairs:
                s1 = rx.sub(lambda m, b=b: b, s1)
            if s1 != s0:
                write(p, s1)
                changed.append(f + ' (tab names)')
    # dashboard
    if 'dashboard' in parts:
        for d in DASHBOARDS:
            p = os.path.join(root, 'dashboards', d)
            if not os.path.exists(p):
                continue
            s = read(p)
            s = DASH_RE.sub(lambda m: m.group(1) + new + m.group(3), s)
            s = CARD_NUM_RE.sub(lambda m: m.group(1) + str(num(new)), s)
            s = CARD_RANGE_RE.sub(lambda m: m.group(1) + str(num(new) - 1) + m.group(3) + str(num(new) + 1), s)
            s = DASH_NUM_RE.sub(lambda m: m.group(1) + str(full_num(new)), s)
            s = HEADING_RE.sub(lambda m: m.group(1) + new + m.group(3), s)
            s = CHANGELOG_RE.sub(lambda m: m.group(1) + new + m.group(3), s)
            s = NOTES_RE.sub(lambda m: m.group(1) + mm(new) + m.group(3), s)
            s = NOTES_URL_RE.sub(lambda m: m.group(1) + mm(new) + m.group(3), s)
            for rx in UPGRADE_RES:
                s = rx.sub(lambda m: m.group(1) + new + m.group(3), s)
            write(p, s)
            changed.append('dashboards/' + d)
    # the upgrade popup knows the version of every part of this release
    need = json.dumps(upgrade_parts(root))
    for d in DASHBOARDS:
        p = os.path.join(root, 'dashboards', d)
        if os.path.exists(p):
            s0 = read(p)
            s1 = UPGRADE_PARTS_RE.sub(lambda m: m.group(1) + need + m.group(3), s0)
            if s1 != s0:
                write(p, s1)
    write(os.path.join(root, 'versions.json'), manifest_text(root))
    changed.append('versions.json')
    print(f'Set {new} in:\n  ' + '\n  '.join(changed))
    print('Next: tools/check-versions.py, then CHANGELOG.md, both user guides and the "upgrade-extra" text of the upgrade popup (by hand).')


if __name__ == '__main__':
    main()
