#!/usr/bin/env python3
"""Build, then run the tests a change can affect, in parallel.

  python3 tests/run.py              the tests that touch what changed since origin/main (committed or not), plus the fast Node tests
  python3 tests/run.py --list       only say which tests that is, and why
  python3 tests/run.py --all        every test (what a release or a change to the test setup needs)
  python3 tests/run.py --map        run every test with code coverage and rebuild tests/affected-map.json from scratch
  --quick [SECONDS]  only as many of the selected tests as fit in about that time (default 120), the ones the change belongs to most first
  Only the files in SPLIT_OK are split over workers; --map runs every file whole. A file that fails among others is rerun whole and alone
  (a few at a time), and the run ends by naming what passed only on retry; --strict makes that a failure. Unit tests: tests/test_run.py.
  options: --base REF (default origin/main; it must exist), -j N (parallel browsers, default 6), --no-update (leave the map alone),
  --strict (exit 1 when any file passed only on retry)

How a change picks its tests: while a browser test runs, tests/e2e/cover.py records which lines of the app it ran (JavaScript and CSS, as
hashes of the line text, so moved lines still match). tests/affected-map.json keeps, per line, the tests that ran it. A changed line selects
the tests that ran it (the old text of a removed or changed line, the new text of an added one); new code no test has run yet is judged by
the lines around it; code almost every test runs (start-up, data tables) runs a small broad set; a change to the page's markup, the test
setup or a file the map knows nothing about runs everything. After a green run the map is refreshed for the tests that ran.
"""
import argparse, concurrent.futures, hashlib, json, os, pathlib, re, shutil, socket, subprocess, sys, tempfile, time
try: import resource   # not on Windows: the CPU line is then left out
except ImportError: resource = None

ROOT = pathlib.Path(__file__).resolve().parents[1]
E2E = ROOT / 'tests' / 'e2e'
MAP = ROOT / 'tests' / 'affected-map.json'
MIN_LEN = 12
CORE = 0.7      # a line that this share of the tests ran is start-up or data: a change there runs the smoke set
SMOKE_N = 8
SHARD_SECONDS = 20   # a long file is split over workers so that each part takes about this long; a file under twice this runs whole
MAX_SHARDS = 3
START_SECONDS = 3    # what each extra process costs before its first check: taken off when the parts' times are added into one duration
DEFAULT_DUR = 30     # seconds assumed for a test the map has no time for
E2E_TIMEOUT = 900    # one test process that runs longer than this is a failure (a hang), not a wait
NODE_TIMEOUT = 300
MAX_RETRY_WORKERS = 3   # failed files are rerun at most this many at a time (and at most a third of -j): a retry is a quiet run, not another crowd

# Files that are split over workers: only these, because only these have been seen passing in every part of a full (--all) run. A
# file whose scenarios hand state to each other, or read a result a skipped scenario would have made, crashes when split. Add a file here
# only after it has passed split on a full run, and take it out the moment it fails split.
SPLIT_OK = frozenset('e2e_' + n for n in (
    'a11yfix custom effort finish i18nfix importrecovery lbs nav notes pr restspace sections setfit tickets4 trainfix warmup').split())
# Files that must never be split. fuzz: its scenarios are time-boxed random runs, and parts would change what a seed replays. The others
# failed split and passed whole (gentle and tickets read results a skipped scenario never made); onboard fails whole too, so
# it is a defect to fix, not something to hide by choosing how it runs.
NEVER_SPLIT = frozenset('e2e_' + n for n in 'fuzz gentle onboard progression restalert strava tickets tickets2 tickets3'.split())

# Every format a suite ends with. Each yields (passed, failed) for one line; a run is a pass only if at least one of them is found.
#   passed 21 failed 0      passed 18, failed 0        (the shared harness, e2e_langonly)
#   40 captcha checks passed   645 plan check tests passed   schedhist: 136 checks passed   (also "N checks passed, M failed")
#   progression ok, 28 groups
#   ℹ pass 5 / ℹ fail 0     # pass 5 / # fail 0          (node:test)
#   Ran 12 tests in 0.3s + OK / FAILED (failures=1)      (unittest)
_PF = re.compile(r'^passed (\d+),? failed (\d+)\b', re.M)
_N_PASSED = re.compile(r'^(?:[\w.-]+: )?(\d+) [^\n]*?\bpassed\b(?:,? (\d+) failed)?', re.M)
_GROUPS = re.compile(r'^[\w.-]+ ok,? (\d+) groups\b', re.M)
_NODE_PASS = re.compile(r'^(?:ℹ|#) pass (\d+)\b', re.M)
_NODE_FAIL = re.compile(r'^(?:ℹ|#) fail (\d+)\b', re.M)
_UNITTEST_RAN = re.compile(r'^Ran (\d+) tests? in\b', re.M)
_UNITTEST_FAILED = re.compile(r'^FAILED \(', re.M)
SUMMARY_LINE = re.compile(r'^(?:passed \d|(?:[\w.-]+: )?\d+ [^\n]*?\bpassed\b|[\w.-]+ ok,? \d+ groups|(?:ℹ|#) pass \d|Ran \d+ tests? in)', re.M)

def counts(out):
    """-> (passed, failed, formats seen) summed over every summary line in the output."""
    passed = failed = seen = 0
    for p, f in _PF.findall(out): passed += int(p); failed += int(f); seen += 1
    for p, f in _N_PASSED.findall(out): passed += int(p); failed += int(f or 0); seen += 1
    for g in _GROUPS.findall(out): passed += int(g); seen += 1
    np_, nf = _NODE_PASS.findall(out), _NODE_FAIL.findall(out)
    if np_ or nf: passed += sum(map(int, np_)); failed += sum(map(int, nf)); seen += 1
    for r in _UNITTEST_RAN.findall(out): passed += int(r); seen += 1
    if _UNITTEST_FAILED.search(out): failed += 1
    return passed, failed, seen

def summary_line(out):
    ls = [l for l in out.split('\n') if SUMMARY_LINE.match(l)]
    return ls[-1] if ls else ''

def sh(*cmd, cwd=ROOT):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace')

def text_of(x):
    if x is None: return ''
    return x.decode('utf-8', 'replace') if isinstance(x, bytes) else x

def verdict(code, out, allow_empty=False):
    """-> (ok, why, checks) for one finished test process. A zero exit alone is not enough: the summary line the suite ends with (any format
    in `counts`) must be there, must not report a failure, and must report at least one passed check. A run cut off, silent, or with zero
    checks is a failure. `allow_empty`: one part of a split file may hold no scenario that checks anything; the file as a whole may not."""
    passed, failed, seen = counts(out)
    if code is None: return False, 'did not finish (timed out)', passed
    if code != 0: return False, 'exit code %s' % code, passed
    if not seen: return False, 'no summary line (the run was cut off or printed nothing)', 0
    if failed: return False, 'a check failed', passed
    if not passed and not allow_empty: return False, 'no check ran', 0
    return True, '', passed

def failure_lines(out, n=12):
    """What explains a failure: the failed checks and page errors before the crash, then the crash itself, whole; else the end of the output, so
    a failure never prints nothing. A Python traceback ends the process, so everything from its first line on is the crash: the frames, the
    exception and, for Playwright, its "Call log:" with the selector and the waits. Only when that is longer than n lines is its middle cut."""
    lines = out.split('\n')
    tb = next((i for i, l in enumerate(lines) if l.startswith('Traceback')), None)
    before = lines if tb is None else lines[:tb]
    crash = [] if tb is None else [l for l in lines[tb:] if l.strip()]
    ls = [l for l in before if l.startswith(('FAIL', 'PAGE ERRORS')) or 'Error' in l]
    if not ls and not crash: return [l for l in lines if l.strip()][-8:][:n]
    if not crash: return ls[:n]
    ls = ls[:max(3, n - len(crash))] if len(crash) < n else ls[:3]
    room = max(n - len(ls), 2)
    return ls + (crash if len(crash) <= room else crash[:1] + ['...'] + crash[len(crash) - (room - 2):])

def first_attempt_report(shard, why, ls):
    """The lines that say how a file's first attempt failed: the verdict, then everything failure_lines found, one per line."""
    return ['  first attempt%s: %s' % (' ' + shard if shard else '', why)] + ['    ' + l for l in ls]

def h(line): return hashlib.sha1(line.encode()).hexdigest()[:8]
def sha(path): return hashlib.sha1(pathlib.Path(path).read_bytes()).hexdigest()[:10]

# ------------------------------------------------------------------ the map
def load_map():
    try:
        m = json.loads(MAP.read_text(encoding='utf-8'))
        return m if m.get('version') == 1 else None
    except Exception:
        return None

def empty_map(old=None, names=None):
    """A map with nothing run yet. What was learned about how files can be run (not what they cover) is kept from the old map: a file that
    failed split and passed whole stays whole through --map, or the rebuild would pay for the split failure again."""
    keep = sorted(set((old or {}).get('noshard', [])) & set(names if names is not None else (old or {}).get('noshard', [])))
    return {'version': 1, 'commit': '', 'order': [], 'tests': {}, 'index': {}, 'smoke': [], 'noshard': keep}

def learn_noshard(m, name):
    if name not in m.setdefault('noshard', []): m['noshard'].append(name)
    m['noshard'].sort()

def bit(m, name):
    if name not in m['order']: m['order'].append(name)
    return 1 << m['order'].index(name)

def tests_of(m, mask): return {n for i, n in enumerate(m['order']) if mask >> i & 1}

def clear_bit(m, b):
    for f, hs in list(m['index'].items()):
        for k in list(hs):
            v = int(hs[k], 16) & ~b
            if v: hs[k] = format(v, 'x')
            else: del hs[k]
        if not hs: del m['index'][f]

def forget(m, name):
    """Drop a test that no longer exists: its entry and its bit in every line, so that the share of tests that ran a line (CORE) counts only
    live tests. Its slot in `order` stays (a zero bit), and a test added later under the same name reuses it."""
    m['tests'].pop(name, None)
    if name in m['order']: clear_bit(m, 1 << m['order'].index(name))

def absorb(m, name, cov, dur, test_sha):
    """Replace one test's entry with what it just ran."""
    b = bit(m, name)
    clear_bit(m, b)
    n = 0
    for f, hashes in cov.items():
        if f == '_fetched': continue
        d = m['index'].setdefault(f, {})
        for k in hashes:
            d[k] = format(int(d.get(k, '0'), 16) | b, 'x'); n += 1
    m['tests'][name] = {'sha': test_sha, 'dur': round(dur, 1), 'cov': True, 'lines': n, 'fetched': sorted(cov.get('_fetched', []))}

def finish_map(m):
    m['commit'] = sh('git', 'rev-parse', '--short', 'HEAD').stdout.strip()
    # the smoke set: a few cheap tests that between them run as many different lines as possible (greedy, by new lines per second), so a
    # change in start-up or data code still meets a broad sample of the app
    universe = {(f, k): int(v, 16) for f, hs in m['index'].items() for k, v in hs.items()}
    chosen, left = [], set(universe)
    for _ in range(SMOKE_N):
        best, gain = None, 0
        for n in m['order']:
            if n not in m['tests'] or n in chosen: continue
            i = m['order'].index(n)
            g = sum(1 for key in left if universe[key] >> i & 1) / max(8.0, m['tests'][n].get('dur', 30))
            if g > gain: best, gain = n, g
        if best is None: break
        i = m['order'].index(best)
        chosen.append(best); left = {key for key in left if not universe[key] >> i & 1}
    m['smoke'] = chosen
    with open(MAP, 'w', encoding='utf-8', newline='\n') as fh: fh.write(json.dumps(m, separators=(',', ':'), sort_keys=True) + '\n')

# ------------------------------------------------------------------ which tests
def changed_files(base):
    out = set(sh('git', 'diff', '--name-only', base).stdout.split())
    out |= set(sh('git', 'ls-files', '-o', '--exclude-standard').stdout.split())
    return sorted(out)

# browser tests that do not go through the shared harness, so no coverage is recorded: the files each one is about
STATIC = {'e2e_consent': [r'consent\.html$', r'config\.js$', r'vendor/'], 'e2e_captcha': [r'captcha\.js$', r'config\.js$'],
          'e2e_landing': [r'index\.html$', r'i18n'], 'e2e_langonly': [r'i18n', r'index\.html$'],
          # builds its own browser contexts and never calls session(): the two pages it opens (otherwise IGNORED) and the translation code
          'e2e_pages': [r'privacy\.html$', r'connect\.html$', r'i18n'],
          # serves the site itself and opens the email-link sign-in: the page, the sign-in code, its config and the Supabase client
          'e2e_confirmlink': [r'index\.html$', r'web\.js$', r'config\.js$', r'captcha\.js$', r'i18n', r'vendor/']}
ALL_TRIGGERS = re.compile(r'^(build\.py|tests/run\.(py|sh)|tests/e2e/(harness|cover)\.py)$')
IGNORED = re.compile(r'^(.*\.(md|sql|png|webp|woff2|txt)|\.gitignore|\.nojekyll|supabase/.*|tools/.*|fonts/.*|shots/.*|tests/affected-map\.json|src/yes-coach\.html|tests/[a-z]+\.test\.mjs|tests/test_run\.py|tests/e2e/__pycache__/.*|manifest\.webmanifest|privacy\.html|connect\.html|CONTRIBUTING.*|.*_AUDIT.*|DESIGN_.*|PLAN_MAKER.*)$')

def regions(text):
    """'m' markup, 's' script, 'c' style, for each line."""
    out, mode = [], 'm'
    for ln in text.split('\n'):
        low = ln.lower()
        if mode == 'm':
            if re.search(r'<script\b(?![^>]*\bsrc=)[^>]*>', low) and '</script>' not in low: mode = 's'
            elif re.search(r'<style\b[^>]*>', low) and '</style>' not in low: mode = 'c'
            out.append('m')
        else:
            if (mode == 's' and '</script>' in low) or (mode == 'c' and '</style>' in low): mode = 'm'; out.append('m')
            else: out.append(mode)
    return out

def hunks(base, path):
    """[(removed lines, added lines, context lines before/after, regions touched)] from git diff, with 6 lines of context."""
    if (base, path) in _HUNKS: return _HUNKS[(base, path)]   # select() asks twice about an html file; git is asked once
    new = (ROOT / path).read_text(encoding='utf-8', errors='replace') if (ROOT / path).exists() else ''
    old = sh('git', 'show', base + ':' + path).stdout
    rn, ro = regions(new), regions(old)
    diff = sh('git', 'diff', '-U6', '--no-color', base, '--', path).stdout
    res, cur = [], None
    for ln in diff.split('\n'):
        m = re.match(r'^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@', ln)
        if m:
            cur = {'rm': [], 'add': [], 'ctx': [], 'reg': set()}; res.append(cur)
            o, n = int(m.group(1)), int(m.group(2))
            continue
        if cur is None or ln.startswith('\\'): continue
        if ln.startswith('-') and not ln.startswith('---'):
            cur['rm'].append(ln[1:]); cur['reg'].add(ro[o - 1] if 0 < o <= len(ro) else 'm'); o += 1
        elif ln.startswith('+') and not ln.startswith('+++'):
            cur['add'].append(ln[1:]); cur['reg'].add(rn[n - 1] if 0 < n <= len(rn) else 'm'); n += 1
        elif ln.startswith(' '):
            cur['ctx'].append(ln[1:]); o += 1; n += 1
    _HUNKS[(base, path)] = res
    return res
_HUNKS = {}

# the two tags the build writes itself: the timestamp, and the script hash in the security header. Matched at the start of the line, so app
# code that merely mentions them is still a change.
GENERATED = re.compile(r'^(?:<!--sec-->)?<meta (?:name="yc-build"|http-equiv="Content-Security-Policy")')
def changes_of(ls):
    """Every changed line that is not blank or build output."""
    return [l.strip() for l in ls if l.strip() and not GENERATED.match(l.strip())]
def lines_of(ls):
    """The changed lines long enough for the map to know them (cover.py records no shorter line: a closing brace would match everything)."""
    return [l for l in changes_of(ls) if len(l) >= MIN_LEN]

def i18n_tests(base, f, m):
    """Tests that loaded this language file and whose own text names a changed entry: the English text, or its translation. The tests about
    languages as such (e2e_lang*) are chosen by STATIC."""
    try:
        old = json.loads(sh('git', 'show', base + ':' + f).stdout or '{}')
        new = json.loads((ROOT / f).read_text(encoding='utf-8'))
    except Exception:
        return {n for n, t in m['tests'].items() if f in t.get('fetched', [])}  # unreadable: all that loaded it
    keys = [k for k in set(old) | set(new) if old.get(k) != new.get(k) and len(k) >= 6]
    vals = [new[k] for k in keys if isinstance(new.get(k), str) and len(new[k]) >= 6]
    out = set()
    for n, t in m['tests'].items():
        if f not in t.get('fetched', []): continue
        src = (E2E / (n + '.py')).read_text(encoding='utf-8', errors='replace').lower()
        if any(k.lower() in src for k in keys) or any(v.lower() in src for v in vals): out.add(n)
    return out

def select(base, m, names):
    """-> ({test: reason}, notes, {test: how closely the change belongs to it})"""
    sel, notes = {}, []
    score = {}  # how closely a change belongs to a test: 1 / (the number of tests that ran the line), summed
    def add(ts, why, w=0.0):
        for t in ts:
            sel.setdefault(t, why)
            score[t] = score.get(t, 0.0) + w
    files = changed_files(base)
    # a rebuild alone rewrites the timestamp and the script hash in the security header: that is not a change
    files = [f for f in files if not (f in m['index'] and f.endswith('.html') and not any(changes_of(hk['rm'] + hk['add']) for hk in hunks(base, f)))]
    live = set(names)
    total = max(1, len(m['tests']))
    for n, deps in STATIC.items():  # tests the map has no coverage for follow the files they are about
        if n in live and any(re.match(d, f) for f in files for d in deps): add({n}, 'about a file that changed', 1.0)
    for f in files:
        mt = re.match(r'^tests/e2e/(e2e_\w+)\.py$', f)
        if mt:
            add({mt.group(1)} & live, 'its own file changed', 1e6); continue
        if ALL_TRIGGERS.match(f):
            return {n: 'test setup changed: ' + f for n in names}, notes, {}
        if f in m['index']:
            for hk in hunks(base, f):
                changed = changes_of(hk['rm'] + hk['add'])
                if not changed: continue
                if 'm' in hk['reg'] and f.endswith('.html'):
                    return {n: 'the markup of %s changed' % f for n in names}, notes, {}
                direct = [h(l) for l in changed if len(l) >= MIN_LEN]
                short = len(direct) < len(changed)   # a line too short for the map (`return 0;`, `i < n`) changed: only its surroundings can place it
                masks = [int(m['index'][f].get(k, '0'), 16) for k in direct]
                known = [x for x in masks if x]
                core = [x for x in known if bin(x).count('1') >= CORE * total]
                hit = set()
                for x in known:
                    if x not in core:
                        ts = tests_of(m, x); hit |= ts
                        for t in ts: score[t] = score.get(t, 0.0) + 1.0 / len(ts)
                new = [x for x in masks if not x]
                if new or core or short:
                    if core and not hit: notes.append('%s: start-up or data code changed, smoke set' % f); add(set(m['smoke']), 'start-up or data code in ' + f)
                    ctxm = [int(m['index'][f].get(h(l), '0'), 16) for l in lines_of(hk['ctx'])]
                    for x in ctxm:
                        if x and bin(x).count('1') < CORE * total: hit |= tests_of(m, x)
                    if (new or short) and not hit: notes.append('%s: new code with nothing known around it, smoke set' % f); add(set(m['smoke']), 'new code in ' + f)
                add(hit & live, 'ran lines changed in ' + f)
            continue
        if re.match(r'^i18n/\w+\.json$', f):  # a translation file: the tests that ran in that language and mention a key or text that changed
            add(i18n_tests(base, f, m) & live, 'uses a translation that changed in ' + f); continue
        fetched = {n for n, t in m['tests'].items() if f in t.get('fetched', [])}
        if fetched: add(fetched & live, 'loads ' + f); continue
        if IGNORED.match(f): continue
        return {n: 'a file the map knows nothing about changed: ' + f for n in names}, notes, {}
    return sel, notes, score

# ------------------------------------------------------------------ running
def run_node(timeout=NODE_TIMEOUT):
    """-> [(file, ok, last line, output)]. A node test that crashes, hangs or cannot start is a failure with its output, not an exception."""
    cmds = [['node', str(p)] for p in sorted((ROOT / 'tests').glob('*.test.mjs'))]
    cmds += [['node', '--experimental-strip-types', '--no-warnings', str(p)] for p in sorted((ROOT / 'supabase' / 'tests').glob('*.test.mjs'))]
    cmds += [[sys.executable, str(p)] for p in sorted((ROOT / 'tests').glob('test_*.py'))]   # the unit tests of this runner
    res = []
    for c in cmds:
        name = pathlib.Path(c[-1]).name
        try:
            r = subprocess.run(c, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
            out = (r.stdout + r.stderr).strip()
            ok, why, _ = verdict(r.returncode, out)   # the same rule as the browser tests: exit 0, a summary, no failure, at least one check
            if not ok: out += '\n(%s)' % why
        except subprocess.TimeoutExpired as e:
            out, ok = (text_of(e.stdout) + text_of(e.stderr)).strip() + '\n(timed out after %ds)' % timeout, False
        except OSError as e:
            out, ok = 'could not start node: %s' % e, False
        lines = [l for l in out.split('\n') if l.strip()]
        res.append((name, ok, (summary_line(out) or (lines[-1] if lines else ''))[:120], out))
    return res

def free_port():
    with socket.socket() as sk:  # a port nobody holds, also when an earlier run left a server behind
        sk.bind(('127.0.0.1', 0))
        return sk.getsockname()[1]

def shard_count(dur, uses_harness):
    """How many parts a file of this recorded duration runs in. A pure function of the map, so the same map gives the same plan. A file under
    twice SHARD_SECONDS runs whole: each extra process costs a few seconds before its first check, so splitting a short file loses time."""
    if not uses_harness: return 1   # only the shared harness knows how to run part of a file
    return 1 if dur < 2 * SHARD_SECONDS else min(MAX_SHARDS, -(-int(dur) // SHARD_SECONDS))

_HARNESS = {}
def shards_for(m, name):
    """How many parts a file runs in: none unless it is in SPLIT_OK (proven to pass split), never if it is in NEVER_SPLIT or the map learned
    that it failed split; else by how long it took last time."""
    if name in NEVER_SPLIT or name not in SPLIT_OK or name in m.get('noshard', []): return 1
    if name not in _HARNESS: _HARNESS[name] = 'session(' in (E2E / (name + '.py')).read_text(encoding='utf-8', errors='replace')
    return shard_count(m['tests'].get(name, {}).get('dur', 0), _HARNESS[name])

def whole_dur(rs):
    """One duration for a file run in parts: the parts' times added, less the start-up each extra process paid, so that recording it does not
    make the next run split more (the sum of parts is always longer than the file whole)."""
    return max(max(r['dur'] for r in rs), sum(r['dur'] for r in rs) - START_SECONDS * (len(rs) - 1))

def retry_workers(j, n):
    """How many failed files are rerun at once: a third of the workers, at most MAX_RETRY_WORKERS, at most one per file, at least one."""
    return max(1, min(n, j // 3, MAX_RETRY_WORKERS))

def make_plan(m, chosen, split=True):
    """[(name, shard 'i/k' or None)], the longest parts first; equal lengths in name order, so the order does not depend on the dict.
    split=False (--map) runs every file whole: the map's durations and coverage then come from files that ran as they are."""
    plan = [(n, i, k) for n in chosen for k in [shards_for(m, n) if split else 1] for i in range(k)]
    plan.sort(key=lambda t: (-m['tests'].get(t[0], {}).get('dur', DEFAULT_DUR) / t[2], t[0], t[1]))
    return [(n, '%d/%d' % (i, k) if k > 1 else None) for n, i, k in plan]

def quick_pick(chosen, score, durs, workers, limit):
    """-> (kept, left out): the tests the change belongs to most first (ties by name), as many as fit in about `limit` seconds of wall time."""
    used, keep, skipped = 0.0, [], []
    for n in sorted(chosen, key=lambda n: (-score.get(n, 0.0), n)):
        est = durs.get(n, DEFAULT_DUR) * 1.2 / workers   # the wall time it adds on a full set of workers
        if keep and used + est > limit: skipped.append(n); continue
        keep.append(n); used += est
    return keep, skipped

def run_e2e(name, port, cover_dir, shard=None, timeout=E2E_TIMEOUT):
    env = dict(os.environ, YC_PORT=str(port), PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
    if cover_dir: env['YC_COVER'] = cover_dir
    if shard: env['YC_SHARD'] = shard
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, name + '.py'], cwd=E2E, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        code, out = r.returncode, r.stdout + r.stderr
    except subprocess.TimeoutExpired as e:
        code, out = None, text_of(e.stdout) + text_of(e.stderr)
    ok, why, checks = verdict(code, out, allow_empty=bool(shard))
    return {'name': name, 'shard': shard, 'ok': ok, 'why': why, 'checks': checks, 'dur': time.time() - t0, 'out': out, 'code': code}

def clear_cover(cover_dir, name):
    """Forget the coverage a file's earlier attempts wrote: a retry must not merge with the lines a failed attempt ran."""
    if cover_dir:
        for f in list(pathlib.Path(cover_dir).glob(name + '.json')) + list(pathlib.Path(cover_dir).glob(name + '.s*.json')): f.unlink()

def retry(name, parts, cover_dir, port=None):
    """A file that failed in a crowd gets one go on its own, whole: parallel runs can be slow enough to trip a timeout, and some files cannot
    be split by scenario (their scenarios hand state to each other). -> the whole run, with what the first attempt said about it."""
    clear_cover(cover_dir, name)
    r = run_e2e(name, port or free_port(), cover_dir)   # verdict already fails a run in which no check ran
    r['first'] = [(p['shard'], p['why'], failure_lines(p['out'], 20)) for p in parts if not p['ok']]
    r['was_split'] = any(p['shard'] for p in parts)
    return r

def outcome(bad, recovered, strict):
    """-> (the word the run ends with, exit code). A file that passed only on retry is named as such, never as a plain pass; --strict fails it."""
    if bad: return 'FAILED', 1
    if recovered and strict: return 'FAILED (--strict: %d passed only on retry)' % len(recovered), 1
    if recovered: return 'passed, but %d only on retry' % len(recovered), 0
    return 'all passed', 0

def main():
    ap = argparse.ArgumentParser(description='run the tests a change can affect')
    ap.add_argument('--all', action='store_true'); ap.add_argument('--map', action='store_true'); ap.add_argument('--list', action='store_true')
    ap.add_argument('--base', default='origin/main'); ap.add_argument('-j', type=int, default=6); ap.add_argument('--no-update', action='store_true')
    ap.add_argument('--strict', action='store_true', help='exit 1 when a file passed only on retry')
    ap.add_argument('--quick', nargs='?', const=120, type=int, metavar='SECONDS', help='only as many of the selected tests as fit in this time (default 120), the ones the change belongs to most first')
    a = ap.parse_args()
    t_start = time.time()
    cpu0 = 0.0
    if resource: r0 = resource.getrusage(resource.RUSAGE_CHILDREN); cpu0 = r0.ru_utime + r0.ru_stime
    if a.base == 'origin/main':  # compare with the main of today
        try: fetched = subprocess.run(['git', 'fetch', '-q', 'origin', 'main'], cwd=ROOT, capture_output=True, timeout=30).returncode == 0
        except (subprocess.TimeoutExpired, OSError): fetched = False
        if not fetched: print('warning: git fetch failed; comparing with the origin/main this clone already has, which may be stale')
    names = sorted(p.stem for p in E2E.glob('e2e_*.py'))
    b =subprocess.run([sys.executable, 'build.py'], cwd=ROOT, capture_output=True, text=True)
    if b.returncode: print(b.stdout, b.stderr); return 1
    m = load_map()
    reasons, notes, score = {}, [], {}
    if a.all or a.map or not m:
        reasons = {n: ('--map' if a.map else '--all' if a.all else 'no map yet: run everything and build it') for n in names}
        if a.map or not m: m = empty_map(m, names)   # --map starts over, but keeps which files cannot be split
    else:
        if sh('git', 'rev-parse', '--verify', '-q', a.base).returncode:  # falling back to HEAD would see only uncommitted changes and select too little
            print('base %s does not exist here: fetch it or pass --base REF' % a.base); return 1
        sel, notes, score = select(a.base, m, names)
        for n in names:  # new or edited tests, and tests the map has no coverage for, always run
            t = m['tests'].get(n)
            if t is None: sel.setdefault(n, 'not in the map yet')
            elif t['sha'] != sha(E2E / (n + '.py')): sel.setdefault(n, 'the test changed since the map')
        reasons = sel
    chosen = [n for n in names if n in reasons]
    skipped = []
    if a.quick and len(chosen) > 1:
        chosen, skipped = quick_pick(chosen, score, {n: t.get('dur', DEFAULT_DUR) for n, t in m['tests'].items()}, a.j, a.quick)
    chosen.sort(key=lambda n: (-m['tests'].get(n, {}).get('dur', DEFAULT_DUR), n))  # the long ones first
    print('base %s, map from %s' % (a.base, m.get('commit') or 'nothing'))
    print('e2e: %d of %d tests' % (len(chosen), len(names)))
    why = {}
    for n in chosen: why.setdefault(reasons[n], []).append(n)
    for r, ns in sorted(why.items(), key=lambda kv: -len(kv[1])): print('  %s: %s' % (r, ', '.join(x.replace('e2e_', '') for x in ns[:12]) + (' …' if len(ns) > 12 else '')))
    for n in notes: print('  note:', n)
    if skipped: print('  --quick left out %d of the selected tests to stay near %ds: %s (run without --quick for them)' % (len(skipped), a.quick, ', '.join(x.replace('e2e_', '') for x in skipped)))
    if a.list: return 0
    cover = tempfile.mkdtemp(prefix='yc-cover-') if not a.no_update else None
    plan = make_plan(m, chosen, split=not a.map)
    print('running %d parts on %d workers%s' % (len(plan), a.j, ' (--map: every file whole)' if a.map else ''))
    results, bad, parts, firsts, recovered = {}, [], {}, {}, []
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.j) as pool, concurrent.futures.ThreadPoolExecutor(max_workers=1) as side:
        node_f = side.submit(run_node)   # the Node tests run beside the browsers, not in one of their places
        futs = [pool.submit(lambda t: run_e2e(t[0], free_port(), cover, t[1]), t) for t in plan]
        for f in concurrent.futures.as_completed(futs):
            r = f.result(); parts.setdefault(r['name'], []).append(r)
            print('%s %s%s (%.0fs) %s' % ('ok  ' if r['ok'] else 'FAIL', r['name'], ' ' + r['shard'] if r['shard'] else '', r['dur'], summary_line(r['out']) or r['why']), flush=True)
    node = node_f.result()
    for n in sorted(parts):
        rs = parts[n]
        ok = all(r['ok'] for r in rs) and sum(r['checks'] for r in rs) > 0   # a file in which no check ran has not passed
        why = next((r['why'] for r in rs if not r['ok']), '' if ok else 'no check ran')
        results[n] = {'name': n, 'ok': ok, 'why': why, 'dur': whole_dur(rs), 'out': '\n'.join(r['out'] for r in rs if not r['ok']) or '\n'.join(r['out'] for r in rs)}
        if not ok: bad.append(n)
    for n, ok, last, out in node:
        print('%s node %s %s' % ('ok  ' if ok else 'FAIL', n, last))
        if not ok: bad.append('node:' + n); results['node:' + n] = {'ok': False, 'why': 'exit', 'out': out}
    # the files that failed in a crowd get one go each on their own, whole, a few at a time (retry_workers): parallel runs can be slow enough to
    # trip a timeout, and some files cannot be split by scenario (their scenarios hand state to each other)
    again = [x for x in bad if not x.startswith('node:')]
    if again:
        nw = retry_workers(a.j, len(again))
        print('running %d failed files again, whole, on their own, %d at a time' % (len(again), nw))
        with concurrent.futures.ThreadPoolExecutor(max_workers=nw) as rp:
            for n, r in zip(again, rp.map(lambda n: retry(n, parts[n], cover), again)):
                print('%s %s alone (%.0fs)' % ('ok  ' if r['ok'] else 'FAIL', n, r['dur']))
                firsts[n] = r['first']; results[n] = r
                if r['ok']:
                    if r['was_split']:
                        print('  (it failed split and passed whole: not split from now on)')
                        learn_noshard(m, n)
                    else: print('  (it failed alongside the others and passed alone: the cause is not established; the first attempt is below)')
                    recovered.append(n)
                    for shard, why, ls in r['first']: print('\n'.join(first_attempt_report(shard, why, ls)))
                    bad.remove(n)
    for n in bad:
        r = results.get(n)
        if r:
            print('--- %s%s' % (n, ' (failed again on its own, whole)' if n in firsts else ''))
            print('\n'.join('  ' + l for l in ['why: ' + r['why']] + failure_lines(r['out'])))
    if cover:  # (None under --no-update) what a test that passed ran is true whatever the others did
        for n in [c for c in chosen if c not in bad]:
            fs = sorted(pathlib.Path(cover).glob(n + '.json')) + sorted(pathlib.Path(cover).glob(n + '.s*.json'))
            if fs:
                cov = {}
                for f in fs:
                    for k, v in json.loads(f.read_text(encoding='utf-8')).items(): cov.setdefault(k, set()).update(v)
                absorb(m, n, cov, results[n]['dur'], sha(E2E / (n + '.py')))
            else:  # a test with no coverage of its own (it does not use the shared harness): remember that it passed as it is now
                t = m['tests'].setdefault(n, {'cov': False, 'lines': 0, 'fetched': []})
                t.update(sha=sha(E2E / (n + '.py')), dur=round(results[n]['dur'], 1))
                bit(m, n)
        for n in list(m['tests']):
            if n not in names: forget(m, n)
        m['noshard'] = sorted(set(m.get('noshard', [])) & set(names))
        finish_map(m)
        print('map updated for %d tests' % len([c for c in chosen if c not in bad]))
    if cover: shutil.rmtree(cover, ignore_errors=True)
    cpu = ''
    if resource:
        u = resource.getrusage(resource.RUSAGE_CHILDREN)
        used = u.ru_utime + u.ru_stime - cpu0
        cpu = '; %.0f CPU seconds on %d cores (%.0f%% busy)' % (used, os.cpu_count(), 100 * used / max(1, (time.time() - t_start) * (os.cpu_count() or 1)))
    if recovered: print('passed only on retry (each failed its first attempt; see the first attempts above): %s' % ', '.join(sorted(recovered)))
    status, code = outcome(bad, recovered, a.strict)
    print('%s in %.0fs: %d e2e files, %d node files%s' % (status, time.time() - t_start, len(chosen), len(node), cpu))
    return code

if __name__ == '__main__':
    sys.exit(main())
