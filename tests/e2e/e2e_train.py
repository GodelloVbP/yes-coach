"""The week: seven days, what is in an open day (start, move, remove), a workout on a rest day."""
from harness import *

CLOCK = datetime.datetime(2026, 12, 16, 10, 0)  # a Wednesday, so the days after it are still ahead and in the same week
T, N, FREE = 2, 3, 4  # today, the day after (Legs day), and an empty day still ahead
DOW = WEEKDAYS
def date_at(i): return (CLOCK.date() + datetime.timedelta(days=i - T)).isoformat()

def seed(be):
    seed_root(be)
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'push', 'Push day', [item('bench')], weekday=DOW[T])
    seed_template(be, 'legs', 'Legs day', [item('bench')], order=2, kind='Legs', focus='Legs', weekday=DOW[N])

def week_doc(be): return doc(be, 'yc/weeks/' + date_at(0)) or {}

def blk(page, i): return day_bar(page, date_at(i))
def is_open(page, i): return blk(page, i).get_attribute('aria-expanded' if LOOK2 else 'aria-pressed') == 'true'
def planned(page, i): return 'drag' in (blk(page, i).get_attribute('class') or '')

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        on_week(page)
        check('seven blocks', page.locator('.wk-blk').count() == 7, page.locator('.wk-blk').count())
        if LOOK2:
            check('no day is open yet, and today is marked', page.locator('.wk-blk[aria-expanded=true]').count() == 0 and page.locator('.wk-day.is-today').get_attribute('data-date') == date_at(T))
            day_open(page, date_at(T))
        check('today is selected and its sheet names the day', is_open(page, T) and 'Push day' in page.text_content('#wk-sheet'), page.text_content('#wk-sheet'))
        if LOOK2:  # the exercises of an open day are changed right there; Undo also works when the day is closed again
            exs = lambda: [x['ex'] for x in doc(be, 'yc/templates/push')['items']]
            page.click('#wk-sheet .pw-tap'); page.click('#ed-remove-0')
            check('an exercise can be taken out in the open day', until(lambda: exs() == []) and page.locator('#wk-sheet .pw-tap').count() == 0, exs())
            blk(page, T).click(); page.click('#toast-undo')
            check('Undo puts it back, also with the day closed', until(lambda: exs() == ['bench']) and day_open(page, date_at(T)).locator('.pw-tap').count() == 1, exs())
        check('planned days are marked', planned(page, T) and planned(page, N) and not planned(page, FREE))
        check('a block says what is on it', 'Planned: Push day' in (blk(page, T).get_attribute('aria-label') or ''), blk(page, T).get_attribute('aria-label'))
        blk(page, N).click()
        check('tapping a day shows its sheet', is_open(page, N) and not is_open(page, T) and 'Legs day' in page.text_content('#wk-sheet') and 'Push day' not in page.evaluate("(() => { const c = document.querySelector('#wk-sheet').cloneNode(true); c.querySelectorAll('select').forEach((x) => x.remove()); return c.textContent; })()"))
        # move
        day_move(page, date_at(N), date_at(FREE))
        check('moving puts the day on the new date', until(lambda: planned(page, FREE) and not planned(page, N)))
        if LOOK2: check('and the focus is on that day', until(lambda: page.evaluate('document.activeElement.dataset.date') == date_at(FREE)), page.evaluate('document.activeElement.outerHTML')[:120])
        check('the move is saved in the week', until(lambda: (week_doc(be).get('moves') or {}).get('legs@' + DOW[N]) == date_at(FREE) or date_at(FREE) in (week_doc(be).get('moves') or {}).values()), week_doc(be))
        # remove: the old look asks first; the new one does it at once, says so and can take it back
        day_open(page, date_at(FREE)).locator('.wk-remove').click()
        if LOOK2:
            check('removing says what happened', until(lambda: 'No Legs day this time.' in page.inner_text('#toast')), page.inner_text('#toast'))
            page.click('#toast-undo')
            check('Undo puts the day back', until(lambda: planned(page, FREE) and 'Legs day' in blk(page, FREE).get_attribute('aria-label')))
            day_open(page, date_at(FREE)).locator('.wk-remove').click()
        else:
            check('removing asks first', page.is_visible('#wk-sheet .confirm'))
            page.click('#wk-sheet .confirm >> text=Keep')
            check('keeping leaves the day', planned(page, FREE))
            page.click('#wk-sheet .wk-remove'); page.click('#wk-sheet .confirm button.danger')
        check('confirming removes it from the week', until(lambda: not planned(page, FREE)))
        # a rest day takes a training day
        if not LOOK2: blk(page, FREE).click()
        check('a rest day says so', 'Rest' in (blk(page, FREE) if LOOK2 else page.locator('#wk-sheet')).text_content())
        day_add(page, date_at(FREE), 'Push day')
        check('adding puts a day on the empty date', until(lambda: planned(page, FREE)) and 'Push day' in (blk(page, FREE) if LOOK2 else page.locator('#wk-sheet')).text_content())
        # start from the sheet; in the new look a day still ahead has no Start
        if LOOK2:
            check('a day still ahead has no Start', day_open(page, date_at(FREE)).locator('.wk-start').count() == 0)
            day_open(page, date_at(T))
        page.click('#wk-sheet .wk-start')
        page.wait_for_selector('#f-bench_1-load', state='visible', timeout=6000)
        check('Start day opens the session', page.is_visible('#sbar'))
    session_ok(pw, be, s1, 'train, phone', width=390, clock=CLOCK)

    be = Backend(); seed(be)
    def s2(page):
        on_week(page)
        if LOOK2: day_open(page, date_at(T))
        page.click('#wk-next'); page.wait_for_timeout(300)
        if LOOK2: check('next week: no day marked today, and the open day is closed', page.locator('.wk-day').count() == 7 and page.locator('.wk-day.is-today').count() == 0 and page.is_hidden('#wk-sheet'))
        else: check('next week: no block marked today and a sheet shows', page.locator('.wk-blk[aria-pressed=true]').count() == 1 and page.locator('.wk-day.is-today').count() == 0)
        page.click('#wk-prev'); page.wait_for_timeout(300)
        if LOOK2: check('back: today is marked again', page.locator('.wk-day.is-today').get_attribute('data-date') == date_at(T))
        else: check('back: today is selected again', is_open(page, T))
        check('wide: no horizontal overflow', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        check('blocks are tap-sized', page.evaluate("[...document.querySelectorAll('.wk-blk')].every(b => b.getBoundingClientRect().height >= 44)"))
    session_ok(pw, be, s2, 'train, wide', width=1280, clock=CLOCK)
    no_outside_requests()
done()
