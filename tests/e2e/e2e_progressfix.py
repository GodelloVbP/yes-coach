"""Progress: one message and one next step (Build my plan, Start training) and nothing else before the first session, one scrollable row of body parts, the period is remembered and named in the change, the best set is a number, sets per muscle, German weekday initials."""
from harness import *
DETAIL = '#v-progress'  # the trends of a lift stand under it

def seed(be, sessions=True):
    seed_root(be)
    for ex, nm, g, u in (('bench', 'Bench press', 'Chest', 'kg'), ('ohp', 'Overhead press', 'Shoulders', 'kg'), ('row', 'Barbell row', 'Back', 'kg'), ('sq', 'Squat', 'Legs', 'kg'), ('curl', 'Biceps curl', 'Arms', 'kg')):
        seed_exercise(be, ex, nm, g, u)
    if not sessions: return
    plan = [(1, 'bench', [(82.5, 5), (80, 6)]), (1, 'ohp', [(40, 8)]), (4, 'bench', [(80, 6), (77.5, 6)]), (4, 'row', [(60, 8), (60, 8)]),
            (8, 'bench', [(77.5, 6)]), (8, 'sq', [(100, 5)]), (12, 'bench', [(75, 8)]), (12, 'curl', [(20, 10)])]
    byd = {}
    for d, ex, sets in plan:
        s = byd.setdefault(days_ago(d), {})
        for i, (l, r) in enumerate(sets): s['%s_%d' % (ex, i + 1)] = work_set(ex, i + 1, r, l)
    # a warm-up set that must not count
    byd[days_ago(1)]['bench_w'] = work_set('bench', 9, 10, 20, kind='warmup')
    for d, sets in byd.items(): seed_session(be, d, sets, template=None, split='Push')

with browse() as pw:
    # ---- P-01: before the first session
    be = Backend(); seed(be, sessions=False)
    def empty(page):
        page.click('#tab-progress'); page.wait_for_function("(document.querySelector('#take').textContent + (document.querySelector('#p-say') || {}).textContent).includes('Nothing logged yet')", timeout=8000)
        check('no sessions: the one message', (page.inner_text('#p-say').lower() == 'nothing logged yet' and 'first ticked set' in page.inner_text('#take')), page.inner_text('#take'))
        check('and no filters, lifts, volume or muscle block', not any(vis(page, s) for s in ('#ptabs', '#prange', '#p-grid', '#plist', '#weekly', '#p-mus-sec', '#p-tiles')), [s for s in ('#ptabs', '#prange', '#p-grid', '#plist', '#weekly', '#p-mus-sec') if vis(page, s)])
        nxt = page.inner_text('#p-next').lower() if vis(page, '#p-next') else ''
        check('no plan yet: the one next step is Build my plan', nxt == 'build my plan', nxt)
        page.click('#p-next')
        check('and it opens the plan questions', until(lambda: page.is_visible('#wiz')))
    session_ok(pw, be, empty, 'empty', width=390)

    # ---- P-01b: a plan with a training day, nothing logged yet: the next step is Start training
    be = Backend(); seed(be, sessions=False)
    seed_template(be, 'push', 'Push day', [item('bench', 1, 3, '8')], weekday=WEEKDAY)
    def planned(page):
        page.click('#tab-progress'); page.wait_for_function("(document.querySelector('#take').textContent + (document.querySelector('#p-say') || {}).textContent).includes('Nothing logged yet')", timeout=8000)
        nxt = page.inner_text('#p-next').lower() if vis(page, '#p-next') else ''
        check('a plan, no workout: the next step is Start training', nxt == 'start training', nxt)
        page.click('#p-next')
        check('Start training opens Train', until(lambda: page.is_visible('#v-train'), 8))
    session_ok(pw, be, planned, 'planned', width=390)

    # ---- P-02 .. P-06, sets per muscle
    be = Backend(); seed(be)
    def full(page):
        page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
        check('with workouts logged, no next-step button', not vis(page, '#p-start'))
        tabs = page.locator('#ptabs .seg-b')
        tops = page.evaluate("[...document.querySelectorAll('#ptabs .seg-b')].map((b) => b.offsetTop)")
        check('body parts are one row of chips', tabs.count() >= 5 and len(set(tops)) == 1, tops)
        check('one chip is chosen, radio style', page.locator('#ptabs [aria-checked="true"]').count() == 1 and page.get_attribute('#ptabs', 'role') == 'radiogroup')
        check('nothing scrolls sideways on the page', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        # P-03: the period in the change, and remembered
        ch = page.locator('#plist .prow').first.locator('.p-ch')
        check('the change says which period it is over', ch.inner_text() == '+5 kg' or 'in 1M' in ch.inner_text(), ch.inner_text())
        page.locator('#prange .seg-b', has_text='3M').click()
        check('3M is chosen', page.get_attribute('#prange .seg-b:has-text("3M")', 'aria-checked') == 'true')
        check('and stored on this device', page.evaluate("localStorage.getItem('yc-prog-range')") == '91')
        page.reload(); page.wait_for_selector('#tab-progress'); page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
        check('it is still 3M after a reload', page.get_attribute('#prange .seg-b:has-text("3M")', 'aria-checked') == 'true')
        # P-05
        page.locator('#plist .prow', has_text='Bench press').click()
        det = page.locator(DETAIL)
        check('the best set is a stat', until(lambda: det.locator('.figs').count() == 1) and 'kg' in det.locator('.figs').inner_text(), det.inner_text())
        check('no sentence about the best set or the dashed line', 'Best in this period' not in det.inner_text() and 'dashed line' not in det.inner_text(), det.inner_text())
        check('a new trend waits behind a tap', not page.locator(DETAIL + ' .p-more:has-text("trend") button').last.is_visible())
        page.locator(DETAIL + ' .p-more > summary', has_text='Trend options').click()
        check('and starts from there', until(lambda: page.locator(DETAIL + ' .p-more:has-text("trend") button').last.is_visible()) and 'start a new trend' in page.locator(DETAIL + ' .p-more', has_text='Trend options').inner_text().lower())
        page.click('#nav-back'); page.wait_for_selector('#plist .prow')
        # P-06
        check('the volume note no longer says where workouts are listed', 'listed below' not in page.text_content('#weekly-note'), page.text_content('#weekly-note'))
        # sets per muscle: warm-ups left out, a helping muscle counts half
        check('the sets per muscle block is there', vis(page, '#p-mus-sec'))
        vals = {tr.locator('th').inner_text().strip(): float(tr.locator('b').inner_text()) for tr in page.locator('#p-mus tbody tr').all()}
        check('chest, back and quads are counted', all(k in vals for k in ('Chest', 'Back', 'Quads')), vals)
        # 3M: 91 days, first session 12 days ago: 12.. days = 1.7 weeks. Chest: bench work sets 2+2+1+1 = 6 (the warm-up is left out) + nothing else main
        weeks = max(1, 12 / 7)
        check('bench counts 1 for chest, warm-ups excluded', abs(vals['Chest'] - round(6 / weeks, 1)) <= 0.1, vals)
    session_ok(pw, be, full, 'full', width=360)

    # ---- assistance: less help is better, so an easy first set with a lot of help says nothing about the best one
    be = Backend(); seed_root(be); seed_exercise(be, 'apu', 'Assisted pull-up', 'Back', 'assist')
    for d, sets in ((12, [(40, 12), (30, 5), (30, 5)]), (8, [(40, 12), (30, 6), (30, 6)]), (4, [(40, 12), (30, 7), (30, 8)]), (1, [(40, 12), (30, 8), (30, 7)])):
        seed_session(be, days_ago(d), {'apu_%d' % (i + 1): work_set('apu', i + 1, r, l, unit='assist') for i, (l, r) in enumerate(sets)}, template=None, split='Pull')
    def helped(page):
        page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
        row = page.locator('#plist .prow').first
        check('5 to 8 reps with the same help is up', row.locator('.p-ch').inner_text() == '+2 reps' and page.inner_text('#p-say').lower() == '1 lift is up', (row.inner_text(), page.inner_text('#p-say')))
        row.click(); page.wait_for_selector('.figs')
        figs = page.inner_text('.figs').replace('\n', ' ')
        check('the best is the set with the least help, with its own reps', '30 kg assist, best × 8' in figs, figs)
    session_ok(pw, be, helped, 'assistance', width=390)

    # ---- P-04: German
    be = Backend(); seed(be)
    def german(page):
        page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000); page.wait_for_timeout(500)
        prog_tab(page, 'days'); page.wait_for_selector('#weekly .legend')
        heads = page.evaluate("[...document.querySelectorAll('#p-days svg text')].map((t) => t.textContent).slice(0, 7)")
        check('weekday initials are German', heads == ['M', 'D', 'M', 'D', 'F', 'S', 'S'], heads)
        tops = page.evaluate("[...document.querySelectorAll('#ptabs .seg-b')].map((b) => b.offsetTop)")
        check('German body parts are still one row at 360 px', len(set(tops)) == 1, tops)
        check('and the page does not scroll sideways', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        leg = page.inner_text('#weekly .legend')
        check('the legend names the body parts in German', 'Rücken' in leg and 'Brust' in leg and 'Back' not in leg, leg)
        check('with two different letters for Brust and Beine', 'Br Brust' in leg.replace('\n', ' ') or 'Br\xa0Brust' in leg, leg)
    session_ok(pw, be, german, 'German', width=360, lang='de')
    no_outside_requests()
done()
