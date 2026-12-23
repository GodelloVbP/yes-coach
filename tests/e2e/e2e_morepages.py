"""More in the new look: About you in buttons, Training days and the colours from here, an exercise on a page of its own, the import by app, and the account rows."""
from harness import *
if not LOOK2: print('skipped: the pages are part of the new look'); done()

title = lambda page: page.inner_text('#menu-cur').lower()
toast = lambda page: page.inner_text('#toast-text')
at_hash = lambda page: page.evaluate('location.hash')
FAINT = "(e) => getComputedStyle(e).backgroundColor"

def full():
    be = Backend(); seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Wed', 'Fri'], 'rotation': ['push', 'pull']}, profile={'where': 'gym'})
    for k, n, g in (('bench', 'Bench press', 'Chest'), ('row', 'Barbell row', 'Back')): seed_exercise(be, k, n, g)
    seed_template(be, 'push', 'Push day', [item('bench', 1, 3)], order=1); seed_template(be, 'pull', 'Pull day', [item('row', 1, 3)], order=2)
    for d in (3, 6, 9): seed_session(be, days_ago(d), {'bench_%d' % n: work_set('bench', n, load=60 - d) for n in (1, 2, 3)}, 'push')
    return be

def more(page, row):
    page.click('#tab-settings'); page.wait_for_selector('#more-list', state='visible'); page.click('#more-' + row); page.wait_for_selector('#nav-back', state='visible')

with browse() as pw:
    # ---- About you: buttons that save, and the note about your body
    be = full(); prof = lambda: root_data(be).get('profile') or {}
    def me(page):
        page.click('#tab-settings'); check('About you says how long you train', until(lambda: re.fullmatch(r'3 workouts since \w+ \d{4}', page.inner_text('#more-me .more-val'))), page.inner_text('#more-me'))
        more(page, 'me'); goal = page.get_by_role('group', name='Your goal')
        b = goal.get_by_role('button').first; b.click()
        check('a tap picks it and saves it', b.get_attribute('aria-pressed') == 'true' and until(lambda: prof().get('goal')), prof())
        b.click(); check('a second tap clears it', b.get_attribute('aria-pressed') == 'false' and until(lambda: not prof().get('goal')), prof())
        check('what was filled in stays', prof().get('where') == 'gym', prof())
        check('no question about days: they are in Training days', 'days per week' not in page.inner_text('#me-fields').lower())
        page.fill('#ex-ctx', 'Knee hurts'); page.locator('#ex-ctx').blur()
        check('Injuries or pain is saved', until(lambda: root_data(be).get('export_ctx') == 'Knee hurts'), root_data(be).get('export_ctx'))
    session_ok(pw, be, me, 'about you', width=390)

    # ---- pages of Plan opened from More go back to More; the colours are under Appearance
    be = full()
    def days(page):
        more(page, 'days'); check('Training days opens from More', title(page) == 'training days' and page.is_visible('.pw-days'), title(page))
        page.click('#nav-back'); check('and goes back to More', until(lambda: page.is_visible('#more-list')))
        more(page, 'look'); col = page.locator('#look-colours .slab'); check('a colour for each workout', col.count() == 2, col.count())
        was = col.first.evaluate(FAINT); col.first.click(); page.wait_for_selector('#ed-name'); page.locator('.pal button[aria-checked=false], .pal button[aria-pressed=false]').first.click()
        page.click('#nav-back'); check('another colour shows at once', until(lambda: page.is_visible('#look-colours') and col.first.evaluate(FAINT) != was), title(page))
        page.click('#tab-plan'); check('Plan opens on the week, not on the page from before', page.is_visible('#pl-days'))
    session_ok(pw, be, days, 'days and colours', width=390)

    # ---- one exercise on a page
    be = full(); ids = lambda t: [i['ex'] for i in doc(be, 'yc/templates/' + t)['items']]
    def one(page):
        more(page, 'exercises'); page.click('#xl-tabs [data-xt="For you"]'); check('For you lists suggestions', page.locator('#xr-list .gorow').count() > 0)
        page.fill('#xl-search', 'bench press'); check('a search goes to the list', page.is_visible('#xl-list') and page.get_attribute('#xl-tabs [data-xt="All"]', 'aria-pressed') == 'true')
        page.locator('#xl-list .xl-row:visible').filter(has=page.locator('.xl-name:text-is("Bench press")')).click()
        check('it opens a page with its name in the bar', title(page) == 'bench press' and at_hash(page).startswith('#exercises/'), (title(page), at_hash(page)))
        check('what it trains, and where it is in your plan', page.inner_text('#xl-one .say').lower() == 'trains your chest' and page.locator('#xl-one .slab').all_inner_texts()[0].lower().startswith('push day'), page.inner_text('#xl-one'))
        page.click('#xo-add'); names = [t.lower() for t in page.locator('.sheet .sl-n').all_inner_texts()]; check('only workouts it is not in', names == ['pull day'], names)
        page.locator('.sheet .slab').first.click(); check('it is added', until(lambda: ids('pull') == ['row', 'bench']), ids('pull')); check('and says so', until(lambda: 'Bench press is in Pull day' in toast(page)), toast(page))
        page.click('#toast-undo'); check('Undo takes it out', until(lambda: ids('pull') == ['row']), ids('pull'))
        page.reload(); check('a reload stays on the exercise', until(lambda: title(page) == 'bench press' and page.is_visible('#xl-one')), title(page))
        page.locator('#xl-one button', has_text='My progress').click(); check('My progress opens the lift', until(lambda: page.is_visible('#p-lift')))
        page.click('#lift-about'); check('and About this exercise comes back here', until(lambda: page.is_visible('#xl-one')))
        page.click('#nav-back'); check('with the way back to the lift', until(lambda: page.is_visible('#p-lift')))
    session_ok(pw, be, one, 'exercise page', width=390)

    # ---- import: the app you come from, its file, or your AI
    be = full()
    def imp(page):
        more(page, 'import'); check('no file is asked for before you say where from', page.locator('label[for=imp-new-file]').is_hidden())
        page.get_by_role('radio', name='Strong').click(); check('then how to get it, and the button', 'Strong' in page.inner_text('#imp-new-how') and page.locator('label[for=imp-new-file]').is_visible(), page.inner_text('#imp-new-how'))
        page.set_input_files('#imp-new-file', files=[{'name': 's.csv', 'mimeType': 'text/csv', 'buffer': b'Date,Workout Name,Exercise Name,Set Order,Weight,Reps\n2026-01-05 10:00:00,Push,Bench Press (Barbell),1,60,8\n'}])
        check('a file goes on to the import', until(lambda: page.is_visible('#wiz') and 's.csv' in page.inner_text('#wiz')), page.inner_text('#wiz') if page.is_visible('#wiz') else '')
        more(page, 'import'); page.click('#imp-to-ai'); check('Let your AI do it is a page below Import', title(page) == 'let your ai do it' and page.is_visible('#imp-copy'), title(page))
        check('its text waits behind a tap', page.is_hidden('#imp-out')); page.click('#nav-back'); check('and goes back to Import', until(lambda: page.is_visible('#imp-to-ai')))
    session_ok(pw, be, imp, 'import', width=390)

    # ---- the AI page of Plan
    def ai(page):
        plan_page(page); page.click('#pl-ai'); check('Change it with AI is a page below Plan', title(page) == 'change it with ai' and page.get_attribute('#tab-plan', 'aria-current') == 'page', title(page))
        page.locator('.wz-wish button', has_text='Shorter workouts').click(); page.locator('.wz-wish button', has_text='No barbell').click()
        check('the ready-made wishes add up', page.input_value('#wz-adjust') == 'Shorter workouts. No barbell', page.input_value('#wz-adjust'))
        page.click('#nav-back'); check('the arrow goes back to Plan', until(lambda: page.is_visible('#pl-ai')))
    session_ok(pw, full(), ai, 'change with ai', width=390)

    # ---- account
    be = full(); sent = []
    def account(page):
        page.route('**/auth/v1/user', lambda r: (sent.append(r.request.post_data_json), r.fulfill(json={'id': ALICE, 'email': EMAILS[ALICE], 'aud': 'authenticated'}))[1] if r.request.method == 'PUT' else r.fallback())
        more(page, 'account'); page.click('#acct-pass'); page.fill('#acct-newpass', 'short'); page.locator('.acct-form button').click()
        check('a short password is refused here', not sent and until(lambda: 'At least 8' in page.inner_text('.acct-form')), page.inner_text('.acct-form'))
        page.fill('#acct-newpass', 'longenough1'); page.locator('.acct-form button').click()
        check('a new password is saved', until(lambda: [x.get('password') for x in sent] == ['longenough1']) and until(lambda: 'Your password is changed' in page.inner_text('.acct-form')), page.inner_text('.acct-form'))
        check('and does not stay in the field', page.input_value('#acct-newpass') == '')
        page.dblclick('#acct-del'); check('a double tap on Delete only asks', page.is_visible('#acct-del-yes') and page.is_disabled('#acct-del-yes'))
    session_ok(pw, be, account, 'account', width=390)
    no_outside_requests()
done()
