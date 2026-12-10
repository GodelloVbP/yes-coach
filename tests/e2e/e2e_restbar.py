"""The rest timer takes you back to the exercise it was started on: from another exercise, another tab, or after stepping out of the day."""
from harness import *

def seed(be):
    seed_root(be)
    seed_push_day(be)

def open_day(page):
    start_workout(page, button='text=Start Push day', ready='#sess-chips')

with browse() as pw:
    be = Backend(); seed(be)
    def phone(page):
        open_day(page)
        log_set(page, 'bench_1', 60, 8)
        check('ticking a set starts the rest bar', until(lambda: vis(page, '#restbar')))
        check('the bar is a button', page.evaluate("document.querySelector('#rest-go').tagName") == 'BUTTON')

        # 1. from another exercise
        page.click("#rest-next:visible, #focus-next:visible")
        check('moved on to the next exercise', vis(page, '#f-row_1-load') and not vis(page, '#f-bench_2-load'))
        page.click('#rest-go')
        check('tapping the timer returns to the exercise it was for', until(lambda: vis(page, '#f-bench_2-load') and not vis(page, '#f-row_1-load')))
        check('the chip follows', page.locator('.fchip >> nth=0').get_attribute('aria-current') == 'true')
        check('the timer keeps running', vis(page, '#restbar'))

        # 2. from another tab
        page.click('.fchip >> nth=1')
        page.click('#sb-back')
        page.click('#tabs-nav [data-view="plan"]')
        check('on the Plan tab the timer is still there', until(lambda: vis(page, '#restbar') and not vis(page, '#f-bench_2-load')))
        page.click('#rest-go')
        check('from another tab: back on the day, on that exercise', until(lambda: vis(page, '#f-bench_2-load') and not vis(page, '#f-row_1-load')))

        # 3. after stepping out of the day with Back
        page.click('#sb-back')
        check('after Back the Resume pill and the timer show', until(lambda: vis(page, '#resume-btn') and vis(page, '#restbar')))
        page.click('#rest-go')
        check('from the pill screen: back on the exercise', until(lambda: vis(page, '#f-bench_2-load') and not vis(page, '#resume-btn')))

        # 4. survives a reload
        settled(page); page.reload()
        until(lambda: page.is_visible('#resume-btn') or page.is_visible('#f-bench_1-load'), 10)
        check('the timer is restored after a reload', until(lambda: vis(page, '#restbar'), 10))
        if page.is_visible('#resume-btn'):
            page.click('#rest-go')
            check('after a reload it still knows the exercise', until(lambda: vis(page, '#f-bench_2-load'), 10))
        check('no horizontal overflow', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, phone, 'phone', width=390)
    no_outside_requests()
done()
