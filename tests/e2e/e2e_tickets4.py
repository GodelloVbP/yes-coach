"""Tickets of 6 and 7 Dec: on a touch screen the bars at the bottom stay under the keyboard (any text field, Feedback too); an added
exercise goes right after the one you are on; a set changed after its tick shows no "updated" label that the next tick box covers;
the exercise list sticks under the session header; Why and Step stay once every set is ticked."""
from harness import *

COARSE = "(() => { const mm = window.matchMedia.bind(window); window.matchMedia = (q) => /pointer:\\s*coarse/.test(q) ? mm('(min-width: 0px)') : mm(q); })()"

def seed(be):
    seed_root(be)
    seed_push_day(be)
    seed_exercise(be, 'fly', 'Cable fly', 'Chest')

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        page.add_init_script(COARSE)
        page.goto(BASE); page.wait_for_timeout(800)
        open_tab(page, 'feedback'); page.wait_for_selector('#v-feedback #tk', state='visible')
        check('the tab bar shows before typing', page.is_visible('.mainnav'))
        page.click('#tk .tk-type[data-type=feedback]')
        page.locator('#tk form textarea').first.focus()
        check('Feedback: typing hides the tab bar', until(lambda: not page.is_visible('.mainnav')))
        page.evaluate('document.activeElement.blur()')
        check('and it comes back after', until(lambda: page.is_visible('.mainnav')))
    session_ok(pw, be, s1, 'keyboard', width=390)

    be = Backend(); seed(be)
    def s2(page):
        page.goto(BASE); page.wait_for_timeout(800)
        open_tab(page, 'feedback'); page.wait_for_selector('#v-feedback #tk', state='visible')
        page.click('#tk .tk-type[data-type=feedback]'); page.locator('#tk form textarea').first.focus(); page.wait_for_timeout(300)
        check('with a mouse and keyboard the tab bar stays', page.is_visible('.mainnav'))
    session_ok(pw, be, s2, 'desktop-ish', width=390)

    be = Backend(); seed(be)
    def s3(page):
        start_workout(page)
        names = lambda: [t.strip().split('\n')[0].lower() for t in page.locator('.fchip').all_inner_texts()]
        check('three exercises, Bench first', [n[:3] for n in names()] == ['ben', 'row', 'cur'], names())
        page.click('.fold-note'); page.wait_for_timeout(400); page.evaluate('document.activeElement.blur()')  # open, so that the page is long enough to scroll
        page.mouse.wheel(0, 600); page.wait_for_timeout(600)
        g = page.evaluate("(() => { const c = document.querySelector('.chips-wrap').getBoundingClientRect(), s = document.querySelector('#stick').getBoundingClientRect(); return { chips: c.top, head: s.bottom, y: scrollY }; })()")
        check('scrolled down, the exercise list sticks under the header, not behind it', g['y'] > 100 and g['chips'] >= g['head'] - 1, g)
        page.evaluate('scrollTo(0, 0)'); page.wait_for_timeout(300)
        page.get_by_role('button', name='Add exercise').first.click(); page.fill('.pk-search', 'cable fly')
        page.locator('.pk-item:has-text("Cable fly") .pk-go').first.click()
        check('an added exercise goes right after the one you are on', until(lambda: [n[:3] for n in names()] == ['ben', 'cab', 'row', 'cur']), names())
        check('and the order is stored for today', until(lambda: ((doc(be, 'yc/sessions/' + TODAY) or {}).get('order') or [])[:2] == ['bench', 'fly']), doc(be, 'yc/sessions/' + TODAY))
    session_ok(pw, be, s3, 'insert', width=390)

    be = Backend(); seed(be)
    def s4(page):
        start_workout(page)
        log_set(page, 'bench_1', 60, 8); page.wait_for_timeout(400)
        page.fill('#f-bench_1-reps', '9'); page.locator('#f-bench_1-reps').blur()
        check('the change is stored', until(lambda: stored_set(be, 'bench_1').get('reps') == 9), stored_set(be, 'bench_1'))
        check('no "updated" label under the tick', page.locator('.set .upd').count() == 0)
    session_ok(pw, be, s4, 'corrected', width=390)

    be = Backend(); seed(be)
    seed_session(be, days_ago(7), {'bench_%d' % n: work_set('bench', n, 8, 60) for n in (1, 2, 3)})
    def s5(page):
        start_workout(page)
        for n in (1, 2, 3): log_set(page, 'bench_%d' % n, 62.5, 8); page.wait_for_timeout(250)
        card = page.locator('.ex:not(.off)').first
        check('all sets ticked: Why stays on the card', until(lambda: card.locator('.ex-sug-why').is_visible()), card.inner_text())
        card.locator('.ex-menu-btn').click()
        check('and Step stays in its menu', until(lambda: card.locator('.ex-sug-step').is_visible()), card.locator('.ex-menu').inner_text())
    session_ok(pw, be, s5, 'all ticked', width=390)
    no_outside_requests()
done()
