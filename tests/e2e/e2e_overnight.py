"""The app stays open on a home screen for days. When the date changes: Train, Food and the week go to the new day, a workout of the old day that is
over closes, and one that is still going on (or has numbers in it that were never ticked) stays and shows its date."""
from harness import *

HIDE = "Object.defineProperty(document, 'visibilityState', { get: () => 'hidden', configurable: true }); document.dispatchEvent(new Event('visibilitychange'));"
SHOW = "Object.defineProperty(document, 'visibilityState', { get: () => 'visible', configurable: true }); document.dispatchEvent(new Event('visibilitychange'));"
at = lambda s: datetime.datetime.fromisoformat(s + '+00:00')
TUE, WED = '2026-12-22', '2026-12-23'

def seed():
    be = Backend()
    seed_root(be, schedule={'enabled': True, 'mode': 'fixed', 'week': {'Tue': 'push', 'Wed': 'legs'}, 'days': ['Tue', 'Wed']}, settings={})
    seed_exercise(be, 'bench', 'Bench press'); seed_exercise(be, 'squat', 'Squat')
    seed_template(be, 'push', 'Push day', [item('bench')], weekday='Tue'); seed_template(be, 'legs', 'Legs day', [item('squat')], order=1, kind='Legs', weekday='Wed')
    return be
def sleep_to(page, when):
    """The phone goes to sleep with the app open, and is picked up again at another time."""
    page.evaluate(HIDE); page.clock.set_system_time(at(when)); page.evaluate(SHOW); page.wait_for_timeout(500)
logged = lambda be: sorted(d['path'].split('/')[-1] for d in docs_under(be, 'yc/sessions/'))

with browse() as pw:
    # ---- 1. left open on Train
    be = seed()
    def s1(page):
        on_train(page); check('Tuesday: Push day', 'PUSH' in page.inner_text('#today-card').upper(), page.inner_text('#today-card'))
        sleep_to(page, WED + 'T08:00:00')
        check('the next morning Train shows Wednesday', 'LEGS' in page.inner_text('#today-card').upper() and 'PUSH' not in page.inner_text('#today-card').upper(), page.inner_text('#today-card'))
        page.click('#btn-start'); page.wait_for_selector('#f-squat_1-load', state='visible')
        check("and Start opens Wednesday's workout", page.evaluate("JSON.parse(localStorage.getItem('yc-active')).tpl") == 'legs')
    session_ok(pw, be, s1, 'on Train', width=390, clock=at(TUE + 'T21:00:00'))

    # ---- 2. a workout that was opened to look at, and nothing was ticked
    be = seed()
    def s2(page):
        start_workout(page); sleep_to(page, WED + 'T08:00:00')
        check('a workout only looked at is closed the next morning', page.is_hidden('#session') and 'LEGS' in page.inner_text('#today-card').upper(), page.inner_text('#today-card') if page.is_visible('#today-card') else 'still open')
        check('nothing was logged', logged(be) == [], logged(be))
    session_ok(pw, be, s2, 'only looked at', width=390, clock=at(TUE + 'T21:00:00'))

    # ---- 3. a late workout goes on past midnight; the phone is looked at once after that; the next morning it is over
    be = seed()
    def s3(page):
        start_workout(page); log_set(page, 'bench_1', 60, 8); until(lambda: logged(be) == [TUE])
        sleep_to(page, WED + 'T00:05:00')
        check('five past twelve: the workout is still open, and says which day it is', page.is_visible('#session') and page.is_visible('#sb-date') and '22 Dec' in page.inner_text('#sb-date'), page.inner_text('#sbar'))
        log_set(page, 'bench_2', 60, 8)
        check('a set after midnight belongs to that workout', until(lambda: 'bench_2' in doc(be, 'yc/sessions/' + TUE)['sets']) and logged(be) == [TUE], logged(be))
        sleep_to(page, WED + 'T08:00:00')
        check('in the morning it is over', page.is_hidden('#session') and 'LEGS' in page.inner_text('#today-card').upper())
        check('and finished', until(lambda: doc(be, 'yc/sessions/' + TUE).get('finished_at')))
    session_ok(pw, be, s3, 'past midnight', width=390, clock=at(TUE + 'T23:50:00'))

    # ---- 4. opened just before midnight, first set after it: it is not closed under your hands
    be = seed()
    def s4(page):
        start_workout(page); sleep_to(page, WED + 'T00:05:00')
        check('opened a quarter of an hour ago: still open, with its date', page.is_visible('#session') and '22 Dec' in page.inner_text('#sb-date'))
        page.fill('#f-bench_1-load', '62.5'); page.wait_for_timeout(700)
        sleep_to(page, WED + 'T08:00:00')
        check('numbers that were typed and not ticked are not thrown away', page.is_visible('#session') and page.input_value('#f-bench_1-load') == '62.5' and page.is_visible('#sb-date'))
    session_ok(pw, be, s4, 'just before midnight', width=390, clock=at(TUE + 'T23:50:00'))

    # ---- 5. Food: today is today
    be = seed()
    def s5(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-body', state='visible')
        check('Food is on today', page.inner_text('#fd-date').lower() == 'today')
        sleep_to(page, WED + 'T07:30:00')
        check('the next morning Food is still on today, and that is Wednesday', page.inner_text('#fd-date').lower() == 'today' and page.is_disabled('#fd-next'))
        page.click('#fd-prev'); check('with yesterday one back', page.inner_text('#fd-date').lower() == 'yesterday')
        sleep_to(page, '2026-12-24T07:30:00')
        check('a day you picked yourself stays', '22' in page.inner_text('#fd-date'), page.inner_text('#fd-date'))
    session_ok(pw, be, s5, 'food', width=390, clock=at(TUE + 'T22:30:00'))

    # ---- 6. a screen that stays on: midnight itself
    be = seed()
    def s6(page):
        on_train(page)
        page.clock.set_system_time(at(WED + 'T00:00:30')); page.clock.run_for(61000)
        check('a screen that stays on goes to the new day by itself', until(lambda: 'LEGS' in page.inner_text('#today-card').upper()), page.inner_text('#today-card'))
        plan_page(page)
        check('and so does the week', until(lambda: 'WED' in page.inner_text('.wk-day.is-today').upper()), page.inner_text('.wk-day.is-today'))
    session_ok(pw, be, s6, 'midnight', width=390, clock=at(TUE + 'T23:59:00'))
done()
