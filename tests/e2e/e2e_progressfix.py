"""Progress: one message and nothing else before the first session, one scrollable row of body parts, the period is remembered and named in the change, the best set is a number, sets per muscle, German weekday initials."""
import datetime
from playwright.sync_api import sync_playwright
from harness import *
from harness import EXTERNAL

D = lambda n: (datetime.date.today() - datetime.timedelta(days=n)).isoformat()

def seed(be, sessions=True):
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True}})
    for ex, nm, g, u in (('bench', 'Bench press', 'Chest', 'kg'), ('ohp', 'Overhead press', 'Shoulders', 'kg'), ('row', 'Barbell row', 'Back', 'kg'), ('sq', 'Squat', 'Legs', 'kg'), ('curl', 'Biceps curl', 'Arms', 'kg')):
        be.docs.append({'path': 'yc/exercises/' + ex, 'data': {'name': nm, 'group': g, 'category': 'strength', 'unit': u, 'better': 'higher'}})
    if not sessions: return
    plan = [(1, 'bench', [(82.5, 5), (80, 6)]), (1, 'ohp', [(40, 8)]), (4, 'bench', [(80, 6), (77.5, 6)]), (4, 'row', [(60, 8), (60, 8)]),
            (8, 'bench', [(77.5, 6)]), (8, 'sq', [(100, 5)]), (12, 'bench', [(75, 8)]), (12, 'curl', [(20, 10)])]
    byd = {}
    for d, ex, sets in plan:
        s = byd.setdefault(D(d), {})
        for i, (l, r) in enumerate(sets): s['%s_%d' % (ex, i + 1)] = {'ex': ex, 'n': i + 1, 'kind': 'work', 'reps': r, 'load': l, 'done': True, 'at': i + 1}
    # a warm-up set that must not count
    byd[D(1)]['bench_w'] = {'ex': 'bench', 'n': 9, 'kind': 'warmup', 'reps': 10, 'load': 20, 'done': True, 'at': 9}
    for d, sets in byd.items(): be.docs.append({'path': 'yc/sessions/' + d, 'data': {'date': d, 'template': None, 'sets': sets, 'split': 'Push'}})

server = serve()
try:
    with sync_playwright() as pw:
        # ---- P-01: before the first session
        be = Backend(); seed(be, sessions=False)
        def empty(page):
            page.click('#tab-progress'); page.wait_for_function("document.querySelector('#take').textContent.includes('Nothing logged yet')", timeout=8000)
            check('no sessions: the one message', page.inner_text('#take').startswith('Nothing logged yet.'), page.inner_text('#take'))
            check('and no filters, lifts, volume or muscle block', not any(vis(page, s) for s in ('#ptabs', '#prange', '#p-grid', '#plist', '#weekly', '#p-mus-sec', '#p-tiles')), [s for s in ('#ptabs', '#prange', '#p-grid', '#plist', '#weekly', '#p-mus-sec') if vis(page, s)])
        errs = session(pw, be, ALICE, empty, width=390); check('no page errors (empty)', not errs, errs)

        # ---- P-02 .. P-06, sets per muscle
        be = Backend(); seed(be)
        def full(page):
            page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
            tabs = page.locator('#ptabs .seg-b')
            tops = page.evaluate("[...document.querySelectorAll('#ptabs .seg-b')].map((b) => b.offsetTop)")
            check('body parts are one row of chips', tabs.count() >= 5 and len(set(tops)) == 1, tops)
            check('one chip is chosen, radio style', page.locator('#ptabs [aria-checked="true"]').count() == 1 and page.get_attribute('#ptabs', 'role') == 'radiogroup')
            check('nothing scrolls sideways on the page', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            # P-03: the period in the change, and remembered
            ch = page.locator('#plist .prow').first.locator('.p-ch')
            check('the change says which period it is over', 'in 1M' in ch.inner_text(), ch.inner_text())
            page.locator('#prange .seg-b', has_text='3M').click()
            check('3M is chosen', page.get_attribute('#prange .seg-b:has-text("3M")', 'aria-checked') == 'true')
            check('and stored on this device', page.evaluate("localStorage.getItem('yc-prog-range')") == '91')
            page.reload(); page.wait_for_selector('#tab-progress'); page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
            check('it is still 3M after a reload', page.get_attribute('#prange .seg-b:has-text("3M")', 'aria-checked') == 'true' and 'in 3M' in page.locator('#plist .prow').first.locator('.p-ch').inner_text())
            # P-05
            page.locator('#plist .prow', has_text='Bench press').click()
            det = page.locator('#plist .p-detail')
            check('the best set is a stat', until(lambda: det.locator('.p-best .p-st b').count() == 1) and 'kg' in det.locator('.p-best b').inner_text(), det.inner_text())
            check('no sentence about the best set or the dashed line', 'Best in this period' not in det.inner_text() and 'dashed line' not in det.inner_text(), det.inner_text())
            check('a new trend waits behind a tap', not vis(page, '#plist .p-detail .p-more button'))
            page.click('#plist .p-detail .p-more > summary')
            check('and starts from there', until(lambda: vis(page, '#plist .p-detail .p-more button')) and 'start a new trend' in page.inner_text('#plist .p-detail .p-more').lower())
            # P-06
            check('the volume note no longer says where workouts are listed', 'listed below' not in page.inner_text('#weekly-note'), page.inner_text('#weekly-note'))
            # sets per muscle: warm-ups left out, a helping muscle counts half
            check('the sets per muscle block is there', vis(page, '#p-mus-sec'))
            vals = {li.locator('span').first.inner_text(): float(li.locator('b').inner_text()) for li in page.locator('#p-mus li').all()}
            check('chest, back and quads are counted', all(k in vals for k in ('Chest', 'Back', 'Quads')), vals)
            # 3M: 91 days, first session 12 days ago: 12.. days = 1.7 weeks. Chest: bench work sets 2+2+1+1 = 6 (the warm-up is left out) + nothing else main
            weeks = max(1, 12 / 7)
            check('bench counts 1 for chest, warm-ups excluded', abs(vals['Chest'] - round(6 / weeks, 1)) <= 0.1, vals)
        errs = session(pw, be, ALICE, full, width=360); check('no page errors (full)', not errs, errs)

        # ---- P-04: German
        be = Backend(); seed(be)
        def german(page):
            page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000); page.wait_for_timeout(500)
            heads = page.evaluate("[...document.querySelectorAll('#p-days svg text')].map((t) => t.textContent).slice(0, 7)")
            check('weekday initials are German', heads == ['M', 'D', 'M', 'D', 'F', 'S', 'S'], heads)
            tops = page.evaluate("[...document.querySelectorAll('#ptabs .seg-b')].map((b) => b.offsetTop)")
            check('German body parts are still one row at 360 px', len(set(tops)) == 1, tops)
            check('and the page does not scroll sideways', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            leg = page.inner_text('#weekly .legend')
            check('the legend names the body parts in German', 'Rücken' in leg and 'Brust' in leg and 'Back' not in leg, leg)
            check('with two different letters for Brust and Beine', 'Br Brust' in leg.replace('\n', ' ') or 'Br\xa0Brust' in leg, leg)
        errs = session(pw, be, ALICE, german, width=360, lang='de'); check('no page errors (German)', not errs, errs)
        check('no outside requests', not EXTERNAL, EXTERNAL)
finally:
    server.terminate()
done()
