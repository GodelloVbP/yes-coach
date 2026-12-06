"""kg is the standard for machines and cables; More on the workout card offers "Use pin instead" (and back), for every day with that exercise."""
from harness import *

with browse() as pw:
    be = Backend()
    seed_root(be)
    seed_exercise(be, 'cab', 'Cable row', 'Back', library_id=None)
    seed_exercise(be, 'pd', 'Lat machine', 'Back', 'stack')
    seed_exercise(be, 'bench', 'Bench press', 'Chest', plates=True)
    seed_template(be, 'a', 'Pull', [item('cab', 1, 2), item('pd', 2, 2), item('bench', 3, 2)], weekday=WEEKDAY)
    def s1(page):
        start_workout(page, 'cab', 'text=Start Pull', 400)
        card = page.locator('.ex:not(.off)').first
        card.locator('.ex-more-btn').click()
        check('a kg cable exercise offers Use pin instead', card.locator('.ex-pin').is_visible() and card.locator('.ex-pin').inner_text().lower() == 'use pin instead', card.locator('.ex-more').inner_text())
        card.locator('.ex-pin').click(); card.locator('.ex-pin-box .go, .ex-pin-box button:has-text("Switch")').first.click()
        check('Switch stores pin for the exercise', until(lambda: (doc(be, 'yc/exercises/cab') or {}).get('unit') == 'stack'), doc(be, 'yc/exercises/cab'))
        page.locator('.fchip').nth(1).click(); page.wait_for_timeout(300)
        card = page.locator('.ex:not(.off)').first
        card.locator('.ex-more-btn').click()
        check('a pin exercise offers Use kg instead', card.locator('.ex-pin').inner_text().lower() == 'use kg instead', card.locator('.ex-more').inner_text())
        page.locator('.fchip').nth(2).click(); page.wait_for_timeout(300)
        card = page.locator('.ex:not(.off)').first
        card.locator('.ex-more-btn').click()
        check('a barbell exercise has no pin switch', card.locator('.ex-pin').count() == 0 and card.locator('.ex-plates').is_visible())
    session_ok(pw, be, s1, width=390)
    no_outside_requests()
done()
