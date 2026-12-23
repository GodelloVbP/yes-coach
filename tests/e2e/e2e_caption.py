"""The panel above the sets (Target, Last time, Why, Cue) says what the sets are set up for (sets x reps at the weight the first set starts with) and how the last session
went, with its date; no stale target date and no separate Next number that differs from the rows."""
from harness import *

BACK = days_ago(5)
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
BACK_TXT = '%d %s' % (int(BACK[8:10]), MON[int(BACK[5:7]) - 1])

def seed(be, history=True, target=''):
    seed_root(be)
    seed_exercise(be, 'row', 'One-handed dumbbell row', 'Back')
    seed_template(be, 'a', 'Upper B', [item('row', 1, 3, '10 per arm', '2026-01-01', 75, target=target)], kind='Other', focus='', weekday=WEEKDAY)
    if history: seed_session(be, BACK, {'row_%d' % n: work_set('row', n, 10, 10) for n in (1, 2, 3)}, 'a')

def big(page):
    page.evaluate("document.documentElement.classList.add('big-text')"); page.wait_for_timeout(100)  # the Last time line shows with big text (the LAST column has it otherwise)

def open_day(page):
    start_workout(page, ex='row', settle=400)

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        open_day(page)
        big(page)
        cap = ' '.join(page.inner_text('.ex-cap').lower().split())
        row = page.input_value('#f-row_1-load')
        if not LOOK2: check('Target: sets x reps at the weight the first row starts with', ('target 3 × 10 per arm @ %s kg' % row) in cap, (cap, row))
        check('the row starts one step up: 12 kg', row == '12', row)
        check('Last time: how it went, then the date', (('last time 10 kg × 10, 10, 10 · %s' if LOOK2 else 'last time 3 × 10 @ 10 kg · %s') % BACK_TXT.lower()) in cap, cap)
        check('no target date and no separate Next', '(1 Jan)' not in cap and 'Next' not in cap, cap)
    session_ok(pw, be, s1, width=390)

    be = Backend(); seed(be, history=False)
    def s2(page):
        open_day(page)
        big(page)
        cap = ' '.join(page.inner_text('.ex-cap').lower().split())
        check('first time: Target without a weight, Last time none yet', '@' not in cap and ('first time.' in cap if LOOK2 else 'target 3 × 10 per arm' in cap and 'last time none yet' in cap), cap)
    session_ok(pw, be, s2, 'first time', width=390)

    be = Backend(); seed(be, history=False, target='14')
    def s3(page):
        open_day(page)
        big(page)
        cap = ' '.join(page.inner_text('.ex-cap').lower().split())
        check('a plan target shows as the weight', (LOOK2 or 'target 3 × 10 per arm @ 14 kg' in cap) and page.input_value('#f-row_1-load') == '14', (cap, page.input_value('#f-row_1-load')))
    session_ok(pw, be, s3, 'target', width=390)

    be = Backend(); seed(be)
    def s4(page):
        open_day(page)
        big(page)
        cap = ' '.join(page.inner_text('.ex-cap').lower().split())
        check('Dutch: Doel and Vorige keer', (LOOK2 or 'doel' in cap) and 'vorige keer' in cap, cap)
        why = page.inner_text('.ex-sug-why')
        check('Dutch: the why line is translated, with its lead in bold', 'reached' not in why and 'last time' not in why and page.locator('.ex-sug-why b').count() == 1 and ':' in why, why)
        if not LOOK2: check('Dutch: the Why label', 'waarom' in page.inner_text('.ex-brief').lower(), page.inner_text('.ex-brief'))
    session_ok(pw, be, s4, 'nl', width=390, lang='nl')
done()
