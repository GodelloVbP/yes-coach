"""What the redesign of December 2026 brought to Plan and Train: a workout has one colour everywhere and it stays, sets, reps and weight go up and
down with one tap, a removed exercise comes back with Undo, the month opens the week, the plan check adds what is missing, and without
training days Train still has a workout to start. Only for the new look."""
from harness import *

MON = '2026-11-02T10:00:00'
COLORS = {'push': '#0b6f85', 'pull': '#a82a62', 'legs': '#2f7340'}

def account(schedule=True, **more):
    be = Backend()
    root = {'profile': {'experience': 'some', 'session_length': 'medium', 'days_per_week': 3, 'where': 'gym'}}
    if schedule: root['schedule'] = {'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Wed', 'Fri'], 'per_week': 3, 'rotation': ['push', 'pull', 'legs']}
    seed_root(be, **dict(root, **more))
    seed_exercise(be, 'bench', 'Bench press'); seed_exercise(be, 'row', 'Barbell row', 'Back'); seed_exercise(be, 'dips', 'Dips', unit='bw')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 3, '8 to 10', target='60'), item('dips', 2, 3, '10')], order=1, color=COLORS['push'])
    seed_template(be, 'pull', 'Pull day', [item('row', 1, 3, '8 to 10', target='50')], order=2, kind='Pull', focus='Back')
    seed_template(be, 'legs', 'Leg day', [item('bench', 1, 3)], order=3, kind='Legs', focus='Legs')
    return be

def tpl(be, i): return doc(be, 'yc/templates/' + i)
def bars(page, root): return dict(page.eval_on_selector_all(root + ' .slab[data-tpl]', "(l) => l.map((e) => [e.dataset.tpl, getComputedStyle(e).getPropertyValue('--c').trim()])"))

if __name__ == '__main__' and LOOK2:
  with browse() as pw:
    # ---- the colour: the one that was chosen, else the first that is free; the same everywhere; it stays when another workout goes
    be = account()
    def colours(page):
        plan_page(page, 'workouts')
        check('every workout has its own colour, a chosen one first', bars(page, '#editor') == COLORS, bars(page, '#editor'))
        plan_workout(page, 'Push day')
        check('its page: eight colours, the one it has is marked', page.locator('.pal [role=radio]').count() == 8 and page.get_attribute('.pal [aria-checked=true]', 'aria-label') == 'Teal')
        page.click('.pal [aria-label="Purple"]')
        check('another colour is saved', until(lambda: tpl(be, 'push').get('color') == '#6636a6'), tpl(be, 'push').get('color'))
        check('and the focus stays on it', page.evaluate("document.activeElement.getAttribute('aria-label')") == 'Purple')
        plan_page(page); page.wait_for_selector('#wk-rows .wk-blk')
        seen = set(page.eval_on_selector_all('#wk-rows .wk-blk', "(l) => l.map((e) => getComputedStyle(e).getPropertyValue('--c').trim())"))
        check('the week has the same colours', {'#6636a6', COLORS['pull'], COLORS['legs']} <= seen, seen)
        # one workout is deleted: the others keep the colour they had
        plan_workout(page, 'Pull day'); page.click('#ed-delete'); page.click('#ed-delete')
        check('the workout is gone', until(lambda: tpl(be, 'pull') is None))
        plan_page(page, 'workouts')
        check('the others did not move up a colour', bars(page, '#editor') == {'push': '#6636a6', 'legs': COLORS['legs']}, bars(page, '#editor'))
    session_ok(pw, be, colours, 'colours', width=390, clock=MON)

    # ---- an exercise: minus and plus, body weight without a weight, the change is saved; removed and back again
    be = account()
    def steps(page):
        plan_workout(page, 'Push day'); page.locator('#editor .pw-tap').first.click()
        it = lambda: tpl(be, 'push')['items'][0]
        val = lambda k: page.input_value('#ed-%s-0' % k)
        page.click('.steps [aria-label="Sets up"]'); check('one set more', val('sets') == '4' and until(lambda: it()['sets'] == 4), val('sets'))
        page.click('.steps [aria-label="Reps down"]'); check('a range moves as a whole', val('reps') == '7 to 9' and until(lambda: it()['reps'] == '7 to 9'), val('reps'))
        page.click('.steps [aria-label="kg up"]'); check('the weight goes up one step', val('target') == '62.5' and until(lambda: it()['target'] == '62.5'), (val('target'), it()['target']))
        for _ in range(5): page.click('.steps [aria-label="Sets down"]')
        check('never under one set', val('sets') == '1')
        page.fill('#ed-sets-0', '5'); check('typing works too', until(lambda: it()['sets'] == 5))
        check('the line above says the same', '5 × 7' in page.locator('#editor .pw-tap').first.inner_text(), page.locator('#editor .pw-tap').first.inner_text())
        small = page.evaluate("[...document.querySelectorAll('.steps button')].map((b) => { const r = b.getBoundingClientRect(); return [r.width, r.height]; }).filter((r) => r[0] < 40 || r[1] < 44)")
        check('the buttons are big enough', not small, small)
        page.locator('#editor .pw-tap').nth(1).click(); check('body weight: sets and reps only', page.locator('.steps .st').count() == 2, page.locator('.steps').inner_text())
        page.click('#ed-remove-1'); check('Remove takes it out at once', until(lambda: [x['ex'] for x in tpl(be, 'push')['items']] == ['bench']) and page.locator('#editor .pw-tap').count() == 1)
        page.click('#toast-undo'); check('Undo puts it back where it was', until(lambda: [x['ex'] for x in tpl(be, 'push')['items']] == ['bench', 'dips']) and page.locator('#editor .pw-tap').count() == 2, tpl(be, 'push')['items'])
        check('no sideways scroll', page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
    session_ok(pw, be, steps, 'steps', width=360, lang='en')

    # ---- an exercise that is new to the account is saved first: the workout can be closed before that is done
    be = account()
    def late(page):
        plan_workout(page, 'Push day'); page.evaluate('window.__late = 900')
        page.locator('#editor button', has_text='Add exercise').click(); page.fill('#editor .pk-search', 'leg curl'); page.wait_for_timeout(400); page.locator('#editor .pk-item:visible .skew, #editor .pk-item:visible button').first.click(); page.click('#nav-back')
        check('added on a slow line, and the page closed at once: it is in the workout', until(lambda: len(tpl(be, 'push')['items']) == 3), [x['ex'] for x in tpl(be, 'push')['items']])
        check('and only there', len(tpl(be, 'pull')['items']) == 1 and len(tpl(be, 'legs')['items']) == 1)
    session_ok(pw, be, late, 'closed too early', width=390, init=LATE)

    # ---- the month: its colours are explained, a day opens in the week
    def month(page):
        on_week(page); on_month(page)
        check('the month and the week do not show at once', page.is_hidden('#week') and page.is_visible('#ahead'))
        page.click('#mo-next'); page.wait_for_timeout(300)
        names = page.locator('#mo-key span').all_inner_texts()
        check('under it the name of every colour', sorted(names) == ['Leg day', 'Pull day', 'Push day'], names)
        day = page.locator('#mo-grid .mo-blk:not(.rest)').first; date = day.get_attribute('data-date'); day.click()
        check('a day opens in its week', until(lambda: page.is_visible('#wk-sheet')) and day_bar(page, date).get_attribute('aria-expanded') == 'true', date)
    session_ok(pw, account(), month, 'month', width=390)

    # ---- a replaced day, with movement on: every day that changes opens over its old colour, the day itself first; nothing stays behind
    be = account()
    # keeps which days had the old bar over them, in the order they started
    WATCH = """() => { window.__seen = []; new MutationObserver((l) => l.forEach((m) => m.addedNodes.forEach((n) => { if (n.className === 'wipe') window.__seen.push(n.parentElement.dataset.date); })))
      .observe(document.querySelector('#wk-rows'), { childList: true, subtree: true }); }"""
    def moving(page):
        on_week(page); was = week_names(page); page.evaluate(WATCH)
        day_replace(page, '2026-11-04', 'Leg day')
        at = page.evaluate('window.__seen.slice()'); now_ = week_names(page); changed = [d for d in now_ if now_[d] != was[d]]
        check('replaced: the day has the new workout, and the days after it moved up', now_['2026-11-04'] == 'Leg day' and len(changed) > 1, (was, now_))
        check('the days that changed open, and only those', sorted(at) == sorted(changed), (at, changed))
        check('the day itself goes first', at[:1] == ['2026-11-04'], at)
        clean = lambda: page.locator('#wk-rows .wipe').count() == 0 and week_names(page) == now_
        check('then the week stands still, with nothing left on top', until(clean), page.locator('#wk-rows .wipe').count())
        page.evaluate('window.__seen.length = 0'); page.click('#toast-undo')
        check('Undo shows the same way back', until(lambda: week_names(page) == was) and sorted(page.evaluate('window.__seen')) == sorted(changed), page.evaluate('window.__seen'))
        check('and ends clean too', until(lambda: page.locator('#wk-rows .wipe').count() == 0))
        page.click('#tab-train'); page.wait_for_selector('#btn-swap'); swap_today(page, 'Leg day')
        check('on Train the poster changes', 'leg day' in page.inner_text('#today-card h2').lower() and until(lambda: page.locator('#today-card .wipe-hero').count() == 0), page.inner_text('#today-card'))
    session_ok(pw, be, moving, 'movement', width=390, clock=MON, motion=True)

    # ---- the plan check: one thing to do, one tap to do it, Undo
    be = Backend()
    def checked(page):
        for _ in range(3): wz_next(page); page.wait_for_timeout(150)
        page.click('#wz-start'); page.wait_for_selector('#btn-start')
        until(lambda: len(docs_under(be, 'yc/templates/')) == 3)
        for d in docs_under(be, 'yc/templates/'):  # the plan as the app made it, without its biceps and triceps
            d['data']['items'] = [it for it in d['data']['items'] if (doc(be, 'yc/exercises/' + it['ex']) or {}).get('group') not in ('Biceps', 'Triceps', 'Arms')]
        root_data(be)['profile']['session_length'] = 'long'  # and with time left for one exercise more
        page.reload(); page.wait_for_selector('#btn-start'); plan_page(page, 'check')
        check('it starts with the one thing to change', page.is_visible('#pc-head') and page.inner_text('#pc-head') != '', page.inner_text('#pc-head'))
        n = lambda: sum(len(d['data']['items']) for d in docs_under(be, 'yc/templates/'))
        was = n(); said = page.inner_text('#pc-add') if page.locator('#pc-add').count() else ''
        check('and a button that names the exercise and the workout', said.lower().startswith('add ') and ' to ' in said.lower(), page.inner_text('#editor')[:300])
        if not said: return
        page.evaluate("() => { window.__late = 700; const b = document.querySelector('#pc-add'); b.click(); b.click(); }"); page.wait_for_timeout(1700)
        check('two taps on a slow line add it once', n() == was + 1, (was, n())); page.evaluate('window.__late = 0')
        page.click('#toast-undo'); check('Undo takes it out', until(lambda: n() == was), (was, n()))
        on = "(() => { const a = document.activeElement; return a === document.body ? 'nothing' : a.id || a.className; })()"
        check('Undo leaves the keyboard on the page, not on nothing', until(lambda: page.evaluate(on) != 'nothing'), page.evaluate(on))
        muscles = page.locator('.pc-mus .mbar').count(); check('every muscle has a bar, with its number for a screen reader', muscles >= 8 and ' to ' in page.locator('.pc-mus .mbar b').first.text_content())
        page.click('#nav-back'); check('going back too', until(lambda: page.evaluate(on) != 'nothing'), page.evaluate(on))
    session_ok(pw, be, checked, 'plan check', width=390, init=LATE)

    # ---- workouts but no training days: Train still has the next one, and says where to choose days
    def loose(page):
        on_train(page)
        check('without training days: a workout to start', 'push day' in page.inner_text('#today-card h2').lower() and 'rest day' not in page.inner_text('#today-card').lower(), page.inner_text('#today-card'))
        page.click('#btn-today-edit'); check('and the way to choose them', until(lambda: page.inner_text('#page-h1') == 'Training days'), page.inner_text('#page-h1'))
    session_ok(pw, account(schedule=False), loose, 'no training days', width=390)
    no_outside_requests()
done()
