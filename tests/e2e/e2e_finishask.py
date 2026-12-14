"""Finish asks first: "Are you sure you are done with your workout?" with the sets not done yet; Keep going, Escape and a tap outside go
back to the workout; Yes finishes and opens the finish screen. Every Finish button asks while sets are open; with every set ticked it
finishes at once."""
import json
from harness import *

def seed(be):
    seed_root(be)
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'a', 'Upper A', [item('bench', 1, 3, '10', target_at='2026-01-01', rest_s=60)], kind='Other', focus='', weekday=WEEKDAY)

def start(page):
    start_workout(page); log_set(page, 'bench_1', 50, 10); page.wait_for_timeout(900)

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        start(page)
        fin = page.locator(".sess-foot .fin-row .skew:visible, #focus-finish:visible").first # resting: the footer's Finish, as the workout bar steps aside
        fin.click()
        check('the question comes up', until(lambda: page.locator('.fin-ask').is_visible()))
        tx = page.locator('.fin-ask').inner_text()
        check('it asks the question', 'Are you sure you are done with your workout?' in tx, tx)
        check('and says what is left: 2 sets', '2 sets are not done yet.' in tx, tx)
        check('the finish screen has not opened', page.locator('.fin').count() == 0)
        page.click('.fin-ask .confirm-keep')
        check('Keep going closes it and stays in the workout', until(lambda: page.locator('.fin-ask').count() == 0) and page.locator('.fin').count() == 0 and page.is_visible('#f-bench_1-load'))
        fin.click(); page.wait_for_selector('.fin-ask'); page.keyboard.press('Escape')
        check('Escape closes it too', until(lambda: page.locator('.fin-ask').count() == 0) and page.locator('.fin').count() == 0)
        fin.click(); page.wait_for_selector('.fin-ask'); page.mouse.click(5, 5)
        check('a tap outside closes it', until(lambda: page.locator('.fin-ask').count() == 0) and page.locator('.fin').count() == 0)
        fin.click(); page.wait_for_selector('.fin-ask'); page.click('#finish-go')
        check('Yes finishes: the finish screen opens', until(lambda: page.locator('.fin').is_visible(), 6))
        check('once', page.locator('.fin-ask').count() == 0)
    session_ok(pw, be, s1, width=390)

    be = Backend(); seed(be)
    def s2(page):
        start(page)
        page.click('#sb-more'); page.click('#m-finish')
        check('the menu Finish asks too', until(lambda: page.locator('.fin-ask').is_visible()))
        page.click('#finish-go'); check('and finishes after Yes', until(lambda: page.locator('.fin').is_visible(), 6))
    session_ok(pw, be, s2, 'menu', width=390)

    # YC-01: every working set ticked finishes at once, with no question; the workout is saved as finished, once
    be = Backend(); seed(be)
    def s3(page):
        start(page)
        for i in (2, 3):
            page.fill('#f-bench_%d-reps' % i, '10'); tick(page, 'bench_%d' % i); page.wait_for_timeout(250)
        page.locator(".sess-foot .fin-row .skew:visible, #focus-finish:visible").first.click()
        check('all sets done: the finish screen opens at once, no question', until(lambda: page.locator('.fin').is_visible(), 6) and page.locator('.fin-ask').count() == 0)
        check('and the workout is stored as finished', until(lambda: (doc(be, 'yc/sessions/' + TODAY) or {}).get('finished_at') is not None))
        writes = [r for r in be.requests if r[3] is not None and 'finished_at' in json.dumps(r[3])]
        check('finished once: one write carries finished_at', len(writes) <= 1, len(writes))
    session_ok(pw, be, s3, 'all done', width=390)

    # the same from the menu: a fully ticked workout does not ask either
    be = Backend(); seed(be)
    def s5(page):
        start(page)
        for i in (2, 3):
            page.fill('#f-bench_%d-reps' % i, '10'); tick(page, 'bench_%d' % i); page.wait_for_timeout(250)
        page.click('#sb-more'); page.click('#m-finish')
        check('menu, all sets done: the finish screen opens at once', until(lambda: page.locator('.fin').is_visible(), 6) and page.locator('.fin-ask').count() == 0)
    session_ok(pw, be, s5, 'menu all done', width=390)

    be = Backend(); seed(be)
    def s4(page):
        start(page); page.locator(".sess-foot .fin-row .skew:visible, #focus-finish:visible").first.click(); page.wait_for_selector('.fin-ask')
        tx = page.locator('.fin-ask').inner_text()
        low = tx.lower()
        check('Dutch: translated', 'weet je zeker dat je klaar bent met je training?' in low and 'ja, afronden' in low and 'doorgaan' in low and '2 sets zijn nog niet klaar' in low, tx)
    session_ok(pw, be, s4, 'nl', width=390, lang='nl')
done()
