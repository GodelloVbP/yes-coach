"""Today's finished workout lives in one place: the Today card, with its four buttons two by two. The week panel below does not repeat it for
today, but still has Look back or correct and Delete for an earlier day."""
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
        check('the card says which workout, with a tick and no "Done:"', '✓' in head and 'Legs B' in head and 'Done' not in head, head)
        check('it still says how many sets', '3 sets logged' in page.text_content('#today-card'))
        ids = ['#btn-look', '#btn-claude-day', '#btn-swap', '#btn-delete-day']
        b = {i: page.evaluate(BOX, '#today-card ' + i) for i in ids}
        check('Look back or correct and Send to Claude share the first row', b['#btn-look']['y'] == b['#btn-claude-day']['y'] and b['#btn-look']['x'] < b['#btn-claude-day']['x'], b)
        check('Train another workout and Delete workout share the second row', b['#btn-swap']['y'] == b['#btn-delete-day']['y'] and b['#btn-swap']['x'] < b['#btn-delete-day']['x'] and b['#btn-swap']['y'] > b['#btn-look']['y'], b)
        check('all four are the same width: a 2 by 2 grid', len({v['w'] for v in b.values()}) == 1 or max(v['w'] for v in b.values()) - min(v['w'] for v in b.values()) <= 2, b)
        check('the labels', [page.inner_text('#today-card ' + i).strip().lower() for i in ids] == ['look back or correct', 'send to claude', 'train another workout', 'delete workout'], [page.inner_text('#today-card ' + i) for i in ids])
        # the week panel does not say it again
        sheet = page.inner_text('#wk-sheet')
        check('the panel for today points to the card and repeats nothing', 'card at the top' in sheet and 'sets logged' not in sheet and page.locator('#wk-sheet .wk-del').count() == 0 and page.locator('#wk-sheet .wk-open').count() == 0, sheet)
        # the buttons work
        page.click('#today-card #btn-swap')
        check('Train another workout opens its list under the buttons', until(lambda: page.locator('#today-card .swap').is_visible()))
        page.click('#today-card #btn-swap')
        page.click('#today-card #btn-delete-day')
        check('Delete workout asks first', until(lambda: page.locator('#delete-day-go').is_visible()))
        page.keyboard.press('Escape')
        page.evaluate("() => { const e = document.querySelector('#delete-day-go'); const d = e && e.closest('[role=alertdialog], .ydlg, .confirm'); const k = d && d.querySelector('.confirm-keep, button:not(#delete-day-go)'); if (k) k.click(); }"); page.wait_for_timeout(300)
        page.click('#today-card #btn-look')
        check('Look back or correct opens the workout', until(lambda: page.is_visible('#sb-day')))
        if TD.weekday() > 0:
            page.click('#sb-back'); page.wait_for_selector('#today-card .t-head')
            page.click('#wk-rows .wk-blk >> nth=%d' % (TD.weekday() - 1))
            check('an earlier day in the week still has Look back or correct and Delete', until(lambda: page.locator('#wk-sheet .wk-open').count() == 1 and page.locator('#wk-sheet .wk-del').count() == 1), page.inner_text('#wk-sheet'))
    session_ok(pw, be, s1, width=390)

    # without Claude: three buttons, the last one across
    be = Backend(); seed(be)
    def s2(page):
        page.set_viewport_size({'width': 390, 'height': 844})
        page.wait_for_selector('#today-card .t-head', timeout=8000); page.wait_for_timeout(500)
        check('no Claude button without a connected app', page.locator('#btn-claude-day').count() == 0)
        a, d = page.evaluate(BOX, '#today-card #btn-look'), page.evaluate(BOX, '#today-card #btn-delete-day')
        check('three buttons: the odd one takes the whole row', d['w'] > a['w'] * 1.8 and d['y'] > a['y'], (a, d))
    session_ok(pw, be, s2, 'no Claude', width=390)
done()
