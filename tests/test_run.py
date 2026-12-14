#!/usr/bin/env python3
"""Unit tests of tests/run.py: how it judges a run, plans the parts, keeps what it learned and reports failures. No browser, no git.
   python3 tests/test_run.py      (run.py runs it too, with the Node tests)"""
import json, os, pathlib, re, sys, tempfile, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import run

REAL_E2E = run.E2E


def patch(test, obj, name, value):
    old = getattr(obj, name); setattr(obj, name, value); test.addCleanup(lambda: setattr(obj, name, old))


class Verdict(unittest.TestCase):
    def test_pass(self):
        self.assertEqual(run.verdict(0, 'x\npassed 21 failed 0\n'), (True, '', 21))
        self.assertEqual(run.verdict(0, 'passed 18, failed 0\n'), (True, '', 18))

    def test_every_summary_format_the_suites_print(self):
        # one line per suite family
        for out, n in [('passed 52 failed 0', 52), ('passed 18, failed 0', 18), ('40 captcha checks passed', 40),
                       ('15 consent checks passed', 15), ('83 landing checks passed', 83), ('28 confirm-link checks passed', 28),
                       ('255 food search checks passed', 255), ('8 checks passed', 8), ('12 parity checks passed', 12),
                       ('645 plan check tests passed', 645), ('12576 starter checks passed', 12576), ('35 service worker checks passed', 35),
                       ('progression ok, 28 groups', 28), ('schedhist: 136 checks passed', 136), ('588 checks passed', 588),
                       ('ℹ tests 5\nℹ pass 5\nℹ fail 0\nℹ duration_ms 110.3', 5), ('# pass 4\n# fail 0', 4),
                       ('....\nRan 12 tests in 0.3s\n\nOK', 12)]:
            self.assertEqual(run.verdict(0, 'noise\n' + out + '\n'), (True, '', n), out)

    def test_zero_exit_is_not_enough(self):
        ok, why, _ = run.verdict(0, 'something printed, then the run stopped\n')
        self.assertFalse(ok); self.assertIn('no summary', why)
        self.assertFalse(run.verdict(0, '')[0])
        self.assertFalse(run.verdict(0, 'done\n')[0])

    def test_failed_checks_fail_even_with_exit_zero(self):
        for out in ('FAIL a\npassed 5 failed 1\n', 'passed 5, failed 2\n', '5 checks passed, 1 failed\n', 'ℹ pass 5\nℹ fail 1\n',
                    'Ran 3 tests in 0.1s\n\nFAILED (failures=1)\n'):
            ok, why, _ = run.verdict(0, out)
            self.assertFalse(ok, out); self.assertIn('check failed', why)

    def test_exit_code_and_timeout(self):
        self.assertEqual(run.verdict(1, 'passed 5 failed 0\n')[:2], (False, 'exit code 1'))
        self.assertFalse(run.verdict(1, '')[0])
        ok, why, _ = run.verdict(None, 'passed 5 failed 0\n')
        self.assertFalse(ok); self.assertIn('timed out', why)

    def test_zero_checks_is_not_a_pass(self):
        for out in ('passed 0 failed 0\n', '0 checks passed\n', 'ℹ pass 0\nℹ fail 0\n', 'progression ok, 0 groups\n'):
            ok, why, n = run.verdict(0, out)
            self.assertFalse(ok, out); self.assertEqual((why, n), ('no check ran', 0))

    def test_a_part_of_a_split_file_may_hold_no_check(self):
        self.assertEqual(run.verdict(0, 'passed 0 failed 0\n', allow_empty=True), (True, '', 0))
        self.assertFalse(run.verdict(0, '', allow_empty=True)[0])               # but it still has to print its summary
        self.assertFalse(run.verdict(0, 'passed 0 failed 1\n', allow_empty=True)[0])

    def test_summary_line_finds_the_line_to_show(self):
        self.assertEqual(run.summary_line('a\nschedhist: 136 checks passed\n'), 'schedhist: 136 checks passed')
        self.assertEqual(run.summary_line('a\nℹ pass 5\nℹ fail 0\n'), 'ℹ pass 5')
        self.assertEqual(run.summary_line('nothing here'), '')


class FailureLines(unittest.TestCase):
    def test_picks_the_explaining_lines(self):
        out = 'noise\nFAIL rest timer starts \nmore\nPAGE ERRORS: []\nTraceback (most recent call last):\n'
        self.assertEqual(run.failure_lines(out), ['FAIL rest timer starts ', 'PAGE ERRORS: []', 'Traceback (most recent call last):'])

    def test_a_playwright_crash_is_kept_down_to_its_call_log(self):
        out = ('noise\nPAGE ERRORS: []\nTraceback (most recent call last):\n  File "e2e_x.py", line 9, in s1\n    page.click("#a")\n'
               'playwright._impl._errors.TimeoutError: Page.click: Timeout 30000ms exceeded.\nCall log:\n  - waiting for locator("#a")\n  - element is not visible\n')
        ls = run.failure_lines(out)
        self.assertEqual(ls[0], 'PAGE ERRORS: []')
        self.assertTrue(ls[-4].endswith('Page.click: Timeout 30000ms exceeded.'))
        self.assertEqual(ls[-3:], ['Call log:', '  - waiting for locator("#a")', '  - element is not visible'])

    def test_a_long_crash_loses_its_middle_not_its_end(self):
        out = 'Traceback (most recent call last):\n' + '\n'.join('  frame %d' % i for i in range(40)) + '\nError: the cause'
        ls = run.failure_lines(out, 10)
        self.assertEqual(len(ls), 10); self.assertEqual(ls[0], 'Traceback (most recent call last):'); self.assertEqual(ls[1], '...'); self.assertEqual(ls[-1], 'Error: the cause')

    def test_first_attempt_report_prints_every_line(self):
        self.assertEqual(run.first_attempt_report('1/2', 'exit code 1', ['a', 'b', 'c']), ['  first attempt 1/2: exit code 1', '    a', '    b', '    c'])
        self.assertEqual(run.first_attempt_report(None, 'exit code 1', []), ['  first attempt: exit code 1'])

    def test_never_empty_when_there_is_output(self):
        out = '\n'.join('line %d' % i for i in range(30))
        ls = run.failure_lines(out)
        self.assertEqual(ls[-1], 'line 29'); self.assertEqual(len(ls), 8)
        self.assertEqual(run.failure_lines(''), [])


class Shards(unittest.TestCase):
    def test_count(self):
        self.assertEqual(run.shard_count(10, True), 1)
        self.assertEqual(run.shard_count(39, True), 1)      # under twice SHARD_SECONDS: whole, not over-split
        self.assertEqual(run.shard_count(40, True), 2)
        self.assertEqual(run.shard_count(60, True), 3)
        self.assertEqual(run.shard_count(5000, True), run.MAX_SHARDS)
        self.assertEqual(run.shard_count(500, False), 1)    # does not use the shared harness

    def test_split_is_opt_in_and_the_lists_do_not_overlap(self):
        self.assertFalse(run.SPLIT_OK & run.NEVER_SPLIT)
        self.assertIn('e2e_fuzz', run.NEVER_SPLIT)
        for n in ('e2e_gentle', 'e2e_tickets', 'e2e_onboard', 'e2e_strava'): self.assertIn(n, run.NEVER_SPLIT)
        for n in run.SPLIT_OK | run.NEVER_SPLIT:
            src = (REAL_E2E / (n + '.py')).read_text(encoding='utf-8', errors='replace')   # no stale names
            if n in run.SPLIT_OK: self.assertIn('session(', src, n)   # only the shared harness knows how to run part of a file

    def plan_of(self, noshard=(), split=True):
        patch(self, run, 'SPLIT_OK', frozenset({'e2e_a', 'e2e_b', 'e2e_c', 'e2e_d'}))
        patch(self, run, 'NEVER_SPLIT', frozenset({'e2e_d'}))
        run._HARNESS.update({'e2e_a': True, 'e2e_b': True, 'e2e_c': True, 'e2e_d': True, 'e2e_e': True})
        m = {'tests': {'e2e_a': {'dur': 60}, 'e2e_b': {'dur': 60}, 'e2e_c': {'dur': 8}, 'e2e_d': {'dur': 300}, 'e2e_e': {'dur': 300}}, 'noshard': list(noshard)}
        return run.make_plan(m, ['e2e_e', 'e2e_d', 'e2e_c', 'e2e_b', 'e2e_a'], split)

    def test_plan_is_deterministic_and_longest_first(self):
        p = self.plan_of()
        self.assertEqual(p, self.plan_of())
        self.assertEqual(p[:2], [('e2e_d', None), ('e2e_e', None)])   # 300 s whole first; equal lengths by name
        self.assertEqual(p[2], ('e2e_a', '0/3'))                       # 20 s parts: by name, then part
        self.assertEqual(p[5], ('e2e_b', '0/3'))
        self.assertEqual(p[-1], ('e2e_c', None))
        self.assertEqual(len(p), 9)

    def test_only_opted_in_files_are_split(self):
        p = self.plan_of()
        self.assertEqual([x for x in p if x[0] == 'e2e_e'], [('e2e_e', None)])   # long, but not in SPLIT_OK
        self.assertEqual([x for x in p if x[0] == 'e2e_d'], [('e2e_d', None)])   # opted in and excluded: the exclusion wins

    def test_noshard_file_runs_whole(self):
        p = self.plan_of(['e2e_a'])
        self.assertIn(('e2e_a', None), p)
        self.assertEqual(len([x for x in p if x[0] == 'e2e_b']), 3)

    def test_map_runs_every_file_whole(self):
        p = self.plan_of(split=False)
        self.assertEqual(len(p), 5)
        self.assertTrue(all(shard is None for _, shard in p))

    def test_duration_of_parts_does_not_grow_with_the_number_of_parts(self):
        rs = [{'dur': 23.0}, {'dur': 22.0}, {'dur': 21.0}]
        self.assertEqual(run.whole_dur(rs), 66.0 - 2 * run.START_SECONDS)
        self.assertEqual(run.whole_dur([{'dur': 12.0}]), 12.0)
        self.assertEqual(run.whole_dur([{'dur': 30.0}, {'dur': 1.0}]), 30.0)   # never under the longest part


class RetryWorkers(unittest.TestCase):
    def test_bounded(self):
        self.assertEqual(run.retry_workers(7, 9), 2)
        self.assertEqual(run.retry_workers(30, 9), run.MAX_RETRY_WORKERS)
        self.assertEqual(run.retry_workers(7, 1), 1)
        self.assertEqual(run.retry_workers(1, 5), 1)
        self.assertEqual(run.retry_workers(2, 5), 1)
        self.assertEqual(run.retry_workers(6, 0), 1)


class Quick(unittest.TestCase):
    def test_closest_first_and_ties_by_name(self):
        durs = {'a': 60, 'b': 60, 'c': 60}
        sc = {'a': 1.0, 'b': 1.0, 'c': 5.0}
        self.assertEqual(run.quick_pick(['c', 'b', 'a'], sc, durs, 6, 20), (['c'], ['a', 'b']))   # 12 s each: one fits, c first, then a before b
        self.assertEqual(run.quick_pick(['c', 'b', 'a'], sc, durs, 6, 130), (['c', 'a', 'b'], []))
        self.assertEqual(run.quick_pick(['b', 'a', 'c'], sc, durs, 6, 20), (['c'], ['a', 'b']))

    def test_always_keeps_one(self):
        keep, left = run.quick_pick(['a', 'b'], {}, {'a': 1000, 'b': 1000}, 1, 10)
        self.assertEqual((keep, left), (['a'], ['b']))


class Selection(unittest.TestCase):
    def test_every_file_that_never_opens_a_harness_session_is_chosen_by_static(self):
        # importing the harness is not enough: only a call to session()/session_ok() attaches the coverage recorder
        for p in sorted(REAL_E2E.glob('e2e_*.py')):
            if not re.search(r'\bsession(_ok)?\(', p.read_text(encoding='utf-8', errors='replace')):
                self.assertIn(p.stem, run.STATIC, p.stem + ' records no coverage, so only STATIC can select it')

    def select(self, files, tests, index=None, hunks=None, smoke=(), names=None):
        """-> (selection, notes) for changed `files`, a map of `tests` ({name: files it fetched}) and `index` ({file: {line: bit mask in hex}});
        `hunks` stands in for git: {file: [hunk, ...]}. `names`: the test files that exist (default: the mapped ones and e2e_confirmlink)."""
        patch(self, run, 'changed_files', lambda base: files)
        patch(self, run, 'hunks', lambda base, f: hunks[f])
        idx = {f: {run.h(l): mask for l, mask in lines.items()} for f, lines in (index or {}).items()}
        m = {'tests': {n: {'fetched': f} for n, f in tests.items()}, 'index': idx, 'smoke': list(smoke), 'order': list(tests)}
        sel, notes, _ = run.select('HEAD', m, names or sorted(set(tests) | {'e2e_confirmlink'}))
        return sel, notes

    def test_confirmlink_follows_the_sign_in_files(self):
        for f in ('web.js', 'config.js', 'captcha.js', 'i18n.js', 'vendor/supabase.js'):
            sel, _ = self.select([f], {'e2e_x': [f]})
            self.assertIn('e2e_confirmlink', sel, f)
        self.assertNotIn('e2e_confirmlink', self.select(['README.md'], {'e2e_x': []})[0])

    def test_pages_follow_the_two_pages_they_open(self):
        for f in ('privacy.html', 'connect.html'):   # IGNORED for every other test
            self.assertEqual(sorted(self.select([f], {'e2e_pages': []})[0]), ['e2e_pages'], f)
        self.assertNotIn('e2e_pages', self.select(['README.md'], {'e2e_pages': []})[0])

    # five tests, a..e; a line is core when 4 or more of them ran it
    TESTS = {'e2e_' + c: [] for c in 'abcde'}
    INDEX = {'app.js': {'function save(items) {': '1', 'neighbour line here();': '2', 'const everywhere = 1;': '1f'}}

    def hunk(self, rm=(), add=(), ctx=(), reg='s'):
        return {'rm': list(rm), 'add': list(add), 'ctx': list(ctx), 'reg': {reg}}

    def select_js(self, hk, smoke=('e2e_c',)):
        return self.select(['app.js'], self.TESTS, self.INDEX, {'app.js': [hk]}, smoke, sorted(self.TESTS))

    def test_a_changed_line_selects_the_tests_that_ran_it(self):
        sel, notes = self.select_js(self.hunk(rm=['function save(items) {'], add=['function save(list) {']))
        self.assertEqual(sorted(sel), ['e2e_a']); self.assertEqual(notes, [])

    def test_a_line_too_short_for_the_map_is_placed_by_its_surroundings(self):
        sel, _ = self.select_js(self.hunk(rm=['return 0;'], add=['return 1;'], ctx=['neighbour line here();']))
        self.assertEqual(sorted(sel), ['e2e_b'])

    def test_a_short_line_change_with_nothing_known_around_it_still_selects_something(self):
        for rm, add in ((['return 0;'], ['return 1;']), (['i < n'], ['i <= n']), (['break;'], [])):
            sel, notes = self.select_js(self.hunk(rm=rm, add=add, ctx=['something nobody ran']))
            self.assertEqual(sorted(sel), ['e2e_c'], rm); self.assertTrue(notes)

    def test_a_blank_line_change_selects_nothing(self):
        self.assertEqual(self.select_js(self.hunk(add=['', '   ']))[0], {})

    def test_start_up_code_runs_the_smoke_set(self):
        sel, notes = self.select_js(self.hunk(rm=['const everywhere = 1;'], add=['const everywhere = 2;'], ctx=['something nobody ran']))
        self.assertEqual(sorted(sel), ['e2e_c']); self.assertTrue(any('start-up' in n for n in notes))

    def test_new_code_is_placed_by_its_surroundings_else_the_smoke_set(self):
        self.assertEqual(sorted(self.select_js(self.hunk(add=['brand new statement();'], ctx=['neighbour line here();']))[0]), ['e2e_b'])
        self.assertEqual(sorted(self.select_js(self.hunk(add=['brand new statement();']))[0]), ['e2e_c'])

    def html(self, rm, add, reg):
        return self.select(['index.html'], self.TESTS, {'index.html': {'<div id="x"></div>': '1'}}, {'index.html': [self.hunk(rm, add, reg=reg)]},
                           ('e2e_c',), sorted(self.TESTS))[0]

    def test_markup_changes_run_everything_however_short_the_line(self):
        for rm in (['</div>'], ['<b>'], ['<p id="intro">Welcome back</p>']):
            self.assertEqual(sorted(self.html(rm, [], 'm')), sorted(self.TESTS), rm)

    def test_a_rebuild_alone_is_not_a_change_but_app_code_naming_the_stamp_is(self):
        stamp = ['<meta name="yc-build" content="abc">', '<!--sec--><meta http-equiv="Content-Security-Policy" content="x">']
        self.assertEqual(self.html(stamp, ['<meta name="yc-build" content="def">'], 'm'), {})
        sel = self.html([], ['const b = document.querySelector(\'meta[name="yc-build"]\');'], 's')
        self.assertTrue(sel)   # new app code: nothing known about it, so it is not dropped

    def test_a_deleted_test_leaves_no_bit_behind(self):
        m = {'order': ['e2e_a', 'e2e_b', 'e2e_c'], 'tests': {'e2e_a': {}, 'e2e_b': {}, 'e2e_c': {}},
             'index': {'f.js': {'k1': '7', 'k2': '2'}, 'g.js': {'k3': '2'}}}
        run.forget(m, 'e2e_b')
        self.assertEqual(m['index'], {'f.js': {'k1': '5'}})   # k2 and g.js only b ran: gone
        self.assertEqual(sorted(m['tests']), ['e2e_a', 'e2e_c'])
        self.assertEqual(m['order'], ['e2e_a', 'e2e_b', 'e2e_c'])   # its slot stays, so the later tests' bits keep their meaning
        run.forget(m, 'e2e_never_ran')   # a name the map never had is not an error
        self.assertEqual(m['index'], {'f.js': {'k1': '5'}})


class Outcome(unittest.TestCase):
    def test_a_retry_recovery_is_never_a_plain_pass(self):
        self.assertEqual(run.outcome([], [], False), ('all passed', 0))
        self.assertEqual(run.outcome([], [], True), ('all passed', 0))
        self.assertEqual(run.outcome([], ['e2e_a'], False), ('passed, but 1 only on retry', 0))
        self.assertEqual(run.outcome([], ['e2e_a', 'e2e_b'], True), ('FAILED (--strict: 2 passed only on retry)', 1))

    def test_a_failure_fails_with_or_without_recoveries(self):
        for strict in (False, True):
            self.assertEqual(run.outcome(['e2e_a'], [], strict), ('FAILED', 1))
            self.assertEqual(run.outcome(['node:x'], ['e2e_b'], strict), ('FAILED', 1))


class MapLearning(unittest.TestCase):
    def test_map_rebuild_keeps_noshard_of_files_that_still_exist(self):
        old = {'noshard': ['e2e_tickets', 'e2e_gone']}
        m = run.empty_map(old, ['e2e_tickets', 'e2e_x'])
        self.assertEqual(m['noshard'], ['e2e_tickets'])
        self.assertEqual(m['tests'], {}); self.assertEqual(m['index'], {})

    def test_no_old_map(self):
        self.assertEqual(run.empty_map()['noshard'], [])
        self.assertEqual(run.empty_map(None, ['e2e_a'])['noshard'], [])

    def test_learning_is_deduplicated_and_sorted(self):
        m = {}
        for n in ('e2e_b', 'e2e_a', 'e2e_b'): run.learn_noshard(m, n)
        self.assertEqual(m['noshard'], ['e2e_a', 'e2e_b'])


class Running(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        patch(self, run, 'E2E', pathlib.Path(self.tmp.name))

    def script(self, name, body): (run.E2E / (name + '.py')).write_text(body, encoding='utf-8')

    def test_pass_fail_silent_and_timeout(self):
        self.script('e2e_ok', 'print("passed 3 failed 0")')
        self.script('e2e_bad', 'print("FAIL x"); print("passed 1 failed 1"); raise SystemExit(1)')
        self.script('e2e_silent', 'pass')
        self.script('e2e_zero', 'print("passed 0 failed 0")')
        self.script('e2e_hang', 'import time; print("passed 1 failed 0", flush=True); time.sleep(30)')
        self.assertTrue(run.run_e2e('e2e_ok', 1, None)['ok'])
        self.assertFalse(run.run_e2e('e2e_bad', 1, None)['ok'])
        s = run.run_e2e('e2e_silent', 1, None)
        self.assertFalse(s['ok']); self.assertIn('no summary', s['why'])
        self.assertFalse(run.run_e2e('e2e_zero', 1, None)['ok'])
        self.assertTrue(run.run_e2e('e2e_zero', 1, None, '0/2')['ok'])   # an empty part is the caller's to total
        h = run.run_e2e('e2e_hang', 1, None, timeout=2)
        self.assertFalse(h['ok']); self.assertIn('timed out', h['why'])

    def test_shard_and_cover_reach_the_process(self):
        self.script('e2e_env', 'import os; print("passed 1 failed 0"); print("cover", os.environ.get("YC_COVER"), "shard", os.environ.get("YC_SHARD"), "port", os.environ.get("YC_PORT"))')
        r = run.run_e2e('e2e_env', 4321, '/somewhere', '1/3')
        self.assertIn('cover /somewhere shard 1/3 port 4321', r['out'])

    def test_retry_clears_stale_coverage_and_keeps_the_first_failure(self):
        self.script('e2e_f', 'print("passed 4 failed 0")')
        cov = pathlib.Path(self.tmp.name) / 'cov'; cov.mkdir()
        for f in ('e2e_f.s0.json', 'e2e_f.s1.json', 'e2e_f.json', 'e2e_other.json'): (cov / f).write_text('{}')
        parts = [{'shard': '0/2', 'ok': True, 'why': '', 'out': 'passed 2 failed 0'},
                 {'shard': '1/2', 'ok': False, 'why': 'exit code 1', 'out': 'FAIL step two\nTraceback (most recent call last):'}]
        r = run.retry('e2e_f', parts, str(cov), port=1)
        self.assertTrue(r['ok']); self.assertTrue(r['was_split'])
        self.assertEqual(r['first'], [('1/2', 'exit code 1', ['FAIL step two', 'Traceback (most recent call last):'])])
        self.assertEqual(sorted(p.name for p in cov.iterdir()), ['e2e_other.json'])

    def test_retry_of_a_file_that_runs_no_checks_fails(self):
        self.script('e2e_z', 'print("passed 0 failed 0")')
        r = run.retry('e2e_z', [{'shard': None, 'ok': False, 'why': 'x', 'out': ''}], None, port=1)
        self.assertFalse(r['ok']); self.assertFalse(r['was_split'])


class Node(unittest.TestCase):
    def test_failures_carry_their_output_and_a_missing_binary_is_a_failure(self):
        orig = run.subprocess.run
        def fake(cmd, **kw):   # nothing is started: this very file is among the commands run_node builds
            if cmd[0] == 'node': raise FileNotFoundError('node')
            return run.subprocess.CompletedProcess(cmd, 3, 'out line\n', 'boom\n')
        run.subprocess.run = fake
        self.addCleanup(lambda: setattr(run.subprocess, 'run', orig))
        res = run.run_node(timeout=60)
        node = [r for r in res if r[0].endswith('.mjs')]
        self.assertTrue(node)
        for name, ok, last, out in node:
            self.assertFalse(ok); self.assertIn('could not start node', out)
        py = [r for r in res if r[0].endswith('.py')]
        self.assertTrue(py)
        for name, ok, last, out in py:   # a failing process: its output and exit code are kept, the last line is not empty
            self.assertFalse(ok); self.assertEqual(last, '(exit code 3)'); self.assertIn('boom', out)

    def test_a_silent_zero_exit_node_test_is_a_failure(self):
        orig = run.subprocess.run
        run.subprocess.run = lambda cmd, **kw: run.subprocess.CompletedProcess(cmd, 0, '', '')
        self.addCleanup(lambda: setattr(run.subprocess, 'run', orig))
        res = run.run_node(timeout=60)
        self.assertTrue(res)
        for name, ok, last, out in res: self.assertFalse(ok); self.assertIn('no summary', out)

    def test_each_node_summary_format_passes(self):
        orig = run.subprocess.run
        run.subprocess.run = lambda cmd, **kw: run.subprocess.CompletedProcess(cmd, 0, 'ℹ tests 2\nℹ pass 2\nℹ fail 0\nℹ duration_ms 9\n', '')
        self.addCleanup(lambda: setattr(run.subprocess, 'run', orig))
        for name, ok, last, out in run.run_node(timeout=60): self.assertTrue(ok, name); self.assertEqual(last, 'ℹ pass 2')


if __name__ == '__main__':
    unittest.main()
