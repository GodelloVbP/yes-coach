"""Today's finished workout lives in one place on Train: the Today card with its four buttons (two by two in the old look; in the new one Look
back or correct on the poster and the rest under what was done). In the old look the week panel below does not repeat it for today; the week
still has Look back or correct and Delete for an earlier day."""
import re
from harness import *

TD = datetime.date.today()
GRANT = [{'client': {'id': 'c-claude', 'name': 'Claude', 'uri': 'https://claude.ai'}, 'scopes': ['openid'], 'granted_at': now()}]

def seed(be, yesterday=False):
    seed_root(be)
    seed_exercise(be, 'sq', 'Squat', 'Legs')
    seed_template(be, 'legs', 'Legs B', [item('sq', 1, 3, '8', target_at='2026-10-01')], kind='Legs', focus='')
    for d in [TODAY] + ([days_ago(1)] if yesterday else []):
        seed_session(be, d, {'sq_%d' % i: work_set('sq', i, 8, 60, order=1) for i in (1, 2, 3)}, 'legs', split='Legs', label='Legs B', finished_at=1)

BOX = "(sel) => { const r = document.querySelector(sel).getBoundingClientRect(); return { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width) }; }"

with browse() as pw:
    # with Claude connected: four buttons, two by two
    be = Backend(); be.grants = GRANT; seed(be, yesterday=TD.weekday() > 0)
    def s1(page):
        page.set_viewport_size({'width': 390, 'height': 844})
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        until(lambda: page.is_visible('#btn-claude-day'))
        head = page.text_content('#today-card .t-head')
        if LOOK2: check('the card says which workout, and that it is done', head == 'Legs B done', head)
        else: check('the card says which workout, with a tick and no "Done:"', '✓' in head and 'Legs B' in head and 'Done' not in head, head)
        check('it still says how many sets', '3 sets logged' in page.text_content('#today-card'))
        ids = ['#btn-look', '#btn-claude-day', '#btn-swap', '#btn-delete-day']
        b = {i: page.evaluate(BOX, i) for i in ids}
        if LOOK2:
            check('Look back or correct is on the poster, the other three under what was done', page.locator('#today-card button').count() == 1 and page.locator('#today-more .acts button').count() == 3 and page.evaluate("document.querySelector('#today-more .lifts').getBoundingClientRect().top") > b['#btn-look']['y'], b)
            check('the exercises say what was done: sets, reps and the weight', page.locator('#today-more .lift').all_text_contents() == ['Squat3 × 860 kg'], page.locator('#today-more .lift').all_text_contents())
            check('all four are in view and none runs off the side', all(v['x'] >= 0 and v['x'] + v['w'] <= 390 and v['y'] < 780 for v in b.values()), b)
        else:
            check('Look back or correct and Send to Claude share the first row', b['#btn-look']['y'] == b['#btn-claude-day']['y'] and b['#btn-look']['x'] < b['#btn-claude-day']['x'], b)
            check('Train another workout and Delete workout share the second row', b['#btn-swap']['y'] == b['#btn-delete-day']['y'] and b['#btn-swap']['x'] < b['#btn-delete-day']['x'] and b['#btn-swap']['y'] > b['#btn-look']['y'], b)
            check('all four are the same width: a 2 by 2 grid', len({v['w'] for v in b.values()}) == 1 or max(v['w'] for v in b.values()) - min(v['w'] for v in b.values()) <= 2, b)
        check('the labels', [page.inner_text(i).strip().lower() for i in ids] == ['look back or correct', 'send to claude', 'train another workout', 'delete workout'], [page.inner_text(i) for i in ids])
        # the week panel does not say it again (in the new look the week is on another page)
        if not LOOK2:
            sheet = page.inner_text('#wk-sheet')
            check('the panel for today points to the card and repeats nothing', 'card at the top' in sheet and 'sets logged' not in sheet and page.locator('#wk-sheet .wk-del').count() == 0 and page.locator('#wk-sheet .wk-open').count() == 0, sheet)
        # the buttons work
        page.click('#btn-swap')
        check('Train another workout opens its list', until(lambda: page.locator('.sheet .slab' if LOOK2 else '#today-card .swap').first.is_visible()))
        page.click('.sheet .icon-b' if LOOK2 else '#btn-swap')
        page.click('#btn-delete-day')
        check('Delete workout asks first', until(lambda: page.locator('#delete-day-go').is_visible()))
        page.keyboard.press('Escape')
        page.evaluate("() => { const e = document.querySelector('#delete-day-go'); const d = e && e.closest('[role=alertdialog], .ydlg, .confirm'); const k = d && d.querySelector('.confirm-keep, button:not(#delete-day-go)'); if (k) k.click(); }"); page.wait_for_timeout(300)
        page.click('#btn-look')
        check('Look back or correct opens the workout', until(lambda: page.is_visible('#sb-day')))
        if TD.weekday() > 0:
            page.click('#sb-back'); page.wait_for_selector('#today-card .t-head')
            on_week(page); day_open(page, days_ago(1))
            check('an earlier day in the week still has Look back or correct and Delete', until(lambda: page.locator('#wk-sheet .wk-open').count() == 1 and page.locator('#wk-sheet .wk-del').count() == 1), page.inner_text('#wk-sheet'))
    session_ok(pw, be, s1, width=390)

    # without Claude: three buttons, the last one across
    be = Backend(); seed(be)
    def s2(page):
        page.set_viewport_size({'width': 390, 'height': 844})
        page.wait_for_selector('#today-card .t-head', timeout=8000); page.wait_for_timeout(500)
        check('no Claude button without a connected app', page.locator('#btn-claude-day').count() == 0)
        a, d = page.evaluate(BOX, '#btn-look'), page.evaluate(BOX, '#btn-delete-day')
        if LOOK2: check('two buttons under what was done, and both are there', page.locator('#today-more .acts button:visible').count() == 2 and d['y'] > a['y'] and d['x'] + d['w'] <= 390, (a, d))
        else: check('three buttons: the odd one takes the whole row', d['w'] > a['w'] * 1.8 and d['y'] > a['y'], (a, d))
        # a second workout of today that was started and has nothing ticked can be gone on with
        page.click('#btn-swap'); page.click('#swap-custom'); page.click('#custom-go'); page.wait_for_selector('#sb-back', state='visible'); page.click('#sb-back')
        go = page.locator('#today-more [aria-label^="Continue"]' if LOOK2 else '#wk-sheet .wk-open', has_text='Continue')
        check('a second workout of today that was only started is on Train too', until(lambda: go.count() == 1))
        go.click()
        check('and Continue opens it', until(lambda: page.is_visible('#sb-day') and page.inner_text('#sb-day').lower() == 'custom workout'), page.inner_text('#sb-day'))
    session_ok(pw, be, s2, 'no Claude', width=390)

    # Dutch: the short sentences around the name of a workout are translated too, and so is a name from the app itself (Legs B)
    if LOOK2:
        be = Backend(); seed(be); root_data(be)['schedule'] = {'enabled': True, 'mode': 'fixed', 'week': {'Thu': 'legs'}}
        NEXT = days_ago(TD.weekday() - 7)  # Monday next week: nothing on it
        def s3(page):
            page.wait_for_selector('#today-card .t-head', timeout=8000)
            check('Dutch: the card says it is done', until(lambda: page.text_content('#today-card .t-head') == 'Benen B klaar'), page.text_content('#today-card .t-head'))
            on_week(page); page.click('#wk-next'); day_add(page, NEXT, 'Benen B')
            check('Dutch: the message says which day it is on', until(lambda: page.inner_text('#toast-text').startswith('Benen B staat op ma ')), page.inner_text('#toast-text'))
            check('Dutch: the plan check says how many problems', re.match(r'\d+ problemen$', page.inner_text('#pl-check .gr-v')) is not None, page.inner_text('#pl-check'))
        session_ok(pw, be, s3, 'Dutch', width=390, lang='nl', config={'planCheckOnly': ['alice@example.com']})
done()
