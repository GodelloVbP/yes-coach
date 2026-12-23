"""Small faults of the pages themselves: Back from an old workout, a form left open under Train, a reload on Progress, the ? on every page of Food,
a height in metres, numbers and tabs that must fit a small phone, and lists of muscles in the person's language."""
from harness import *

at = lambda s: datetime.datetime.fromisoformat(s + '+00:00')
WED = at('2026-12-23T18:00:00')
def seed(**more):
    be = Backend()
    seed_root(be, schedule={'enabled': True, 'mode': 'fixed', 'week': {'Mon': 'push', 'Wed': 'push'}, 'days': ['Mon', 'Wed']}, **more)
    seed_exercise(be, 'bench', 'Bench press'); seed_template(be, 'push', 'Push day', [item('bench', 1, 2)], weekday='Mon')
    for d in ('2026-12-14', '2026-12-21'): seed_session(be, d, {'bench_%d' % n: work_set('bench', n, 8, 60) for n in (1, 2)}, finished_at=1)
    return be
title = lambda page: page.inner_text('#menu-cur').lower()
bigger = lambda page, size: (page.evaluate("(s) => { document.documentElement.style.fontSize = s; window.dispatchEvent(new Event('resize')); }", size), page.wait_for_timeout(200))
wide = lambda page: page.evaluate('document.documentElement.scrollWidth - innerWidth')

with browse() as pw:
    # ---- Back from a workout you looked back at goes to the page you opened it on
    be = seed()
    def back(page):
        open_tab(page, 'progress'); page.locator('#plist .prow').first.click(); until(lambda: title(page) == 'bench press')
        page.locator('.prog-wrap .gorow').first.click(); page.wait_for_selector('#session', state='visible')
        check('the arrow says where it goes', page.get_attribute('#sb-back', 'aria-label') == 'Back to Progress', page.get_attribute('#sb-back', 'aria-label'))
        page.go_back(); check('Back: the lift again', until(lambda: title(page) == 'bench press' and page.is_hidden('#session')), title(page))
        page.locator('.prog-wrap .gorow').nth(1).click(); page.wait_for_selector('#session', state='visible'); page.click('#sb-back')
        check('and so does the arrow', until(lambda: title(page) == 'bench press'), title(page))
        page.go_back(); check('one more Back: the list of lifts', until(lambda: title(page) == 'progress' and page.is_visible('#plist')), title(page))
        prog_tab(page, 'days'); page.locator('#p-wk .slab').first.click(); page.wait_for_selector('#session', state='visible'); page.click('#sb-back')
        check('from the list of workouts: that list', until(lambda: page.is_visible('#p-wk')))
        page.click('#tab-train'); page.click('#btn-start'); page.wait_for_selector('.set.now')
        check('a workout that is going on stays open', page.get_attribute('#sb-back', 'aria-label') == 'Back to Train. The workout stays open.')
    session_ok(pw, be, back, 'back', width=390, clock=WED)
    def rest_day(page):
        page.click('#today-last'); page.wait_for_selector('#session', state='visible')
        check('opened from Train: Back to Train, and nothing about staying open', page.get_attribute('#sb-back', 'aria-label') == 'Back to Train')
        page.click('#sb-back'); check('which it does', until(lambda: page.is_visible('#today-last')))
    session_ok(pw, seed(), rest_day, 'back to Train', width=390, clock=at('2026-12-22T18:00:00'))

    # ---- Change it with AI, left open
    def left_open(page):
        plan_page(page); page.click('#pl-ai'); page.fill('#wz-adjust', 'more leg work')
        page.click('#tab-food'); page.click('#tab-train')
        check('Train shows the workout, not the form', until(lambda: page.is_visible('#btn-start') and page.is_hidden('#intro')), page.inner_text('main')[:200])
        plan_page(page); page.click('#pl-ai'); check('what was typed is still there', page.input_value('#wz-adjust') == 'more leg work', page.input_value('#wz-adjust'))
        page.click('#tab-train'); check('the same straight from the form', until(lambda: page.is_visible('#btn-start') and title(page) != ''), title(page))
    session_ok(pw, seed(), left_open, 'form left open', width=390, clock=WED)

    # ---- a reload stays where you were in Progress
    def reloads(page):
        again = lambda: (page.reload(), page.wait_for_selector('#v-progress', state='visible'))
        open_tab(page, 'progress'); page.locator('#plist .prow').first.click(); until(lambda: title(page) == 'bench press'); again()
        check('a lift', until(lambda: title(page) == 'bench press'), title(page))
        page.go_back(); check('with the lifts behind it', until(lambda: page.is_visible('#plist')))
        for k, sel in (('body', '#bw-form'), ('days', '#p-wk')):
            prog_tab(page, k); again(); check('the tab ' + k, until(lambda: page.is_visible(sel)), page.evaluate('location.hash'))
        prog_tab(page, 'lifts'); check('and the first one has the plain address', until(lambda: page.evaluate('location.hash') == '#progress'), page.evaluate('location.hash'))
    session_ok(pw, seed(), reloads, 'reload', width=390, clock=WED)

    # ---- the ? does something on every page that has one
    def helps(page):
        def says(where):
            page.locator('[data-help]:visible').first.click(); ok = until(lambda: page.locator('.tour').count() == 1, 3)
            check('? on ' + where, ok, page.inner_text('main')[:80])
            if ok: page.keyboard.press('Escape'); until(lambda: page.locator('.tour').count() == 0)
        food_page(page, 'mine'); says('My foods and meals')
        page.click('#fd-meal-new'); says('New meal'); page.go_back(); page.click('#fd-own-new'); says('New food'); page.click('#fd-cancel')
        food_page(page); page.evaluate("location.hash = '#food/trend'"); until(lambda: title(page) == 'trends')
        check('an empty Trends page has none', until(lambda: page.locator('[data-help]:visible').count() == 0))
    session_ok(pw, seed(), helps, 'help', width=390, clock=WED)

    # ---- a height in metres
    be = seed(settings={'show_calories': True}, profile={'age': 34, 'weight_kg': 80.5, 'height_cm': 1.82, 'goal': 'muscle', 'days_per_week': 2, 'sex': 'male'})
    def height(page):
        kcal = lambda: page.inner_text('#fd-sug')
        food_page(page, 'targets'); until(lambda: 'kcal' in kcal()); was = kcal()
        check('1.82 stored: advice for a person of 182 cm', '1,000' not in was and '2,' in was, repr(was))
        open_more(page); page.click('#more-me'); page.fill('#me-height_cm', '1,82')
        check('typed as 1,82 it is kept as 182', until(lambda: root_data(be)['profile'].get('height_cm') == 182), root_data(be)['profile'])
        food_page(page, 'targets'); check('and the advice is the same', until(lambda: kcal() == was), kcal())
        open_more(page); page.click('#more-me'); page.fill('#me-height_cm', '18'); check('a height that cannot be: it says so', until(lambda: 'for example 182' in page.inner_text('#me-state')), page.inner_text('#me-state'))
        food_page(page, 'targets'); check('a height that cannot be: no advice, it is asked for', until(lambda: 'kcal' not in kcal() and 'height' in kcal().lower()), kcal())
    session_ok(pw, be, height, 'height', width=390, clock=WED)

    # ---- the big number and the tabs fit
    for size, w in (('100%', 320), ('130%', 390), ('200%', 390)):
        def fits(page):
            bigger(page, size); page.click('#btn-start'); page.wait_for_selector('.set.now'); page.fill('#f-bench_1-load', '107.5'); page.wait_for_timeout(200)
            over = page.evaluate("[...document.querySelectorAll('.set.now .fld input')].map((i) => [i.value, i.scrollWidth - i.clientWidth])")
            check('107.5 is whole at %s on %d px' % (size, w), all(o <= 0 for _, o in over), over)
        session_ok(pw, seed(), fits, 'number ' + size, width=w, clock=WED)
        def tabs(page):
            bigger(page, size); page.click('#tab-progress'); page.wait_for_selector('#p-tabs .seg-b')
            out = page.evaluate("[...document.querySelectorAll('#p-tabs .seg-b')].map((b) => (() => { const r = document.createRange(); r.selectNodeContents(b); const t = r.getBoundingClientRect(), box = b.getBoundingClientRect(); return [b.textContent, Math.round(Math.max(t.right - box.right, box.left - t.left)), Math.round(box.right - document.documentElement.clientWidth)]; })())")
            check('the three tabs fit at %s on %d px' % (size, w), all(a <= 0 and b <= 0 for _, a, b in out) and wide(page) <= 0, (out, wide(page)))
        for lang in ('nl', 'de', 'es'): session_ok(pw, seed(), tabs, 'tabs %s %s' % (lang, size), width=w, clock=WED, lang=lang)

    # ---- lists in a sentence
    def dutch(page):
        def says(s): return page.evaluate("""(s) => new Promise((ok) => { const p = document.createElement('p'); p.textContent = s; document.querySelector('main').append(p); setTimeout(() => { ok(p.textContent); p.remove(); }, 100); })""", s)
        for s, want in (('Main Upper chest · Also Front delts, triceps', 'Hoofdspier Bovenborst · Ook Voorste deltaspieren, triceps'), ('This backup adds: 1 workout, 1 note, 9 settings.', 'Deze back-up voegt toe: 1 training, 1 notitie, 9 instellingen.'), ('Curl is out of Push day.', 'Curl staat niet meer in Push day.'), ('Next: Legs, Nordic thing', None)):
            got = says(s); check('in Dutch: ' + s, got == want if want else 'Nordic thing' in got, got)
    session_ok(pw, seed(), dutch, 'dutch', width=390, clock=WED, lang='nl')

    # ---- the keyboard: a superset, and Tab stays inside a question and the page after a workout
    be = seed(); seed_exercise(be, 'row', 'Row', 'Back')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 2, group='a'), item('row', 2, 2, group='a')], weekday='Mon')
    def keys(page):
        focus = lambda: page.evaluate("(() => { const e = document.activeElement, x = e.closest('.ydlg, .fin, .ex'); return [e.className, x ? x.className : '', x && x.querySelector('.ex-name') ? x.querySelector('.ex-name').textContent : '']; })()")
        page.click('#btn-start'); page.wait_for_selector('.set.now'); page.fill('#f-bench_1-load', '60'); page.locator('.set.now .set-tick:visible').focus(); page.keyboard.press('Enter')
        check('after the first of a superset the keyboard is on the second', until(lambda: 'set-tick' in focus()[0] and 'Row' in focus()[2]), focus())
        page.click('#sb-more'); page.click('#m-finish'); page.wait_for_selector('.ydlg')
        seen = []
        for _ in range(5): seen.append(focus()[1]); page.keyboard.press('Tab')
        check('Tab stays in the question', all('ydlg' in x for x in seen), seen)
        page.click('#finish-go'); page.wait_for_selector('.fin'); page.locator('#fin-done').focus(); seen = []
        for _ in range(12): page.keyboard.press('Tab'); seen.append(focus()[1])
        check('and on the page after the workout', all('fin' in x for x in seen), seen)
    session_ok(pw, be, keys, 'keyboard', width=390, clock=WED)

    # ---- a rest after a reload, a deleted workout brought back, a custom workout on another day
    be = seed()
    def small(page):
        page.click('#btn-start'); page.wait_for_selector('.set.now'); page.fill('#f-bench_1-load', '60'); tick(page, 'bench_1'); page.wait_for_selector('#restbar:not([hidden])')
        until(lambda: stored_set(be, 'bench_1', '2026-12-23')); page.reload(); page.wait_for_selector('#restbar:not([hidden])')
        if page.is_visible('#btn-continue'): page.click('#btn-continue')
        show_all(page) if not page.is_visible('#s-bench_1') else None; tick(page, 'bench_1')
        check('after a reload too, unticking the set ends its rest', until(lambda: page.is_hidden('#restbar')))
        tick(page, 'bench_1'); page.click('#sb-more'); page.click('#m-delete'); page.click('#delete-day-go'); page.click('#toast-undo')
        check('Undo of deleting a workout that is going on: it can be continued', until(lambda: page.is_visible('#btn-continue')), page.inner_text('#v-train')[:200])
    session_ok(pw, be, small, 'rest and undo', width=390, clock=WED)
    be = seed()
    def custom(page):
        page.click('#btn-swap'); page.click('#swap-custom'); page.fill('#custom-name', 'Evening swim'); page.click('#custom-go'); page.wait_for_selector('#session', state='visible')
        ids = lambda: sorted(d['path'].split('/')[-1][:10] for d in docs_under(be, 'yc/sessions/') if d['data'].get('label') == 'Evening swim')
        check('a custom workout is in the log at once', until(lambda: ids() == ['2026-12-23']), ids())
        page.click('#sb-more'); page.click('#m-date'); page.fill('#sess-date', '2026-12-22'); page.click('#sb-date-go')
        check('on another date it is there, and not on both', until(lambda: ids() == ['2026-12-22']), ids())
    session_ok(pw, be, custom, 'custom on another date', width=390, clock=WED)
    be = seed()
    def filled(page):
        page.click('#btn-swap'); page.click('#swap-custom'); page.fill('#custom-name', 'Hotel gym'); page.click('#custom-go'); page.wait_for_selector('#session', state='visible')
        page.locator('button:visible', has_text='Add exercise').first.click(); page.wait_for_selector('.pk-search:visible'); page.fill('.pk-search:visible', 'Bench press'); page.wait_for_timeout(300); page.locator('.pk-item:visible .pk-go').first.click()
        page.wait_for_selector('.set.now'); page.locator('.set.now input').first.fill('42.5'); page.wait_for_timeout(300)
        page.locator('.ex-note-btn:visible, .note-day:visible').first.scroll_into_view_if_needed(); page.evaluate("(() => { const t = document.querySelector('#session textarea[aria-label^=\"Workout note\"]'); t.value = 'Small room'; t.dispatchEvent(new Event('input', { bubbles: true })); })()")
        page.click('#sb-more'); page.click('#m-date'); page.fill('#sess-date', '2026-12-22'); page.click('#sb-date-go'); page.wait_for_timeout(500)
        rows = lambda: {d['path'].split('/')[-1]: d['data'] for d in docs_under(be, 'yc/sessions/')}
        mine = lambda: next((d for k, d in rows().items() if k.startswith('2026-12-22') and d.get('label') == 'Hotel gym'), {})
        check('nothing ticked yet: the exercise moves along', page.locator('#session .ex').count() == 1 and until(lambda: any((mine().get('added') or {}).values())), (page.inner_text('#session')[:200], mine()))
        check('the weight that was typed too', page.locator('.set.now input').first.input_value() == '42.5', page.locator('.set.now input').first.input_value())
        notes = lambda: {d['path'].split('/')[-1]: d['data'].get('text') for d in docs_under(be, 'yc/notes/')}
        check('and the note, which is not under today any more', until(lambda: list(notes().values()) == ['Small room'] and all(k.startswith('2026-12-22') for k in notes())), notes())
        check('today is free again', not any(k.startswith('2026-12-23') for k in rows()), list(rows()))
    session_ok(pw, be, filled, 'custom with things in it on another date', width=390, clock=WED)

    # ---- Food: the amount on the card, Enter in the search, Undo, a food of your own with an amount in front
    be = seed(settings={'show_calories': True})
    seed_doc(be, 'yc/myfoods/own-lasagne', {'food': 'own:mama-s-lasagne', 'name': "Mama's lasagne", 'n': 1, 'last': 1, 'aka': {}, 'portions': {}, 'own': {'kcal': 150, 'p': 8, 'c': 12, 'f': 7, 'u': 'g'}})
    seed_food(be, '2026-12-22', {'z': {'name': "Mama's lasagne", 'src': 'own', 'ref': 'mama-s-lasagne', 'g': 300, 'u': 'g', 'kcal': 450, 'p': 24, 'c': 36, 'f': 21, 'at': 1}})
    seed_food(be, '2026-12-23', {k: {'name': n, 'kcal': 100 * i, 'p': i, 'c': i, 'f': i, 'at': i} for i, (k, n) in enumerate((('a', 'First'), ('b', 'Second'), ('c', 'Third')), 1)})
    def food(page):
        logged = lambda: [e['name'] for e in food_entries(be, '2026-12-23')]
        shown = lambda: [t.split('\n')[0] for t in page.locator('#fd-list .fd-row, #fd-list li').all_inner_texts()]
        page.click('#tab-food'); page.wait_for_selector('#fd-list'); was = shown()
        page.locator('#fd-list button[aria-label^="Remove First"], #fd-list button[aria-label="Remove First"]').first.click(); until(lambda: len(logged()) == 2); page.click('#toast-undo')
        check('Undo puts what you removed back where it stood', until(lambda: len(logged()) == 3 and shown() == was and len(was) > 0), (was, shown()))
        page.click('#fd-go-add'); page.fill('#fd-name', '200g mama\'s lasagne'); page.wait_for_selector('#fd-hits .fd-hit')
        hit = page.locator('#fd-hits .fd-hit', has_text="Mama's lasagne").first
        check('200g in front of a food of your own: it is found', until(lambda: hit.count() == 1), page.inner_text('#fd-hits')[:200])
        hit.click(); page.wait_for_selector('#fd-g', state='visible'); check('and the card opens with 200', page.input_value('#fd-g') == '200', page.input_value('#fd-g'))
        for bad in ('', '15o', '0'):
            page.fill('#fd-g', bad); page.click('#fd-add'); page.wait_for_timeout(150)
            check('amount %r: it asks for one and adds nothing' % bad, 'amount above 0' in page.inner_text('#fd-msg') and len(logged()) == 3, (page.inner_text('#fd-msg'), logged()))
        page.fill('#fd-g', '150'); page.click('#fd-add'); check('a right amount goes in', until(lambda: len(logged()) == 4), logged())
        page.click('#fd-go-add'); page.fill('#fd-name', 'banana'); page.wait_for_selector('#fd-hits .fd-hit'); page.wait_for_timeout(300)
        page.fill('#fd-name', 'egg'); page.keyboard.press('Enter'); page.wait_for_selector('#fd-g', state='visible')
        check('Enter right after typing takes the food you typed, not the one before', 'egg' in page.inner_text('#fd-form').lower() and 'banana' not in page.inner_text('#fd-form').lower(), page.inner_text('#fd-form')[:160])
    session_ok(pw, be, food, 'food', width=390, clock=WED)

    # ---- the plan: a comma in the weight step, Undo of a superset, the number a week follows the days
    be = seed(); seed_exercise(be, 'row', 'Row', 'Back'); seed_exercise(be, 'dip', 'Dip', 'Chest')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 2, group='a'), item('row', 2, 2, group='a'), item('dip', 3, 2)], weekday='Mon')
    seed_template(be, 'pull', 'Pull day', [item('row', 1, 2)], order=2)
    root_data(be)['schedule'] = {'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Wed', 'Thu', 'Fri'], 'rotation': ['push', 'pull'], 'per_week': 4}
    def plan(page):
        per = lambda: root_data(be)['schedule'].get('per_week')
        groups = lambda: [bool(i.get('group')) for i in doc(be, 'yc/templates/push')['items']]
        plan_page(page, 'days'); day = lambda d: page.click('.pw-days button[data-f="wd%s"]' % d)
        day('Fri'); check('a workout every training day: one day less is one workout less', until(lambda: per() == 3), per())
        day('Fri'); check('and one day more is one more', until(lambda: per() == 4), per())
        per_week(page, 2); until(lambda: per() == 2); day('Fri'); page.wait_for_timeout(400); check('fewer workouts than days: that number stays', per() == 2, per())
        plan_workout(page, 'Push day'); page.locator('.pw-tap').first.click(); page.click('#ed-remove-0'); until(lambda: len(groups()) == 2)
        check('one of the two gone: no superset', groups() == [False, False], groups())
        page.click('#toast-undo'); check('Undo: the superset is back', until(lambda: groups() == [True, True, False]), groups())
    session_ok(pw, be, plan, 'plan', width=390, clock=WED)
    be = seed()
    def step(page):
        page.click('#btn-start'); page.wait_for_selector('.set.now'); page.evaluate("document.querySelector('.ex-sug-step').click()")
        page.fill('#step-bench', '1,25'); page.locator('.ex-stepbox button', has_text='Save').first.click()
        check('a weight step of 1,25 is 1.25', until(lambda: doc(be, 'yc/exercises/bench').get('inc') == 1.25), doc(be, 'yc/exercises/bench'))
    session_ok(pw, be, step, 'step', width=390, clock=WED)

    # ---- someone who only runs
    be = Backend(); seed_root(be); seed_exercise(be, 'run', 'Easy run', 'Cardio', 'min'); seed_template(be, 'runs', 'Run', [item('run', 1, 1, '30 min')], kind='Cardio', focus='')
    for d in ('2026-12-15', '2026-12-18', '2026-12-21'): seed_session(be, d, {'run_1': {'ex': 'run', 'n': 1, 'done': True, 'minutes': 30, 'km': 5, 'kind': 'work', 'unit': 'min', 'order': 1, 'at': 1}}, 'runs', finished_at=5)
    def runner(page):
        page.click('#tab-progress'); prog_tab(page, 'days'); page.wait_for_timeout(300)
        check('three runs are three workouts in Progress', '3 workouts' in page.inner_text('main').lower() and 'Nothing logged yet' not in page.inner_text('main'), page.inner_text('main')[:300])
        prog_tab(page, 'lifts'); page.wait_for_timeout(300); check('and the page with exercises does not say nothing is logged at all', 'Nothing logged yet' not in page.inner_text('main'), page.inner_text('main')[:300])
    session_ok(pw, be, runner, 'only runs', width=390, clock=WED)
done()
