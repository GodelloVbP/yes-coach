"""The suggested next weight: the prefilled value, the line that says why, the way back to last time, the switch, and what a ticked set remembers."""
from harness import *

BACK = days_ago(5)
OLD = days_ago(60)
def seed(be, reps=(8, 8, 8), loads=(60, 60, 60), target='', target_at=TODAY, settings=None, inc=None, last=BACK, plan_reps='8'):
    seed_root(be, **({'settings': settings} if settings else {}))
    seed_exercise(be, 'bench', 'Bench press', **({'inc': inc} if inc else {}))
    seed_template(be, 'push', 'Push day', [item('bench', 1, 3, plan_reps, target_at, target=target)], weekday=WEEKDAY)
    if last: seed_session(be, last, {'bench_%d' % (i + 1): work_set('bench', i + 1, reps[i], loads[i]) for i in range(3)})

def open_day(page):
    start_workout(page, button='text=Start Push day')

def sug_text(page):
    loc = page.locator('.ex:not(.off) .ex-sug')
    return (loc.first.text_content() or '').strip() if loc.count() and loc.first.is_visible() else ''

with browse() as pw:
    # ---- 1. every set reached the reps: one step up, with the reason, and a way back
    be = Backend(); seed(be)
    def s1(page):
        open_day(page)
        check('load is last time plus one step', page.input_value('#f-bench_1-load') == '62.5', page.input_value('#f-bench_1-load'))
        check('every set gets it', page.input_value('#f-bench_3-load') == '62.5')
        check('reps stay at the plan', page.input_value('#f-bench_1-reps') == '8')
        check('the line says why', '+2.5 kg: all 3 sets reached 8 last time' in sug_text(page), sug_text(page))
        check('the value is marked as suggested', page.locator('#f-bench_1-load').evaluate('e => e.parentElement.classList.contains("sug")'))
        page.click('.ex:not(.off) .ex-menu-btn'); page.click('.ex:not(.off) .ex-sug-undo')
        check('Turn suggestion off shows last time', until(lambda: page.input_value('#f-bench_1-load') == '60'), page.input_value('#f-bench_1-load'))
        check('and the menu offers the suggestion again', 'Suggestion Off' in page.text_content('.ex:not(.off) .ex-sug-undo'), page.text_content('.ex:not(.off) .ex-sug-undo'))
        page.click('.ex:not(.off) .ex-menu-btn'); page.click('.ex:not(.off) .ex-sug-undo')
        check('the suggestion comes back', until(lambda: page.input_value('#f-bench_1-load') == '62.5'))
        tick(page, 'bench_1')
        check('a ticked set keeps what was suggested', until(lambda: stored_set(be, 'bench_1').get('sug') == {'load': 62.5, 'reps': 8}), stored_set(be, 'bench_1'))
        check('and what was done', stored_set(be, 'bench_1').get('load') == 62.5)
        page.fill('#f-bench_2-load', '60')
        tick(page, 'bench_2')
        check('a changed load is stored as typed, with the suggestion beside it', until(lambda: stored_set(be, 'bench_2').get('load') == 60 and (stored_set(be, 'bench_2').get('sug') or {}).get('load') == 62.5), stored_set(be, 'bench_2'))
    session_ok(pw, be, s1, 'up', width=390)

    # ---- 2. a set fell short: same weight, and it says so
    be = Backend(); seed(be, reps=(8, 8, 6))
    def s2(page):
        open_day(page)
        check('short set: same weight', page.input_value('#f-bench_1-load') == '60', page.input_value('#f-bench_1-load'))
        check('and the reason', 'not every set reached 8' in sug_text(page), sug_text(page))
    session_ok(pw, be, s2, 'short', width=390)

    # ---- 3. a plan target set after the last session wins
    be = Backend(); seed(be, target='70', target_at=TODAY)
    def s3(page):
        open_day(page)
        check('the plan target is used', page.input_value('#f-bench_1-load') == '70', page.input_value('#f-bench_1-load'))
        check('and there is no suggestion line', sug_text(page) == '', sug_text(page))
    session_ok(pw, be, s3, 'target', width=390)

    # ---- 4. switched off
    be = Backend(); seed(be, settings={'progress_suggest': False})
    def s4(page):
        open_day(page)
        check('off: last time as before', page.input_value('#f-bench_1-load') == '60', page.input_value('#f-bench_1-load'))
        check('off: no line', sug_text(page) == '')
    session_ok(pw, be, s4, 'off', width=390)

    # ---- 5. the exercise's own step, a range, a long break
    be = Backend(); seed(be, inc=5)
    def s5(page):
        open_day(page)
        check('own step of 5', page.input_value('#f-bench_1-load') == '65', page.input_value('#f-bench_1-load'))
    session_ok(pw, be, s5, 'step', width=390)

    be = Backend(); seed(be, plan_reps='8-12', reps=(12, 10, 9))
    def s6(page):
        open_day(page)
        got = [page.input_value('#f-bench_%d-reps' % n) for n in (1, 2, 3)]
        check('range: one more rep per set, at the same weight', got == ['12', '11', '10'] and page.input_value('#f-bench_1-load') == '60', got)
    session_ok(pw, be, s6, 'range', width=390)

    be = Backend(); seed(be, last=OLD)
    def s7(page):
        open_day(page)
        check('long break: ten percent down, in steps that exist', page.input_value('#f-bench_1-load') == '55', page.input_value('#f-bench_1-load'))
        check('and it says why, with that weight', 'Down to 55 kg: 60 days since your last session' in sug_text(page), sug_text(page))
    session_ok(pw, be, s7, 'break', width=390)

    # ---- 8. no history: nothing changes
    be = Backend(); seed(be, last=None)
    def s8(page):
        open_day(page)
        check('no history: empty load and no line', page.input_value('#f-bench_1-load') == '' and sug_text(page) == '')
    session_ok(pw, be, s8, 'new', width=390)

    # ---- 9. the switch in Settings
    be = Backend(); seed(be)
    def s9(page):
        page.goto(BASE + '#more'); page.wait_for_selector('#tab-settings', state='attached')
        page.evaluate("document.querySelector('#tab-settings').click()")
        page.wait_for_selector('#set-prog', state='attached')
        open_fold(page, '#set-prog')
        page.wait_for_selector('#set-prog', state='visible')
        check('the switch is on by default', page.is_checked('#set-prog'))
        page.uncheck('#set-prog')
        check('turning it off is saved', until(lambda: (root_data(be).get('settings') or {}).get('progress_suggest') is False), root_data(be))
    session_ok(pw, be, s9, 'settings', width=390)

    # ---- 9b. the row says how much more than last time, and the step is learned from the log
    be = Backend(); seed(be)
    def s9b(page):
        open_day(page)
        diff = lambda n: page.locator('.set:has(#f-bench_%d-load) .fld-d' % n)
        check('the jump is shown', ('+2.5' in page.inner_text('.ex-sug')), diff(1).text_content())
        page.fill('#f-bench_1-load', '55')
        check('a typed weight shows its own difference', until(lambda: diff(1).text_content() == '−5'), diff(1).text_content())
        page.fill('#f-bench_1-load', '60')
        check('the same weight as last time shows none', until(lambda: not diff(1).is_visible()))
        check('the row fits a phone', page.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth'))
    session_ok(pw, be, s9b, 'difference', width=360)
    be = Backend(); seed(be, loads=(65, 65, 65))
    older = days_ago(9)
    seed_session(be, older, {'bench_%d' % (i + 1): work_set('bench', i + 1) for i in range(3)})
    def s9c(page):
        open_day(page)
        check('60 and 65 were lifted, so the step is 5', page.input_value('#f-bench_1-load') == '70' and '+5 kg' in sug_text(page) and step_text('5 kg') in page.text_content('.ex:not(.off) .ex-sug-step'), (page.input_value('#f-bench_1-load'), sug_text(page)))
        page.click('.ex:not(.off) .ex-menu-btn'); page.click('.ex:not(.off) .ex-sug-step')
        check('and the box says it comes from the log', page.locator('.ex:not(.off) .ex-step-from').is_visible())
        page.fill('#step-bench', '2.5'); page.keyboard.press('Enter')
        check('an own step still wins', until(lambda: page.input_value('#f-bench_1-load') == '67.5'), page.input_value('#f-bench_1-load'))
        page.click('.ex:not(.off) .ex-menu-btn'); page.click('.ex:not(.off) .ex-sug-step')
        check('and the log line goes', not page.locator('.ex:not(.off) .ex-step-from').is_visible())
    session_ok(pw, be, s9c, 'learned step', width=390)

    # ---- 9d. a heavy day and a light day in one week: each goes on from its own log
    def two(light_in_week=True, light_reps='12 to 15', light_log=True, heavy=3, light=6):
        be = Backend(); seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': WEEKDAYS, 'rotation': ['push', 'light'] if light_in_week else ['push']})
        seed_exercise(be, 'bench', 'Bench press')
        seed_template(be, 'push', 'Push heavy', [item('bench', 1, 3, '6 to 8', days_ago(30))])
        seed_template(be, 'light', 'Push light', [item('bench', 1, 3, light_reps, days_ago(30), target='65')], order=2)
        if light_log: seed_session(be, days_ago(light), {'bench_%d' % n: work_set('bench', n, 15, 70) for n in (1, 2, 3)}, 'light')
        seed_session(be, days_ago(10), {'bench_%d' % n: work_set('bench', n, 8, 97.5) for n in (1, 2, 3)})
        seed_session(be, days_ago(heavy), {'bench_%d' % n: work_set('bench', n, 8, 100) for n in (1, 2, 3)})
        return be
    brief = lambda page: page.text_content('.ex:not(.off) .ex-brief')
    def heavy_light(page):
        plan_workout(page, 'Push light')
        row = page.locator('.pw-tap').first.inner_text()
        check('the plan shows the light weight on the light day', '72.5 kg' in row, row)
        page.click('#tab-train'); start_any(page, 'Push light'); page.wait_for_selector('#f-bench_1-load', state='visible'); page.wait_for_timeout(300)
        check('light day: a step over the last light day', page.input_value('#f-bench_1-load') == '72.5' and 'reached 15' in sug_text(page), (page.input_value('#f-bench_1-load'), sug_text(page)))
        check('Last time is the last light day too', '70 kg × 15, 15, 15' in brief(page), brief(page))
        check('and so is the button in the row', last_of(page, 'bench_1').endswith('70 × 15'), last_of(page, 'bench_1'))
    session_ok(pw, two(), heavy_light, 'heavy and light', width=390)
    def heavy_too(page):
        start_any(page, 'Push heavy'); page.wait_for_selector('#f-bench_1-load', state='visible'); page.wait_for_timeout(300)
        check('heavy day: a step over the last heavy day', page.input_value('#f-bench_1-load') == '102.5' and '100 kg × 8, 8, 8' in brief(page), (page.input_value('#f-bench_1-load'), brief(page)))
    session_ok(pw, two(heavy=6, light=3), heavy_too, 'heavy', width=390)
    def light_first(page):
        start_any(page, 'Push light'); page.wait_for_selector('#f-bench_1-load', state='visible'); page.wait_for_timeout(300)
        check('light day never done: the weight of the plan, no line about the heavy day', page.input_value('#f-bench_1-load') == '65' and sug_text(page) == '', (page.input_value('#f-bench_1-load'), sug_text(page)))
    session_ok(pw, two(light_log=False), light_first, 'light, first time', width=390)
    # one range on both days, and a light day that is not in the week any more: every time counts, as it did
    for label, be, day in (('one range', two(light_reps='6-8'), 'Push light'), ('out of the week', two(light_in_week=False), 'Push heavy')):
        def shared(page, label=label, day=day):
            start_any(page, day); page.wait_for_selector('#f-bench_1-load', state='visible'); page.wait_for_timeout(300)
            check(label + ': the last time in any workout counts', page.input_value('#f-bench_1-load') == '102.5' and '100 kg × 8, 8, 8' in brief(page), (page.input_value('#f-bench_1-load'), brief(page)))
        session_ok(pw, be, shared, label, width=390)

    # ---- 9e. the reps in the plan: a range in your own language is a range, and new reps leave the weight alone
    for lang, typed in (('de', '8 bis 12'), ('nl', '8 tot 12'), ('fr', '8 à 12'), ('es', '8 – 12')):
        be = Backend(); seed(be, target_at=OLD, plan_reps=typed)
        def in_words(page):
            start_workout(page)
            check('%s: 8 is the bottom of %s, so the weight stays' % (lang, typed), page.input_value('#f-bench_1-load') == '60' and page.input_value('#f-bench_1-reps') == '9', (page.input_value('#f-bench_1-load'), page.input_value('#f-bench_1-reps')))
        session_ok(pw, be, in_words, 'range in ' + lang, width=390, lang=lang)
    be = Backend(); seed(be, target='40', target_at=OLD, plan_reps='8 to 12', reps=(10, 10, 10))
    def new_reps(page):
        plan_workout(page, 'Push day')
        row = page.locator('.pw-tap').first
        row.click(); page.wait_for_selector('#ed-reps-0', state='visible')
        box = page.locator('#ed-target-0')
        check('the weight box does not show the old target under a row that says 60', '60 kg' in row.inner_text() and box.input_value() == '' and box.get_attribute('placeholder') == '60', (row.inner_text(), box.input_value(), box.get_attribute('placeholder')))
        page.locator('.st:has(#ed-reps-0) .st-b').last.click()
        it = lambda: doc(be, 'yc/templates/push')['items'][0]
        check('one tap on reps is saved', until(lambda: it()['reps'] == '9 to 13'), it())
        check('and the weight stays 60', '60 kg' in row.inner_text() and it()['target_at'] == OLD and it()['target'] == '40', (row.inner_text(), it()))
        page.locator('.st:has(#ed-target-0) .st-b').last.click()
        check('a tap on the weight goes on from 60', until(lambda: it()['target'] == '62.5' and it()['target_at'] == TODAY), it())
        check('and the row says so', until(lambda: '62.5 kg' in row.inner_text()), row.inner_text())
    session_ok(pw, be, new_reps, 'new reps', width=390)

    # ---- 10. on a big screen
    be = Backend(); seed(be)
    def s10(page):
        open_day(page)
        check('desktop: suggestion and line', page.input_value('#f-bench_1-load') == '62.5' and 'reached 8' in sug_text(page), sug_text(page))
    session_ok(pw, be, s10, 'desktop', width=1280)

    no_outside_requests()
done()
