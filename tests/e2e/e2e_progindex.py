"""Progress, 10 Dec: an index under the top bar jumps to each section and marks the one you are in; Sets per muscle is a table with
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

IDX = "[...document.querySelectorAll('#p-index .pi-b')].map((b) => [b.dataset.to, b.getAttribute('aria-current') === 'true'])"

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        page.goto(BASE); page.wait_for_timeout(800)
        open_tab(page, 'progress'); page.wait_for_selector('#p-mus-sec', state='visible', timeout=8000); page.wait_for_timeout(400)
        idx = page.evaluate(IDX)
        check('the index lists the sections that are there, in page order', [i[0] for i in idx] == ['p-body-sec', 'p-lifts-sec', 'p-days-sec', 'p-vol-sec', 'p-mus-sec', 'p-log'], idx)
        check('at the top, the first one is marked', idx[0][1] and not any(i[1] for i in idx[1:]), idx)
        check('every chip is 44 px high', all(h >= 44 for h in page.evaluate("[...document.querySelectorAll('#p-index .pi-b')].map((b) => b.getBoundingClientRect().height)")))
        page.click('.pi-b[data-to="p-mus-sec"]')
        top = lambda sel: page.evaluate("document.querySelector('%s').getBoundingClientRect().top" % sel)
        bar = lambda: page.evaluate("document.querySelector('#p-index').getBoundingClientRect().bottom")
        check('a tap scrolls to the section, just under the index', until(lambda: abs(top('#p-mus-sec') - bar() - 8) <= 3 or page.evaluate('innerHeight + scrollY >= document.documentElement.scrollHeight - 2')), (top('#p-mus-sec'), bar()))
        check('the index stays on screen', 0 <= page.evaluate("document.querySelector('#p-index').getBoundingClientRect().top") <= 120)
        check('and marks the tapped section', until(lambda: dict(page.evaluate(IDX)).get('p-mus-sec')), page.evaluate(IDX))
        page.click('.pi-b[data-to="p-log"]')
        check('the workout log opens when you jump to it', until(lambda: page.evaluate("document.querySelector('#p-log').open")))
        page.evaluate('scrollTo(0, 0)')
        check('scrolling back up marks the first section again', until(lambda: page.evaluate(IDX)[0][1]), page.evaluate(IDX))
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
        check('German: the index and the table are translated', 'Sätze pro Muskel' in page.text_content('#p-index') and 'Muskel' in page.text_content('#p-mus thead'), page.text_content('#p-index'))
    session_ok(pw, be, s2, 'de', width=390, lang='de')
    no_outside_requests()
done()
