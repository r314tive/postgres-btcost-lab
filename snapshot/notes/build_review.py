"""Read-only build audit. Python 3.9+. Pass the unpacked root or btcost-research.zip."""
from collections import Counter
import ast
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

BASE = '9a96fa1fb5bb'
NAMES = ('base', 'project', 'btmiss')
FREEZE = 'd408160c7a5fca05acfe3933aa3d10507a83d3af7e41704cc44b600d5252d028'
DIFF32 = '7aa87eb0472d51b3ec9b33370dbb2079ea04d6e1931a872d9c22275345ba493a'


def require(ok, context):
    if not ok:
        raise ValueError(context)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def regression(read, patches):
    binaries, pids, schedule, failed, baseline = {}, set(), None, None, None
    for b, names in [(8, NAMES[1:]), (32, ('base', 'repeat-base', 'project', 'btmiss'))]:
        for label in names:
            v = label.removeprefix('repeat-')
            flag = 'PASS' if b == 8 else 'FAIL'
            key = f'checks/{label}-{b}'
            raw = read(f'{key}-{flag}.txt')
            text = raw.decode()
            lines = text.splitlines()
            require(lines[0] == f'PostgreSQL {BASE}, {b} KiB, {v} {patches[v]} make check {flag}', key)
            h = lines[1].split()[0]
            paths = [f'verify-{b}/src/src/backend/postgres',
                     f'b{b}/src/tmp_install/home/lab/b{b}/inst/bin/postgres', f'b{b}/bins/{v}']
            require(re.fullmatch('[a-f0-9]{64}', h) and lines[1:4] == [h+'  '+p for p in paths], key)
            require(binaries.setdefault((b, v), h) == h, key)
            if v != 'base':
                require('patching file src/backend/utils/adt/selfuncs.c' in lines and
                        any(s.endswith(v+'.patch: OK') for s in lines[4:10]), key)
            require('# +++ regress check in src/test/regress +++' in lines, key)
            pid, = re.findall(r'using temp instance on port \d+ with PID (\d+)', text)
            require(pid not in pids, key)
            pids.add(pid)
            body, result = text.split('\n1..243\n')
            # In the two base logs, one "not ok" follows a diagnostic on the same line.
            tests = re.findall(r'(not )?ok (\d+)[ \t]+[+-][ \t]+(\S+)[ \t]+\d+ ms$', body, re.M)
            require([int(i) for _, i, _ in tests] == list(range(1, 244)), key)
            names_here = [name for _, _, name in tests]
            schedule = schedule or names_here
            require(names_here == schedule and len(set(schedule)) == 243, key)
            bad = [name for no, _, name in tests if no]
            if b == 8:
                require(not bad and result.strip() == '# All 243 tests passed.', key)
            else:
                require(len(bad) == 30 and result.startswith('# 30 of 243 tests failed.\n'), key)
                diff = read(key+'-diff.txt')
                failed, baseline = failed or bad, baseline or diff
                require(bad == failed and baseline == diff and sha(diff) == DIFF32, key)
                require(raw.endswith(b''.join(diff.splitlines(keepends=True)[:350])), key)
                require(re.findall(r'^diff -U3 .*/results/(\S+)\.out$', diff.decode(), re.M) == bad, key)
            print(f'{label:11} {b:2} KiB  {flag}  {len(bad):2}/243 failed  {h}')
    require(len(set(binaries.values())) == 5, 'non-distinct builds')
    print(f'32 KiB: four equal diffs ({len(baseline)} bytes), failures:', ', '.join(failed))
    return binaries


def tags():
    confirm = ['t001744', 't002439', 'prefix-refresh-0']
    confirm += [f'confirm-b{b}-set{i}-x{j}' for i, b in enumerate([8]*3+[32]*3) for j in (0, 1)]
    alias = [f'alias-b{b}-k{k}-g{g}' for b, ks in [(8, (1, 47, 78, 111)), (32, (1, 17, 32, 47))]
             for k in ks for g in (0, 1)]
    yield 'prefix_confirm', confirm
    yield 'prefix_wire', confirm + alias
    yield 'cold_repeat', [f't{i:06}-{j}-{k}' for i in (2643, 2654) for j in range(2) for k in range(3)]
    yield 'cold_wide', [f't{i:06}' for i in (2632, 2658, 2639, 2655, 2650)]


def wire(x, docs, counts):
    q = x['params']
    mode = q['p']['mode']
    cmds = x['probe'].splitlines()
    require((q['warm'], q['runs']) == (5, 35) and mode in ('custom', 'generic') and
            cmds[1:3] == [f'SET plan_cache_mode=force_{mode}_plan;',
                          '!SELECT id FROM t WHERE a=$1 AND id=$2'] and cmds[-1] == '#', q['tag'])
    args = [('probe', 1)] + ([('absent', 0)] if q['tag'].startswith('alias-') else [])
    expected = [[i, name, n] for i in range(-5, 35)
                for name, n in (args[::-1] if i % 2 else args)]
    total = len(expected)
    require(x['labels'] == expected + [[0, 'check', total]] and len(cmds) == total+4, q['tag'])
    for (i, _, n), doc, cmd in zip(expected, docs, cmds[3:-1]):
        a, ident, rows = cmd.split('|')
        require(a.startswith('?') and len(a) == q['p']['width']+1 and
                int(ident) == min(q['p']['n'], 12345) and int(rows) == doc['n'] == n
                and doc['ns'] > 0, q['tag'])
        counts['calls'] += 1
        counts[mode] += 1
        counts['warm'] += (i < 0)
        counts['empty'] += (n == 0)
    require(docs[-1] == {'C': total if mode == 'custom' else 0,
                         'G': total if mode == 'generic' else 0}, q['tag'])


def shape(node):
    return node['Node Type'], node.get('Index Name'), tuple(map(shape, node.get('Plans', [])))


def trials(read, patches, bins):
    # Read constants from the archived client driver without running it.
    module = ast.parse(read('notes/prefix_wire.py'))
    clients, = [ast.literal_eval(node.value) for node in module.body if isinstance(node, ast.Assign)
                and getattr(node.targets[0], 'id', '') == 'CLIENT']

    def record(path):
        return json.loads(gzip.decompress(read(path+'.json.gz')))

    changes, linked = Counter(), set()
    for series, batch in tags():
        counts = {v: Counter() for v in NAMES}
        for tag in batch:
            x = record(f'evidence/{series}-{tag}')
            q = x['params']
            b, order = q['block'], q['order']
            require(tag == q['tag'] and b in (8, 32) and [r['v'] for r in x['parts']] == order, tag)
            repeat = 1 if series == 'prefix_confirm' else 2
            require(repeat == 1 or order == order[::-1], tag)
            if series == 'prefix_wire':
                require(q['client'] == clients[b] and len(set(order[:4])) == 4 and len(order) == 8, tag)
            if series.startswith('cold_'):
                src = tag.split('-')[0]
                z = record('records/'+src)
                require(z['params'] == q['p'] and z['block'] == b and z['setup'] == x['setup']
                        and 'bins' not in z, src)
                require(all(z['patches'][v] == patches[v] and z['plans'][v] for v in NAMES), src)
                linked.add(src)
            indexed = {}
            for v in NAMES:
                require(order.count(v) == repeat and x['patches'][v] == patches[v], (v, tag))
                h = x['bins'][v]
                # No base-8 regression log. Check cross-run consistency only in that cell.
                require(re.fullmatch('[a-f0-9]{64}', h) and bins.setdefault((b, v), h) == h, (v, tag))
                for part in x['parts']:
                    if part['v'] != v:
                        continue
                    docs = [doc['Plan'] for doc in part['plans']]
                    require(len(docs) == len(x['labels']), (v, tag))
                    counts[v][b] += 1
                    if series == 'prefix_wire':
                        wire(x, docs, counts[v])
                        continue
                    plans = [d for d in docs if 'Node Type' in d]
                    require(len(plans) == x['probe'].lower().count('explain (analyze') > 0 and
                            all(d['Actual Rows'] == d['Actual Loops'] == 1 for d in plans), (v, tag))
                    counts[v]['plans'] += len(plans)
                    if series == 'prefix_confirm':
                        for key in ('full', 'any1', 'prefix'):
                            rows = [shape(d) for (k, i), d in zip(x['labels'], docs) if k == key]
                            require(len(rows) == 5 and len(set(rows)) == 1, (v, tag, key))
                            indexed[v, key] = rows[0]
            if indexed:
                for v, w in zip(NAMES, NAMES[1:]):
                    changes[b, v, w] += sum(indexed[v, k] != indexed[w, k] for k in ('full', 'any1', 'prefix'))
        require(counts['base'] == counts['project'] == counts['btmiss'], series)
        print(series, 'files', len(batch), 'per version (8/32 = parts)', dict(counts['project']))
    require(len(set(bins.values())) == 6 and len(linked) == 7, 'cohort links')
    require(changes == {(8, 'base', 'project'): 3, (32, 'base', 'project'): 3,
                        (8, 'project', 'btmiss'): 11, (32, 'project', 'btmiss'): 3}, 'plan shapes')
    print('prefix_confirm: different unforced plan shapes by block size', dict(changes))
    print('cold replays with matching setup SQL and patch IDs, no original bin hashes:', sorted(linked))


def audit(fetch):
    try:
        table = fetch('SHA256SUMS').decode().splitlines()
    except (FileNotFoundError, KeyError):
        manifest = None
    else:
        manifest = {k: h for h, k in (ln.split('  ', 1) for ln in table)}

    def read(name):
        data = fetch(name)
        if manifest is not None:
            require(sha(data) == manifest[name], 'SHA256SUMS: '+name)
        return data

    raw = read('frozen.json')
    require(sha(raw) == FREEZE, 'frozen.json')
    frozen = json.loads(raw)
    for name, h in frozen['protocol'].items():
        require(sha(read(name)) == h, name)
    patches = {'base': BASE}
    for v in NAMES[1:]:
        data = read(v+'.patch')
        patches[v] = sha(data)
        require(patches[v] == frozen['hashes'][v] and
                re.findall(rb'^\+\+\+ b/(.+)$', data, re.M) == [b'src/backend/utils/adt/selfuncs.c'], v)
    trials(read, patches, regression(read, patches))
    print('Archive cross-check OK. The 32 KiB runs remain FAIL.')


if __name__ == '__main__':
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    if root.is_dir():
        audit(lambda name: (root / name).read_bytes())
    else:
        with zipfile.ZipFile(root) as z:
            audit(z.read)
