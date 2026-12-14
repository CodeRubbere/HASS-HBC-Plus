#!/usr/bin/env python3
"""Copy HomePower's battery drivers into custom_components/hbc_plus_drivers/homepower/ (HBC+ v2.0).

  python3 tools/sync-homepower.py /path/to/HomePower [--check]

HomePower (github.com/raymondjstone/HomePower, MIT licence, (c) Raymond Stone) talks to some 30 kinds of home
battery itself. HBC+ uses its drivers unchanged: this script copies the battery drivers, the adapters and the
part of HomePower's pure-Python core they import, and nothing else (no planner, tariffs, meters UI or panel).
The files are copied byte for byte, so an update is: pull HomePower, run this script, run the tests, commit.
It writes custom_components/hbc_plus_drivers/homepower/VENDORED.md with the upstream commit and the file list,
and LICENSE.HomePower next to it, and writes packages/hbc_plus/drivers/hbc_driver_homepower.yaml again and the chosen-type lists in
packages/hbc_plus/hbc_battery.yaml (the battery type list on the Batteries view ends with HomePower's battery
catalogue). --check only reports whether the copy and the brand
list match the upstream checkout.
Only the Python standard library is used.
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, 'custom_components', 'hbc_plus_drivers', 'homepower')

# Battery drivers HBC+ offers (HomePower's drivers/ also holds smart-meter, tariff and solar-inverter clients,
# which HBC+ does not use). Helper modules they import are added by the import walk below.
DRIVERS = ['alphaess', 'anker', 'apsystems', 'ecoflow', 'ecoflow_modbus', 'foxess', 'homewizard_battery',
           'hoymiles', 'huawei', 'indevolt', 'marstek', 'modbus_generic', 'powerwall', 'sessy', 'sigenergy',
           'solaredge', 'solax', 'solis', 'sungrow', 'sunsynk', 'victron', 'zendure', 'zendure_ha']
ADAPTERS = ['base', 'direct', 'ha_entities']
ALWAYS_CORE = ['models', 'profiles', 'serde', 'strategies', 'modbus_map']   # used by HBC+'s own glue code

IMPORT = re.compile(r'^\s*from (\.+)([\w.]*) import ([^\n(]+|\([^)]*\))', re.M)


def closure(src):
    """Every module under src (HomePower's custom_components/homepower) that the chosen files import, lazily
    imported ones included (an import inside a function is still an import)."""
    todo = [f'drivers/{d}.py' for d in DRIVERS] + [f'adapters/{a}.py' for a in ADAPTERS] + \
           [f'core/{c}.py' for c in ALWAYS_CORE]
    seen = set()
    while todo:
        rel = todo.pop()
        if rel in seen:
            continue
        path = os.path.join(src, rel)
        if not os.path.exists(path):
            sys.exit(f'{rel} is not in {src}: is this a HomePower checkout?')
        seen.add(rel)
        here = os.path.dirname(rel)
        for dots, mod, names in IMPORT.findall(open(path, encoding='utf-8').read()):
            base = here
            for _ in range(len(dots) - 1):
                base = os.path.dirname(base)
            target = os.path.join(base, *mod.split('.')) if mod else base
            if os.path.isdir(os.path.join(src, target)):
                for n in re.findall(r'\w+', names):
                    if os.path.exists(os.path.join(src, target, n + '.py')):
                        todo.append(os.path.join(target, n + '.py'))
            elif target and not target.startswith('..'):
                todo.append(target + '.py')
    for pkg in {os.path.dirname(r) for r in seen}:
        if os.path.exists(os.path.join(src, pkg, '__init__.py')):
            seen.add(os.path.join(pkg, '__init__.py'))
    return sorted(seen)


PACKAGE = os.path.join(ROOT, 'packages', 'hbc_plus', 'drivers', 'hbc_driver_homepower.yaml')
BRAND_FROM_YAML = '(hbc_config.yaml)'     # custom_components/hbc_plus_drivers/const.py, BRAND_FROM_YAML


def labels(src):
    """The battery names of HomePower's catalogue (core/profiles.py), alphabetical."""
    import importlib.util
    core = os.path.join(src, 'core')
    spec = importlib.util.spec_from_file_location('hp_core', os.path.join(core, '__init__.py'),
                                                  submodule_search_locations=[core])
    pkg = importlib.util.module_from_spec(spec)
    sys.modules['hp_core'] = pkg
    spec.loader.exec_module(pkg)
    mod = importlib.import_module('hp_core.profiles')
    return sorted((str(p['label']) for p in mod.PROFILES), key=str.casefold)   # A-Z in the battery type list


def package_text(names, version):
    q = lambda v: '"' + v.replace('\\', '\\\\').replace('"', '\\"') + '"'
    options = '\n'.join(f'      - {q(x)}' for x in [BRAND_FROM_YAML] + names)
    out = [f"""# yaml-language-server: $schema=http://schemas.home-assistant.io/configuration
###########################################################################################################
# HBC+ v2.0 - HomePower driver: the battery type HomePower, chosen on the Batteries view
#
# Written by tools/sync-homepower.py: do not edit by hand (the brand list is HomePower's battery catalogue).
# The HBC+ battery drivers integration (custom_components/hbc_plus_drivers) reads these helpers per slot BN:
#   input_select.hbc_bN_homepower_brand     the brand; {BRAND_FROM_YAML} = none here (from hbc_config.yaml, option E).
#                                           Set by script.hbc_battery_type_apply: the battery type list on the
#                                           Batteries view (input_select.hbc_bN_type_pending) ends with these
#                                           batteries, and choosing one there means type HomePower with that brand
#   input_text.hbc_bN_homepower_host        its IP address (the battery's, its dongle's or its gateway's)
#   input_boolean.hbc_bN_homepower_control  off = monitor only: nothing is written to the battery
# A slot runs when its type is HomePower and a brand is chosen, or when hbc_config.yaml has it under
# hbc_plus_drivers. The brand, the address and the switch here win; hbc_config.yaml adds what this view cannot
# hold (passwords, API keys, ports, the Marstek model, limits the battery does not report).
# Also sensor.hbc_bN_battery_name: what the battery is (the brand for HomePower, the type otherwise), for the
# dashboard headings.
###########################################################################################################

input_select:"""]
    for n in range(1, 7):
        out.append(f"""  hbc_b{n}_homepower_brand:
    name: B{n} HomePower brand
    icon: mdi:battery-sync
    options:
{options}""")
    out.append('\ninput_text:')
    for n in range(1, 7):
        out.append(f"""  hbc_b{n}_homepower_host:
    name: B{n} HomePower IP address
    icon: mdi:ip-network
    max: 64""")
    out.append('\ninput_boolean:')
    for n in range(1, 7):
        out.append(f"""  hbc_b{n}_homepower_control:
    name: B{n} HBC+ may control (HomePower)
    icon: mdi:remote""")
    out.append(f"""
template:
  # Every package file has a version (HBC+ health compares it with the flows; tools/set-version.py sets it).
  - sensor:
      - name: "HBC version hbc_driver_homepower"
        unique_id: hbc_version_hbc_driver_homepower
        icon: mdi:tag-outline
        state: "{version}"

  # What each battery is: the brand of a HomePower slot (from this view, else what the integration runs), the
  # battery type of any other slot. For the headings above the battery cards.
  - sensor:""")
    for n in range(1, 7):
        out.append(f"""      - name: "HBC B{n} battery name"
        unique_id: hbc_b{n}_battery_name
        icon: mdi:battery
        state: >-
          {{%- set t = states('input_select.hbc_b{n}_type') -%}}
          {{%- set b = states('input_select.hbc_b{n}_homepower_brand') -%}}
          {{%- if t == 'HomePower' -%}}
            {{{{ b if b not in ['{BRAND_FROM_YAML}', 'unknown', 'unavailable', ''] else (state_attr('sensor.hbc_b{n}_src_power', 'battery') or 'HomePower') }}}}
          {{%- elif t in ['unknown', 'unavailable', ''] -%}}
            Not used
          {{%- else -%}}
            {{{{ t }}}}
          {{%- endif -%}}""")
    return '\n'.join(out) + '\n'


def write_package(src, check=False):
    old = open(PACKAGE, encoding='utf-8').read() if os.path.exists(PACKAGE) else ''
    m = re.search(r'unique_id: hbc_version_hbc_driver_homepower\n\s+icon: [^\n]*\n\s+state: "([^"]+)"', old)
    names = labels(src)
    text = package_text(names, m.group(1) if m else '2.0.0')
    bold, bnew = battery_text(names)
    if check:
        return text == old and bnew == bold
    os.makedirs(os.path.dirname(PACKAGE), exist_ok=True)
    with open(PACKAGE, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    if bnew != bold:
        with open(BATTERY_PKG, 'w', encoding='utf-8', newline='') as fh:
            fh.write(bnew)
    return True


BATTERY_PKG = os.path.join(ROOT, 'packages', 'hbc_plus', 'hbc_battery.yaml')
PENDING_RE = re.compile(r'^(  hbc_b(\d)_type_pending:\n(?:    [^\n]*\n)*?    options: )(\[[^\n]*\])$', re.M)


def battery_text(names):
    """hbc_battery.yaml with HomePower's batteries in every slot's chosen-type list (input_select.hbc_bN_type_pending),
    by name, after HBC+'s own Marstek types."""
    import json
    old = open(BATTERY_PKG, encoding='utf-8').read()

    def sub(m):
        # no plain 'HomePower': every HomePower battery is chosen by name (the slot's type becomes HomePower on Apply)
        own = [o for o in json.loads(m.group(3)) if o not in names and o != 'HomePower']
        # HBC+'s own drivers first (Not used, where a slot starts with it, and the Marstek types), then HomePower's
        # batteries A-Z, then the rest: the bridge packages, HomePower (named in hbc_config.yaml), Generic, ...
        cut = 0
        while cut < len(own) and (own[cut] == 'Not used' or own[cut].startswith('Marstek ')):
            cut += 1
        return m.group(1) + json.dumps(own[:cut] + list(names) + own[cut:], ensure_ascii=False)
    new, n = PENDING_RE.subn(sub, old)
    if n != 6:
        sys.exit(f'{BATTERY_PKG}: expected 6 hbc_bN_type_pending option lists, found {n}')
    return old, new


def sha(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()[:12]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('homepower', help='a checkout of github.com/raymondjstone/HomePower')
    ap.add_argument('--check', action='store_true', help='only compare, change nothing')
    a = ap.parse_args()
    src = os.path.join(a.homepower, 'custom_components', 'homepower')
    files = closure(src)
    if a.check:
        bad = [f for f in files if not os.path.exists(os.path.join(DEST, f)) or sha(os.path.join(src, f)) != sha(os.path.join(DEST, f))]
        if not write_package(src, check=True):
            bad.append(os.path.relpath(PACKAGE, ROOT) + ' (brand list)')
        print('\n'.join(f'differs: {f}' for f in bad) or 'The vendored HomePower drivers and the brand list match the checkout.')
        sys.exit(1 if bad else 0)
    if os.path.isdir(DEST):
        shutil.rmtree(DEST)
    for f in files:
        os.makedirs(os.path.dirname(os.path.join(DEST, f)), exist_ok=True)
        shutil.copyfile(os.path.join(src, f), os.path.join(DEST, f))
    with open(os.path.join(DEST, '__init__.py'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('"""HomePower\'s battery drivers, copied unchanged by tools/sync-homepower.py (see VENDORED.md)."""\n')
    shutil.copyfile(os.path.join(a.homepower, 'LICENSE'), os.path.join(DEST, 'LICENSE.HomePower'))
    try:
        commit = subprocess.run(['git', '-C', a.homepower, 'rev-parse', 'HEAD'], capture_output=True, text=True,
                                check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = 'unknown (not a git checkout)'
    try:
        manifest = open(os.path.join(src, 'manifest.json'), encoding='utf-8').read()
        version = re.search(r'"version":\s*"([^"]+)"', manifest).group(1)
    except (OSError, AttributeError):
        version = 'unknown'
    lines = ['# Vendored: HomePower battery drivers', '',
             'These files are copied unchanged from [HomePower](https://github.com/raymondjstone/HomePower) by '
             'Raymond Stone, MIT licence (see `LICENSE.HomePower`). Do not edit them here: change HomePower, or the '
             'HBC+ glue code one folder up, and run `python3 tools/sync-homepower.py <HomePower checkout>` again.', '',
             f'- HomePower version: {version}', f'- Upstream commit: `{commit}`', f'- Files: {len(files)}', '',
             '| File | SHA-256 (first 12) |', '|---|---|']
    lines += [f'| `{f}` | `{sha(os.path.join(DEST, f))}` |' for f in files]
    with open(os.path.join(DEST, 'VENDORED.md'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')
    write_package(src)
    print(f'Copied {len(files)} files from HomePower {version} ({commit[:12]}) to {os.path.relpath(DEST, ROOT)}, '
          f'and wrote {os.path.relpath(PACKAGE, ROOT)}.')


if __name__ == '__main__':
    main()
