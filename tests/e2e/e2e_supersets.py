"""Supersets: the plan editor toggle, the chip on the card, no rest inside a round, rest after it."""
from harness import *

def seed(be, group=None):
    seed_root(be)
    for k, n, g in (('bench', 'Bench press', 'Chest'), ('row', 'Row', 'Back'), ('squat', 'Squat', 'Legs')):
        seed_exercise(be, k, n, g)
    items = [item(k, i + 1, 2, **({'group': group} if group and i < 2 else {})) for i, k in enumerate(('bench', 'row', 'squat'))]
    seed_template(be, 'push', 'Push day', items, weekday=WEEKDAY)

def open_more(page, i):
    # the checkbox lives in the exercise's "more" details; open the exercise, then the details
    page.wait_for_selector('#ed-ss-%d' % i, state='attached')
    page.evaluate("i => { const d = document.getElementById('ed-ss-' + i).closest('details'); if (d) d.open = true; }", i)

def plan(be):
    return doc(be, 'yc/templates/push')

def start_day(page):
    start_workout(page, button='text=Start Push day')

rest_shown = lambda page: page.get_attribute('#restbar', 'hidden') is None
with browse() as pw:
    # ---- 1. the plan editor
    be = Backend(); seed(be)
    def s1(page):
        page.goto(BASE); page.wait_for_selector('text=Start Push day', timeout=8000)
        page.click('#tab-plan'); page.wait_for_selector('#v-plan', state='visible')
        page.click('text=Edit day'); page.wait_for_selector('.pw-tap', timeout=6000)
        page.locator('.pw-tap').nth(0).click()
        open_more(page, 0)
        check('the first exercise offers a superset with the next', not page.locator('#ed-ss-0').is_disabled())
        page.locator('.pw-tap').nth(2).click()
        open_more(page, 2)
        check('the last exercise has nothing to pair with', page.locator('#ed-ss-2').is_disabled())
        page.locator('.pw-tap').nth(0).click()
        open_more(page, 0)
        page.locator('#ed-ss-0').check()
        check('ticking pairs the two and saves', until(lambda: plan(be)['items'][0].get('group') and plan(be)['items'][0].get('group') == plan(be)['items'][1].get('group') and not plan(be)['items'][2].get('group')), plan(be)['items'])
        check('the list says superset', 'superset' in page.locator('.pw-idesc').nth(0).text_content() and 'superset' in page.locator('.pw-idesc').nth(1).text_content() and 'superset' not in page.locator('.pw-idesc').nth(2).text_content())
        page.locator('.pw-tap').nth(1).click()
        open_more(page, 1)
        page.locator('#ed-ss-1').check()
        g = lambda: [i.get('group') for i in plan(be)['items']]
        check('chaining the second to the third makes one group of three', until(lambda: g()[0] and g()[0] == g()[1] == g()[2]), g())
        page.locator('#ed-ss-1').uncheck()
        check('splitting leaves a lone exercise without a group', until(lambda: g()[0] and g()[0] == g()[1] and not g()[2]), g())
        page.locator('.pw-tap').nth(0).click()
        open_more(page, 0)
        page.locator('#ed-ss-0').uncheck()
        check('splitting the last pair clears the group', until(lambda: not any(g())), g())
    session_ok(pw, be, s1, 'editor', width=1000)

    # ---- 2. logging on a phone: bench and row are a superset, squat is not
    be = Backend(); seed(be, 's1')
    def s2(page):
        start_day(page)
        check('bench shows the superset chip', 'Superset with Row' in page.locator('.chip.ss').first.text_content(), page.locator('.chip.ss').count())
        check('only the two paired exercises have it', page.locator('.chip.ss').count() == 2, page.locator('.chip.ss').count())
        tick(page, 'bench_1')
        check('ticking bench set 1 jumps to the row', until(lambda: page.locator('#f-row_1-load').is_visible()))
        page.wait_for_timeout(300)
        check('no rest inside the round', not rest_shown(page))
        tick(page, 'row_1')
        check('the rest starts after the last exercise of the round', until(lambda: rest_shown(page)), page.inner_html('#restbar')[:120])
        check('then it goes back to bench for set 2', until(lambda: page.locator('#f-bench_2-load').is_visible()))
    session_ok(pw, be, s2, 'phone', width=390)

    # ---- 3. the same on a wide screen
    be = Backend(); seed(be, 's1')
    def s3(page):
        start_day(page)
        tick(page, 'bench_1')
        check('desktop: jumps to the row', until(lambda: page.locator('#f-row_1-load').is_visible()))
        check('desktop: no rest inside the round', not rest_shown(page))
        tick(page, 'row_1')
        check('desktop: rest after the round', until(lambda: rest_shown(page)))
    session_ok(pw, be, s3, 'desktop', width=1280)

    no_outside_requests()
done()
