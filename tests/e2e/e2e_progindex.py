"""Progress in three parts, each with its own sentence and its own sections; Sets per muscle is a table with
every other row tinted and the numbers lined up; a low number has an arrow as well as red; the note about the table is in
Simplified Technical English, under the table, folded shut."""
from harness import *

def seed(be):
    seed_root(be)
    seed_push_day(be)
    seed_exercise(be, 'squat', 'Squat', 'Quads')
    for d in range(2, 28, 3):
        sets = {'bench_%d' % n: work_set('bench', n, 8, 60) for n in (1, 2, 3)}
        sets.update({'row_%d' % n: work_set('row', n, 10, 50) for n in (1, 2, 3, 4)})
        sets['squat_1'] = work_set('squat', 1, 5, 100)
        seed_session(be, days_ago(d), sets)

def tabs(page):
    seen = lambda: [k for k in ('p-lifts-sec', 'p-mus-sec', 'p-body-sec', 'p-wk', 'p-days-sec', 'p-vol-sec', 'p-log') if vis(page, '#' + k)]
    check('Lifts: the lifts and the sets per muscle', seen() == ['p-lifts-sec', 'p-mus-sec'], seen())
    check('every tab is 44 px high', all(h >= 44 for h in page.evaluate("[...document.querySelectorAll('#p-tabs .seg-b')].map((b) => b.getBoundingClientRect().height)")))
    prog_tab(page, 'body')
    check('Body weight: only that', seen() == ['p-body-sec'] and not vis(page, '#ptabs'), seen())
    prog_tab(page, 'days')
    check('Workouts: the workouts, the days, the volume and the log', seen() == ['p-wk', 'p-days-sec', 'p-vol-sec', 'p-log'], seen())
    check('with how many there were', page.inner_text('#p-say').lower() == '9 workouts in the past month', page.inner_text('#p-say'))
    check('newest first', page.locator('#p-wk .slab').count() == 9 and str(int(days_ago(2)[8:])) in page.locator('#p-wk .slab .sl-d').first.inner_text(), page.locator('#p-wk .slab').first.inner_text())
    page.locator('#p-wk .slab').first.click()
    check('a tap opens that workout', until(lambda: vis(page, '#session') and vis(page, '#sb-date')))
    page.click('#sb-back'); open_tab(page, 'progress')
    check('the part you were on stays', until(lambda: vis(page, '#p-wk')))
    page.locator('#ptabs .seg-b', has_text='Quads' if page.locator('#ptabs .seg-b', has_text='Quads').count() else 'Legs').click()
    check('the body part filter works here too', until(lambda: page.locator('#p-wk .slab').count() == 9))
    page.locator('#ptabs .seg-b').first.click(); prog_tab(page, 'lifts'); page.wait_for_selector('#p-mus-sec', state='visible')

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        page.goto(BASE); page.wait_for_timeout(800)
        open_tab(page, 'progress'); page.wait_for_selector('#p-mus-sec', state='visible', timeout=8000); page.wait_for_timeout(400)
        tabs(page)
        # the table
        heads = [t.strip().lower() for t in page.locator('#p-mus thead th').all_inner_texts()]
        check('a table with Muscle, Sets each week and Range', heads == ['muscle', 'sets each week', 'range'], heads)
        bg = page.evaluate("[...document.querySelectorAll('#p-mus tbody tr')].slice(0, 2).map((r) => getComputedStyle(r).backgroundColor)")
        check('every other row has another colour', len(bg) == 2 and bg[0] != bg[1], bg)
        xs = page.evaluate("[...document.querySelectorAll('#p-mus tbody td.num b')].map((b) => Math.round(b.getBoundingClientRect().right))")
        check('the numbers line up on the right', len(set(xs)) == 1, xs)
        low = page.locator('#p-mus tbody tr.low')
        check('a low number has an arrow too, and words for a screen reader', low.count() > 0 and low.first.locator('.mus-dn').inner_text() == '↓' and 'below the range' in low.first.locator('.sr-only').text_content().lower())
        # the note
        top = lambda sel: page.evaluate("document.querySelector('%s').getBoundingClientRect().top" % sel)
        check('the note sits under the table', top('#mus-about') > top('#p-mus'))
        check('and is folded shut', not page.evaluate("document.querySelector('#mus-about').open") and not page.locator('#mus-note').is_visible())
        page.click('#mus-about summary')
        lines = [t.strip() for t in page.locator('#mus-note p').all_inner_texts()]
        check('open: one short sentence per fact (STE100: 20 words at most)', len(lines) == 6 and all(len(l.split()) <= 20 for l in lines), lines)
        check('it names the period', 'The numbers are for the past month.' in lines, lines)
    session_ok(pw, be, s1, width=390)

    be = Backend(); seed(be)
    def s2(page):
        page.goto(BASE); page.wait_for_timeout(800)
        open_tab(page, 'progress'); page.wait_for_selector('#p-mus-sec', state='visible', timeout=8000); page.wait_for_timeout(400)
        check('German: the index and the table are translated', ('Körpergewicht' in page.text_content('#p-tabs')) and 'Muskel' in page.text_content('#p-mus thead'), page.text_content('#p-tabs'))
    session_ok(pw, be, s2, 'de', width=390, lang='de')
    no_outside_requests()
done()
