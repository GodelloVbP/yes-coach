"""The Train page: the week as seven blocks, the day sheet under them (start, move, remove, add a day to a rest day)."""
from harness import *

T = datetime.date.today().weekday()  # index of today in the week
N = (T + 1) % 7                     # the day after (the Pull day), may wrap into the same week from Monday
FREE = next(i for i in range(7) if i not in (T, N))  # an empty day in the week
DOW = WEEKDAYS
def date_at(i): return days_ago(T - i)

def seed(be):
    seed_root(be)
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'push', 'Push day', [item('bench')], weekday=DOW[T])
    seed_template(be, 'legs', 'Legs day', [item('bench')], order=2, kind='Legs', focus='Legs', weekday=DOW[N])

def week_doc(be): return doc(be, 'yc/weeks/' + date_at(0)) or {}

def blk(page, i): return page.locator('.wk-blk[data-date="%s"]' % date_at(i))
def planned(page, i): return 'drag' in (blk(page, i).get_attribute('class') or '')

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        page.wait_for_selector('#wk-rows .wk-blk', timeout=8000)
        check('seven blocks', page.locator('.wk-blk').count() == 7, page.locator('.wk-blk').count())
        check('today is selected and its sheet names the day', blk(page, T).get_attribute('aria-pressed') == 'true' and 'Push day' in page.text_content('#wk-sheet'), page.text_content('#wk-sheet'))
        check('planned days are marked', planned(page, T) and planned(page, N) and not planned(page, FREE))
        check('a block says what is on it', 'Planned: Push day' in (blk(page, T).get_attribute('aria-label') or ''), blk(page, T).get_attribute('aria-label'))
        blk(page, N).click()
        check('tapping a day shows its sheet', blk(page, N).get_attribute('aria-pressed') == 'true' and 'Legs day' in page.text_content('#wk-sheet') and 'Push day' not in page.evaluate("(() => { const c = document.querySelector('#wk-sheet').cloneNode(true); c.querySelectorAll('select').forEach((x) => x.remove()); return c.textContent; })()"))
        # move
        page.select_option('#wk-sheet select', date_at(FREE))
        check('moving puts the day on the new date', until(lambda: planned(page, FREE) and not planned(page, N)))
        check('the move is saved in the week', until(lambda: (week_doc(be).get('moves') or {}).get('legs@' + DOW[N]) == date_at(FREE) or date_at(FREE) in (week_doc(be).get('moves') or {}).values()), week_doc(be))
        # remove, with a confirm
        blk(page, FREE).click(); page.click('#wk-sheet .wk-remove')
        check('removing asks first', page.is_visible('#wk-sheet .confirm'))
        page.click('#wk-sheet .confirm >> text=Keep')
        check('keeping leaves the day', planned(page, FREE))
        page.click('#wk-sheet .wk-remove'); page.click('#wk-sheet .confirm button.danger')
        check('confirming removes it from the week', until(lambda: not planned(page, FREE)))
        # a rest day takes a training day
        blk(page, FREE).click()
        check('a rest day says so', 'Rest' in page.text_content('#wk-sheet'))
        page.select_option('#wk-sheet select', 'push')
        check('adding puts a day on the empty date', until(lambda: planned(page, FREE)) and 'Push day' in page.text_content('#wk-sheet'))
        # start from the sheet
        page.click('#wk-sheet .wk-start')
        page.wait_for_selector('#f-bench_1-load', state='visible', timeout=6000)
        check('Start day opens the session', page.is_visible('#sbar'))
    session_ok(pw, be, s1, 'train, phone', width=390)

    be = Backend(); seed(be)
    def s2(page):
        page.wait_for_selector('#wk-rows .wk-blk', timeout=8000)
        page.click('#wk-next'); page.wait_for_timeout(300)
        check('next week: no block marked today and a sheet shows', page.locator('.wk-blk[aria-pressed=true]').count() == 1 and page.locator('.wk-day.is-today').count() == 0)
        page.click('#wk-prev'); page.wait_for_timeout(300)
        check('back: today is selected again', blk(page, T).get_attribute('aria-pressed') == 'true')
        check('wide: no horizontal overflow', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        check('blocks are tap-sized', page.evaluate("[...document.querySelectorAll('.wk-blk')].every(b => b.getBoundingClientRect().height >= 44)"))
    session_ok(pw, be, s2, 'train, wide', width=1280)
    no_outside_requests()
done()
