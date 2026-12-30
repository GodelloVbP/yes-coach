"""How to do it, Add exercise and Workout note are one block of bars that open and close. A closed note shows how it starts, and a note
that is being typed or has an answer is never folded away."""
from harness import *

NOTE = 'Slept badly, left knee a bit sore'
def seed(be):
    seed_root(be); seed_exercise(be, 'bench', 'Barbell bench press', library_id='l04'); seed_exercise(be, 'row', 'Row', 'Back')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 2), item('row', 2, 2)], weekday=WEEKDAY)
def start(page): page.click('#btn-start'); page.wait_for_selector('.fold-note'); page.wait_for_timeout(500)
is_open = lambda page, sel: page.get_attribute(sel, 'aria-expanded') == 'true'

with browse() as pw:
    be = Backend(); seed(be)
    def s(page):
        page.set_default_timeout(8000); start(page)
        b = page.evaluate("['.ex:not(.off) .ex-how summary', '.fold-add', '.fold-note'].map((q) => { const r = document.querySelector(q).getBoundingClientRect(); return [r.left, r.width, r.top, r.bottom]; })")
        check('the three bars are as wide and stand right under each other', all(abs(x[0] - b[0][0]) < 1 and abs(x[1] - b[0][1]) < 1 for x in b) and all(0 <= b[i + 1][2] - b[i][3] <= 4 for i in (0, 1)), b)
        check('all closed at the start', not is_open(page, '.fold-add') and not is_open(page, '.fold-note') and page.is_hidden('#note-general') and page.locator('.pk-search:visible').count() == 0)
        page.click('.fold-note'); page.wait_for_timeout(400); page.fill('#note-general', NOTE); page.wait_for_timeout(1100)
        check('open: the note, and no second copy in the bar', page.is_visible('#note-general') and page.text_content('.fold-peek') == '')
        page.click('.fold-note'); page.wait_for_timeout(400)
        check('closed: the bar shows how the note starts', page.is_hidden('#note-general') and page.text_content('.fold-peek') == NOTE, page.text_content('.fold-peek'))
        check('the page is not wider than the screen', page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        page.click('.fold-add'); page.wait_for_selector('.pk-search:visible'); page.fill('.pk-search:visible', 'cable fly'); page.wait_for_timeout(400)
        page.locator('.pk-item:visible .pk-go').first.click(); page.wait_for_timeout(900)
        check('adding an exercise closes the bar', not is_open(page, '.fold-add') and page.locator('.fchip').count() == 3, page.locator('.fchip').count())
        check('and the note is still there', page.text_content('.fold-peek') == NOTE and page.input_value('#note-general') == NOTE)
        page.reload(); page.wait_for_timeout(1500)
        if not page.locator('.fold-note').count(): page.locator('#btn-start, #btn-resume, .t-head ~ button').first.click()
        page.wait_for_selector('.fold-note'); page.wait_for_timeout(600)
        check('after a reload the closed bar shows it too', page.text_content('.fold-peek') == NOTE, page.text_content('.fold-peek'))
    session_ok(pw, be, s, 'bars', width=378)

    be = Backend(); seed(be)
    def d(page): start(page); check('dark, desktop: a bar has the colours of How to do it', page.evaluate("(() => { const c = (q) => { const s = getComputedStyle(document.querySelector(q)); return s.color + s.backgroundColor + s.fontSize; }; return c('.ex:not(.off) .ex-how summary') === c('.fold-note'); })()"))
    session_ok(pw, be, d, 'desktop', width=1280)
done()
