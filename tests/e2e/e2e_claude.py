"""A finished workout can be sent to Claude any time, the question after a workout can be switched off, and exercises explain themselves."""
from harness import *

def seed(be, settings=None, done=True):
    seed_root(be, settings=settings or {})
    seed_exercise(be, 'legext', 'Leg extension', 'Legs')
    seed_exercise(be, 'mine', 'My odd lift', 'Other')
    seed_template(be, 'legs', 'Legs', [item('legext', 1, 3, '10'), item('mine', 2, 3, '10')], kind='Legs', focus='', weekday=WEEKDAY)
    if done:
        seed_session(be, TODAY, {'legext_1': work_set('legext', 1, 10, 25, order=1, unit='kg:total')}, template='legs', split='Legs', label='Legs', finished_at=1)

GRANT = [{'client': {'id': 'c-claude', 'name': 'Claude', 'uri': 'https://claude.ai'}, 'scopes': ['openid'], 'granted_at': now()}]
CATCH = "window.__opened = []; if (!window.__oc) { window.__oc = HTMLAnchorElement.prototype.click; HTMLAnchorElement.prototype.click = function () { if (/claude\\.ai/.test(this.href)) { window.__opened.push(this.href); return; } return window.__oc.call(this); }; } 0"

with browse() as pw:
    # ---- 1. after the question was dismissed, Send to Claude is still on the Today card and on the day
    be = Backend(); be.grants = GRANT; seed(be)
    def s1(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        check('the card names the finished day, with a tick and no Done label', '✓' in page.text_content('#today-card .t-head') and 'Done' not in page.text_content('#today-card .t-head'), page.text_content('#today-card .t-head'))
        check('and offers Send to Claude', until(lambda: page.is_visible('#btn-claude-day')))
        page.evaluate(CATCH); page.click('#btn-claude-day'); page.wait_for_timeout(400)
        u = page.evaluate('window.__opened[0]') or ''
        check('it opens Claude with this workout', u.startswith('https://claude.ai/new?q=') and 'Legs' in urllib.parse.unquote(u) and TODAY in urllib.parse.unquote(u), u)
        q = urllib.parse.unquote(u.split('q=', 1)[1]) if 'q=' in u else ''
        check('the request says what to read, how to judge, how the weight moves and what to change', all(x in q for x in ('get_sessions', 'get_plan', 'get_exercise_history', 'get_notes', 'weight_step', 'save_training_day', 'answer_note', 'Do not add or remove logged sets')), q[:300])
        check('it is not asked in another language when the app is in English', 'Reply in' not in q and len(u) < 6000, len(u))
        check('the request names the session by its id and the plan day, so a renamed day cannot send Claude to the wrong one', ('session_id ' + TODAY) in q and 'plan day legs' in q and 'save_training_day for plan day legs' in q and 'take the one with session_id ' + TODAY in q, q[:400])
        check('and when something does not match, Claude says what it found instead of just stopping', 'do not just stop' in q and 'list the workouts you do find on that date' in q and 'renamed the day' in q, q)
        page.click('#wk-rows .wk-blk.is-today')
        check('today in the week does not repeat the card: no second button, just a pointer to it', until(lambda: 'card at the top' in page.inner_text('#wk-sheet')) and page.locator('#wk-sheet .cl-day').count() == 0, page.inner_text('#wk-sheet'))
    session_ok(pw, be, s1, 'button', width=390)

    # ---- 1a. an earlier day in the week still has the button in the week panel
    be = Backend(); be.grants = GRANT; seed(be)
    if datetime.date.today().weekday() > 0:  # yesterday is in this week
        y = days_ago(1)
        seed_session(be, y, {'legext_1': work_set('legext', 1, 10, 50, order=1)}, template='legs', split='Legs', label='Legs', finished_at=1)
        def s1a(page):
            page.wait_for_selector('#today-card .t-head', timeout=8000)
            page.click('#wk-rows .wk-blk >> nth=%d' % (datetime.date.today().weekday() - 1))
            check('yesterday in the week has Send to Claude, Look back or correct and Delete', until(lambda: page.locator('#wk-sheet .cl-day').count() == 1 and page.locator('#wk-sheet .wk-open').count() == 1 and page.locator('#wk-sheet .wk-del').count() == 1), page.inner_text('#wk-sheet'))
        session_ok(pw, be, s1a, 'earlier day', width=390)

    # ---- 1a2. a second workout the same day: its request names its own session, not the first one
    be = Backend(); be.grants = GRANT; seed(be)
    seed_template(be, 'arms', 'Arms', [item('mine', 1, 3, '10')], kind='Other', focus='', weekday=WEEKDAY)
    seed_doc(be, 'yc/sessions/' + TODAY + '~arms', {'date': TODAY, 'template': 'arms', 'sets': {'mine_1': work_set('mine', 1, 10, 20, order=1)}, 'split': 'Other', 'label': 'Arms', 'finished_at': 2})
    def s1a2(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        page.click('#wk-rows .wk-blk.is-today')
        check('the second workout of today is in the week with Send to Claude', until(lambda: page.locator('#wk-sheet .cl-day').count() == 1), page.inner_text('#wk-sheet'))
        page.evaluate(CATCH); page.click('#wk-sheet .cl-day'); page.wait_for_timeout(400)
        q = urllib.parse.unquote(page.evaluate('window.__opened[0]') or '')
        check('its request names Arms with its own session id and plan day', '"Arms"' in q and ('session_id ' + TODAY + '~arms') in q and 'plan day arms' in q, q[:300])
    session_ok(pw, be, s1a2, 'second workout', width=390)

    # ---- 1b. in another language the reply is asked for in it
    be = Backend(); be.grants = GRANT; seed(be)
    def s1b(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        until(lambda: page.is_visible('#btn-claude-day'))
        page.evaluate(CATCH); page.click('#btn-claude-day'); page.wait_for_timeout(400)
        u = page.evaluate('window.__opened[0]') or ''
        check('Dutch: the reply is asked for in Dutch', 'Reply in Dutch.' in urllib.parse.unquote(u), urllib.parse.unquote(u)[-200:])
    session_ok(pw, be, s1b, 'Dutch request', width=390, lang='nl')

    # ---- 2. no connected app, no button
    be = Backend(); be.grants = []; seed(be)
    def s2(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000); page.wait_for_timeout(600)
        check('without a connected app there is no button', page.locator('#btn-claude-day').count() == 0)
    session_ok(pw, be, s2, 'no app', width=390)

    # ---- 3. the setting switches the question off
    be = Backend(); be.grants = GRANT; seed(be, done=False)
    def s3(page):
        page.click('#tab-settings'); page.wait_for_selector('#conn:not([hidden])', timeout=8000)
        page.locator('#v-settings section.fold').filter(has_text='Connected AI apps').locator('.set-tog').click() if page.locator('#set-claude-ask').is_hidden() else None
        check('the switch is there and on by default', until(lambda: page.is_visible('#set-claude-ask')) and page.is_checked('#set-claude-ask'))
        page.uncheck('#set-claude-ask')
        check('it is saved', until(lambda: (doc(be, 'yc') or {}).get('settings', {}).get('claude_ask') is False), doc(be, 'yc'))
        # finish a workout: no question
        page.evaluate("localStorage.setItem('yc-active', JSON.stringify({date: '%s', tpl: 'legs'}))" % TODAY); page.reload(); page.wait_for_selector('#resume-fin', state='visible')
        page.click('#resume-fin'); page.wait_for_selector('#finish-delete'); page.wait_for_timeout(1200)
        check('finishing an empty day says there is nothing to save, and asks nothing', 'Nothing to save' in page.inner_text('.fin-ask') and page.locator('#claude-review-go').count() == 0)
    session_ok(pw, be, s3, 'setting', width=390)

    # ---- 3b. Claude proposes by default, or changes the plan itself when that is chosen
    be = Backend(); be.grants = GRANT; seed(be)
    def s3b(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        until(lambda: page.is_visible('#btn-claude-day'))
        def sent():
            page.evaluate(CATCH); page.click('#btn-claude-day'); page.wait_for_timeout(400)
            return urllib.parse.unquote(page.evaluate('window.__opened[0]') or '')
        q = sent()
        check('my own requests for the plan or schedule are allowed and count as a yes', 'If I ask for more in my plan or schedule, do that too' in q and 'set_schedule' in q and 'counts as my yes, in either mode' in q, q[-1200:])
        check('the old blanket ban on the schedule is gone', 'leave other days and the schedule alone' not in q and 'Do not add, remove or reorder exercises' not in q, q[-1200:])
        check('by default Claude is asked to propose and wait for a yes', 'Do not change my plan yet' in q and 'When I say yes, change my plan: save_training_day' in q and 'suggest changing' in q, q[-700:])
        page.click('#tab-settings'); page.wait_for_selector('#conn:not([hidden])', timeout=8000)
        page.locator('#v-settings section.fold').filter(has_text='Connected AI apps').locator('.set-tog').click() if page.is_hidden('#claude-plan') else None
        until(lambda: page.is_visible('#claude-plan'))
        check('Settings: Propose is chosen, and says what it does', page.get_attribute('#claude-plan .seg-b >> nth=0', 'aria-checked') == 'true' and 'waits for your yes' in page.inner_text('#claude-plan-note'), page.inner_text('#claude-plan-note'))
        page.click('#claude-plan .seg-b >> nth=1')
        check('Change it is saved', until(lambda: (doc(be, 'yc') or {}).get('settings', {}).get('claude_plan') == 'change') and page.get_attribute('#claude-plan .seg-b >> nth=1', 'aria-checked') == 'true' and 'changes the next weights' in page.inner_text('#claude-plan-note'), doc(be, 'yc'))
        page.click('#tab-train'); page.wait_for_selector('#btn-claude-day', state='visible', timeout=8000)
        q = sent()
        check('also when Claude changes the plan itself, my requests count', 'counts as my yes, in either mode' in q and 'set_schedule' in q)
        check('then Claude is asked to change the plan itself', 'Then change my plan: save_training_day' in q and 'Do not change my plan yet' not in q and 'changed in the plan' in q, q[-700:])
        page.click('#tab-settings'); page.wait_for_selector('#claude-plan .seg-b >> nth=0', state='visible', timeout=8000)
        page.click('#claude-plan .seg-b >> nth=0')
        check('and back to Propose', until(lambda: (doc(be, 'yc') or {}).get('settings', {}).get('claude_plan') == 'propose'), doc(be, 'yc'))
    session_ok(pw, be, s3b, 'plan setting', width=390)

    # ---- 4. an exercise explains itself, one tap away; your own exercise has nothing to explain
    be = Backend(); seed(be, done=False)
    def s4(page):
        page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000); page.click('#btn-start'); page.wait_for_selector('.set', timeout=8000); page.wait_for_timeout(400)
        check('the library exercise has How to do it, closed', page.locator('#how-legext').count() == 1 and page.get_attribute('#how-legext', 'open') is None)
        page.click('#how-legext summary')
        txt = page.inner_text('#how-legext')
        check('opening shows what it is and the muscles', 'Main' in txt and len(txt) > 60, txt)
        page.locator('.fchip', has_text='My odd lift').click(); page.wait_for_timeout(300)
        check('an exercise of your own has no How to do it', page.locator('#how-mine').count() == 0)
    session_ok(pw, be, s4, 'how to', width=390)
done()
