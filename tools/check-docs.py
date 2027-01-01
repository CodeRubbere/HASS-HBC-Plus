#!/usr/bin/env python3
"""Check that the English and the Dutch docs are in step, and that the CHANGELOG has the release
(HBC+ v1.3). Pairs: the user guides, the CHANGELOG entry of the release, the release notes of the release,
the READMEs, the 'for beginners' guides and the installation guides.

  python3 tools/check-docs.py [repo folder]

It cannot judge a translation; it catches a change made in one guide only:
  - the same headings, level by level, in the same order
  - the same number of bullets and numbered steps under each heading
  - the same tables, with the same number of rows
  - a CHANGELOG entry '## [X.Y.Z]' for the version in versions.json, in English and in Dutch
  - in that entry, and in the other pairs: the same sections with the same number of bullets
  - the title and the introduction of both guides name the version of the release (v1.3.2)
Exit code 0 = in step, 1 = not (every difference is listed, with the line in each guide).
"""
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hbc_versions import manifest, read  # noqa: E402

GUIDES = ('docs/user-guide.en.md', 'docs/gebruikershandleiding.nl.md')
PAIRS = [('README.md', 'README.nl.md'),
         ('docs/hbc-plus-for-beginners.en.md', 'docs/hbc-plus-voor-beginners.nl.md'),
         ('docs/installation.en.md', 'docs/installatie.nl.md')]   # + release notes, see check()


def outline(path, text=None, first_line=1):
    """[(heading level, heading text, line, bullets, steps, [table rows])] per section."""
    out, cur, fence = [], None, False
    table = None
    for no, line in enumerate((read(path) if text is None else text).split('\n'), first_line):
        if line.startswith('```'):
            fence = not fence
            continue
        if fence:
            continue
        m = re.match(r'^(#{1,6}) (.*)', line)
        if m:
            cur = {'level': len(m.group(1)), 'title': m.group(2).strip(), 'line': no,
                   'bullets': 0, 'steps': 0, 'tables': []}
            out.append(cur)
            table = None
            continue
        if cur is None:
            continue
        if line.startswith('|'):
            if table is None:
                table = 0
                cur['tables'].append(0)
            if not re.match(r'^\|[\s:|-]+\|?\s*$', line):
                cur['tables'][-1] += 1
            continue
        table = None
        if re.match(r'^\s*[-*] ', line):
            cur['bullets'] += 1
        elif re.match(r'^\s*\d+\. ', line):
            cur['steps'] += 1
    return out


def compare(en, nl, names):
    """Differences between two outlines; names = (EN file, NL file) for the messages."""
    errors = []
    pre = f'{names[0]} / {names[1]}: '
    if [s['level'] for s in en] != [s['level'] for s in nl]:
        # find the first heading where they part
        for i, (a, b) in enumerate(zip(en, nl)):
            if a['level'] != b['level']:
                errors.append(pre + f'headings part at EN line {a["line"]} "{a["title"]}" (h{a["level"]}) and '
                              f'NL line {b["line"]} "{b["title"]}" (h{b["level"]})')
                break
        else:
            errors.append(pre + f'EN has {len(en)} headings, NL {len(nl)}')
    for a, b in zip(en, nl):
        if a['level'] != b['level']:
            break
        for what in ('bullets', 'steps', 'tables'):
            if a[what] != b[what]:
                errors.append(pre + f'{what} differ under EN line {a["line"]} "{a["title"]}" ({a[what]}) and '
                              f'NL line {b["line"]} "{b["title"]}" ({b[what]})')
    return errors


def release_entry(path, rel):
    """(text, first line) of the '## [rel]' entry of a CHANGELOG, or (None, 0)."""
    lines = read(path).split('\n')
    start = next((i for i, x in enumerate(lines) if re.match(r'^## \[' + re.escape(rel) + r'\]', x)), None)
    if start is None:
        return None, 0
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith('## [')), len(lines))
    return '\n'.join(lines[start:end]), start + 1


def guide_version(root, mmv):
    """The title ('# HBC+ vX.Y') and the introduction ('HBC+ (Home Battery Control Plus) vX.Y') of both guides."""
    errors = []
    for g in GUIDES:
        text = read(os.path.join(root, g))
        for what, pat in (('title', r'^# HBC\+ v(\d+\.\d+)'), ('introduction', r'^HBC\+ \(Home Battery Control Plus\) v(\d+\.\d+)')):
            m = re.search(pat, text, re.M)
            if not m:
                errors.append(f'{g}: no version in the {what}')
            elif m.group(1) != mmv:
                errors.append(f'{g}: the {what} says v{m.group(1)}, the release is v{mmv}')
    return errors


def check(root):
    errors = compare(*(outline(os.path.join(root, g)) for g in GUIDES), GUIDES)
    rel = manifest(root)['release']
    pairs = list(PAIRS)
    if rel:
        mmv = '.'.join(rel.split('.')[:2])
        errors += guide_version(root, mmv)
        pairs.append((f'docs/release-notes/v{mmv}.md', f'docs/release-notes/v{mmv}.nl.md'))
    for a, b in pairs:
        pa, pb = os.path.join(root, a), os.path.join(root, b)
        if os.path.exists(pa) and os.path.exists(pb):
            errors += compare(outline(pa), outline(pb), (a, b))
        elif os.path.exists(pa) != os.path.exists(pb):
            errors.append(f'{a if os.path.exists(pa) else b} has no counterpart {b if os.path.exists(pa) else a}')
    if rel:
        ea, la = release_entry(os.path.join(root, 'CHANGELOG.md'), rel)
        nl_log = os.path.join(root, 'CHANGELOG.nl.md')
        eb, lb = release_entry(nl_log, rel) if os.path.exists(nl_log) else (None, 0)
        if ea and eb:
            errors += compare(outline(None, ea, la), outline(None, eb, lb), ('CHANGELOG.md', 'CHANGELOG.nl.md'))
    if rel and not re.search(r'^## \[' + re.escape(rel) + r'\]', read(os.path.join(root, 'CHANGELOG.md')), re.M):
        errors.append(f'CHANGELOG.md has no entry "## [{rel}]"')
    nl_log = os.path.join(root, 'CHANGELOG.nl.md')
    if rel and os.path.exists(nl_log) and not re.search(r'^## \[' + re.escape(rel) + r'\]', read(nl_log), re.M):
        errors.append(f'CHANGELOG.nl.md has no entry "## [{rel}]"')
    return errors


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    errors = check(root)
    if errors:
        print('Docs not in step:')
        for e in errors:
            print('  - ' + e)
        sys.exit(1)
    print('Docs in step (EN/NL: guides, CHANGELOG entry, release notes, READMEs, beginners, installation), CHANGELOG has the release.')


if __name__ == '__main__':
    main()
