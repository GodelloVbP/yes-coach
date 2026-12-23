"""Progress: the summary tiles, the PR badge on a lift whose latest session beat the rest, and the estimated one-rep max."""
from harness import *

def seed(be):
    seed_root(be)
    for ex, nm, g, u in (('bench', 'Bench press', 'Chest', 'kg'), ('ohp', 'Overhead press', 'Shoulders', 'kg'), ('dip', 'Pull-up', 'Back', 'bw')):
        seed_exercise(be, ex, nm, g, u)
    plan = [(1, 'bench', [(82.5, 5), (80, 6)]), (1, 'ohp', [(40, 8)]), (4, 'bench', [(80, 6), (77.5, 6)]), (4, 'dip', [(None, 10), (None, 9)]),
            (8, 'bench', [(77.5, 6)]), (8, 'ohp', [(45, 8)]), (12, 'bench', [(75, 8)])]
    byd = {}
    for d, ex, sets in plan:
        s = byd.setdefault(days_ago(d), {})
        for i, (l, r) in enumerate(sets): s['%s_%d' % (ex, i + 1)] = work_set(ex, i + 1, r, l)
    for d, sets in byd.items(): seed_session(be, d, sets, None, split='Push')

with browse() as pw:
    for width in (390, 1280):
        be = Backend(); seed(be)
        def s1(page):
            on_train(page, '#v-train'); page.click('#tab-progress')
            page.wait_for_selector('#plist .prow', timeout=8000)
            prog_tab(page, 'days'); page.wait_for_selector('.p-tile')
            tiles = [t.replace('\n', ' ') for t in page.locator('.p-tile').all_text_contents()]
            check('%d: three tiles' % width, len(tiles) == 3, tiles)
            check('%d: 4 sessions, 10 working sets, 3 lifts' % width, tiles[0].startswith('4') and tiles[1].startswith('10') and tiles[2].startswith('3'), tiles)
            prog_tab(page, 'lifts')
            rows = {r.locator('.p-name').text_content().replace('PR', '').strip().upper(): r for r in page.locator('#plist .prow').all()}
            bench, ohp, pull = rows.get('BENCH PRESS'), rows.get('OVERHEAD PRESS'), rows.get('PULL-UP')
            check('%d: all three lifts are listed' % width, bench is not None and ohp is not None and pull is not None, list(rows))
            check('%d: bench: the latest session is its best estimate, so PR' % width, bench.locator('.p-pr').count() == 1)
            check('%d: overhead press went down, no PR' % width, ohp.locator('.p-pr').count() == 0)
            check('%d: a single session is no record' % width, pull.locator('.p-pr').count() == 0)
            # the first sentence counts the lifts that went up over the period: bench, the best of the first two workouts (77.5) against the best of the last two (82.5)
            check('%d: the page opens with how many lifts went up' % width, page.inner_text('#p-say').lower() == '1 lift is up', page.inner_text('#p-say'))
            # the three tabs: the sentence takes the same room whether it is one line or two, and a tab shows only its own parts
            HEAD = "() => { const s = document.querySelector('#p-say'), r = s.getBoundingClientRect(), g = document.createRange(); g.selectNodeContents(s); const t = g.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.height), Math.round(t.height), Math.round(t.top + t.height / 2 - r.top - r.height / 2)]; }"
            STRAY = "(k) => [...document.querySelectorAll('.prog-wrap [data-pt]')].filter((e) => !e.dataset.pt.split(' ').includes(k) && e.getClientRects().length).map((e) => e.id)"
            heads = {}
            for k in ('lifts', 'body', 'days'):
                prog_tab(page, k); heads[k] = page.evaluate(HEAD); check('%d: %s shows nothing of the other two tabs' % (width, k), page.evaluate(STRAY, k) == [], page.evaluate(STRAY, k))
            check('%d: the header is as high on every tab, with one line in the middle' % width, len({tuple(h[:2]) for h in heads.values()}) == 1 and all(abs(h[3]) <= 1 for h in heads.values()), heads)
            if width < 500: check('%d: also when one of them takes two lines' % width, heads['days'][2] > heads['lifts'][2], heads)
            prog_tab(page, 'lifts')
            check('%d: every lift says how much it changed' % width, bench.locator('.p-ch').inner_text() == '+5 kg' and ohp.locator('.p-ch').inner_text() == '−5 kg' and pull.locator('.p-ch').inner_text() == '', (bench.locator('.p-ch').inner_text(), ohp.locator('.p-ch').inner_text()))
            check('%d: and in words for a screen reader' % width, 'better, +5 kg over 4 workouts' in bench.locator('.sr-only').text_content(), bench.locator('.sr-only').text_content())
            bench.click(); page.wait_for_selector('.figs')
            figs = page.inner_text('.figs').replace('\n', ' ')
            check('%d: a tap opens the lift: best set, estimate, workouts' % width, '82.5 kg, best × 5' in figs and '96 kg, 1 rep est.' in figs and '4 workouts' in figs, figs)
            check('%d: the bar at the top has its name and the way back' % width, page.inner_text('#menu-cur').lower() == 'bench press' and vis(page, '#nav-back'))
            check('%d: the last times, newest first' % width, page.locator('#p-last .gorow:has(.gr-v)').count() == 4 and '82.5 kg × 5, 80 kg × 6' in page.locator('#p-last .gorow').first.inner_text(), page.locator('#p-last .gorow').first.inner_text())
            page.click('#nav-back'); page.wait_for_selector('#plist .prow')
            page.locator('#plist .prow', has_text='Pull-up').click(); page.wait_for_selector('.figs')
            check('%d: no estimate on a bodyweight lift' % width, '10 reps, best' in page.inner_text('.figs').replace('\n', ' ') and 'est.' not in page.inner_text('.figs'), page.inner_text('.figs'))
            page.go_back(); check('%d: Back goes to the list' % width, until(lambda: vis(page, '#plist') and not vis(page, '.figs')))
        errs = session(pw, be, ALICE, s1, width=width); check('no page errors (%d)' % width, not errs, errs)
    # one count on the page: two workouts on one day are two, a run is one, and the tile, the first line and the list agree
    def counts(page):
        page.click('#tab-progress'); prog_tab(page, 'days'); page.wait_for_selector('#p-wk .slab')
        return page.inner_text('#p-say').lower(), [t.replace('\n', ' ') for t in page.locator('.p-tile').all_text_contents()] if vis(page, '#p-tiles') else [], page.locator('#p-wk .slab').count(), page.inner_text('#take') if vis(page, '#take') else ''
    def two_a_day(be, strength=(1, 1, 3), run=2):
        seed_root(be); seed_exercise(be, 'bench', 'Bench press'); seed_exercise(be, 'run', 'Outdoor run', 'Cardio', 'min', category='cardio')
        for i, d in enumerate(strength):
            seed_doc(be, 'yc/sessions/%s%s' % (days_ago(d), '_b' * i), {'date': days_ago(d), 'template': None, 'split': 'Push', 'sets': {'bench_1': work_set('bench', 1), 'bench_2': work_set('bench', 2)}})
        seed_doc(be, 'yc/sessions/' + days_ago(run) + '_r', {'date': days_ago(run), 'template': None, 'split': 'Run', 'sets': {'run_1': {'ex': 'run', 'n': 1, 'kind': 'work', 'minutes': 30, 'done': True, 'at': 1}}})
    be = Backend(); two_a_day(be)
    def four(page):
        say, tiles, rows, take = counts(page)
        check('4 workouts everywhere, on 3 days', say == '4 workouts in the past month' and tiles[0] == '4Workouts' and tiles[1].startswith('6') and rows == 4 and not take, (say, tiles, rows, take))
    session_ok(pw, be, four, 'one count', width=390)
    be = Backend(); two_a_day(be, strength=(60, 64))
    def only_run(page):
        say, tiles, rows, take = counts(page)
        check('only a run this month: 1 workout, and not "No workouts"', say == '1 workout in the past month' and rows == 1 and 'No workouts' not in take and tiles[0] == '1Workouts', (say, tiles, rows, take))
        check('no empty day grid under it', not vis(page, '#p-days-sec'))
    session_ok(pw, be, only_run, 'only a run', width=390)
    be = Backend(); two_a_day(be, strength=(60, 64), run=62)
    def nothing(page):
        page.click('#tab-progress'); prog_tab(page, 'days'); page.wait_for_timeout(300)
        check('nothing this month still says so', 'No workouts in the past month. Pick a longer period.' in page.inner_text('#take') and not vis(page, '#p-tiles'), page.inner_text('#take'))
    session_ok(pw, be, nothing, 'nothing this month', width=390)
    no_outside_requests()
done()
