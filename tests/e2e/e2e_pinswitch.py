"""kg is the standard for machines and cables; the "…" menu on the workout card offers pin (and back), for every day with that exercise.
In the old menus that is an item of its own; in the new ones it is a choice under Measure."""
from harness import *

def offers(card):
    """What the open menu lets you measure in instead, in small letters. In the new menus this opens the Measure box."""
    if OLD_MENUS: return [card.locator('.ex-pin').inner_text().lower().replace('use ', '').replace(' instead', '')] if card.locator('.ex-pin').count() else []
    card.locator('.ex-measure').click(); card.locator('.ex-measure-box').wait_for(state='visible')
    return [t.strip().lower() for t in card.locator('.ex-measure-box button:not(.confirm-keep)').all_inner_texts()]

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
        card.locator('.ex-menu-btn').click()
        o = offers(card); check('a kg cable exercise offers pin', 'pin' in o, o)
        if OLD_MENUS: card.locator('.ex-pin').click(); card.locator('.ex-pin-box .go, .ex-pin-box button:has-text("Switch")').first.click()
        else: card.locator('.ex-measure-box button', has_text='Pin').click()
        check('Switch stores pin for the exercise', until(lambda: (doc(be, 'yc/exercises/cab') or {}).get('unit') == 'stack'), doc(be, 'yc/exercises/cab'))
        page.locator('.fchip').nth(1).click(); page.wait_for_timeout(300)
        card = page.locator('.ex:not(.off)').first
        card.locator('.ex-menu-btn').click()
        o = offers(card); check('a pin exercise offers kg', 'kg' in o, o)
        page.locator('.fchip').nth(2).click(); page.wait_for_timeout(300)
        card = page.locator('.ex:not(.off)').first
        card.locator('.ex-menu-btn').click()
        plates = card.locator('.ex-plates').is_visible(); o = offers(card)
        check('a barbell exercise has no pin switch', 'pin' not in o and plates, (o, plates))
    session_ok(pw, be, s1, width=390)
    no_outside_requests()
done()
