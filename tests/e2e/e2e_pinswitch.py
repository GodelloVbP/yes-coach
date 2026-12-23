"""kg is the standard for machines and cables; the "…" menu on the workout card offers pin (and back), for every day with that exercise.
It is a choice under Measure."""
import re
from harness import *

def offers(card):
    """What the open menu lets you measure in instead, in small letters. This opens the Measure box."""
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
        card.locator('.ex-measure-box button', has_text='Pin').click()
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
    # in lb the number on the stack is lb: "Use lb" keeps it on screen and stores it in kg, and Undo puts the pin back
    LB = 0.45359237
    for unit, load in (('lb', 120), ('kg', 12)):
        be = Backend(); seed_root(be, settings={'weight_unit': unit})
        seed_exercise(be, 'pd', 'Lat machine', 'Back', 'stack')
        seed_template(be, 'a', 'Pull', [item('pd', 1, 2)], weekday=WEEKDAY)
        def s2(page):
            start_workout(page, 'pd', 'text=Start Pull', 400)
            log_set(page, 'pd_1', load, 10)
            until(lambda: stored_set(be, 'pd_1').get('load') == load)
            page.locator('.pf-kg:visible').first.click()
            want = load * LB if unit == 'lb' else load
            st = lambda: stored_set(be, 'pd_1')
            check('Use %s: the ticked set is stored as %s %s' % (unit, load, unit), until(lambda: st().get('unit') == 'kg:total' and abs(st()['load'] - want) < 1e-9), st())
            check('and still reads %s' % load, page.input_value('#f-pd_1-load') == str(load), page.input_value('#f-pd_1-load'))
            page.locator('.toast button', has_text=re.compile('undo', re.I)).first.click()
            check('Undo: the pin number is back', until(lambda: st().get('unit') == 'stack' and st()['load'] == load and page.input_value('#f-pd_1-load') == str(load)), (st(), page.input_value('#f-pd_1-load')))
        session_ok(pw, be, s2, 'use ' + unit, width=390)
    no_outside_requests()
done()
