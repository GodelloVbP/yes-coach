"""Changing a place in the rotation to another workout, and spreading a workout that now comes twice in a row. Removing a workout takes it out of the week."""
from harness import *

EX = {'squat': ('Squat', 'Legs'), 'bench': ('Bench press', 'Chest')}

def seed(be, order=('legs', 'upper', 'legs')):
    seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Wed', 'Fri'], 'per_week': 3, 'rotation': list(order)})
    for k, (nm, g) in EX.items():
        seed_exercise(be, k, nm, g)
    for i, (tid, nm, ex) in enumerate((('legs', 'Legs', 'squat'), ('upper', 'Upper', 'bench'), ('core', 'Core', 'bench'))):
        seed_template(be, tid, nm, [item(ex, 1, 3, '8 to 12', '2026-10-01')], order=i, kind='Other', focus='')

def sched(be): return root_data(be)['schedule']

def plan(page):
    on_train(page, '#today-card')
    if LOOK2: plan_page(page, 'days'); page.wait_for_selector('#pw-board .slab', timeout=6000); return
    page.click('.mainnav [data-view="plan"]'); page.wait_for_selector('.pw-board .pw-card', timeout=6000); page.wait_for_timeout(300)

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        plan(page)
        check('Legs, Upper, Legs: nothing to spread', page.locator('#pw-repeat').count() == 0)
        if LOOK2: page.click('#pw-board .slab >> nth=0'); page.click('.sheet #pw-other'); pick_slab(page, 'Upper')
        else:
            page.click('.pw-card >> nth=0 >> .pw-more-btn')  # the change-to select is in the card's menu
            page.select_option('select[aria-label="Change number 1 in your order to another day"]', 'upper')
        check('the first place is now Upper', until(lambda: sched(be)['rotation'] == ['upper', 'upper', 'legs']), sched(be))
        check('3 a week and the days are kept', sched(be)['per_week'] == 3 and sched(be)['days'] == ['Mon', 'Wed', 'Fri'])
        check('it says Upper comes twice in a row', until(lambda: page.locator('#pw-repeat').count() == 1 and 'Upper comes twice in a row' in page.inner_text('#pw-repeat')), page.locator('#pw-repeat').count())
        page.click('#pw-repeat button')
        check('one tap spreads them: Upper, Legs, Upper', until(lambda: sched(be)['rotation'] == ['upper', 'legs', 'upper']), sched(be))
        check('the note is gone', until(lambda: page.locator('#pw-repeat').count() == 0))
        check('and it can be undone from the message', page.is_visible('#toast-undo') and 'Order is now Upper, Legs, Upper' in page.text_content('#toast-text'), page.text_content('#toast-text'))
        page.click('#toast-undo')
        check('undo puts the order back', until(lambda: sched(be)['rotation'] == ['upper', 'upper', 'legs']), sched(be))
    session_ok(pw, be, s1, 'swap', width=390)

    be = Backend(); seed(be, order=('legs', 'legs', 'upper', 'upper'))
    def s2(page):
        plan(page)
        check('two pairs: both named', 'Legs and Upper come twice in a row' in page.inner_text('#pw-repeat'), page.inner_text('#pw-repeat'))
        page.click('#pw-repeat button')
        check('legs, upper, legs, upper', until(lambda: sched(be)['rotation'] == ['legs', 'upper', 'legs', 'upper']), sched(be))
    session_ok(pw, be, s2, 'pairs', width=390)

    be = Backend(); seed(be, order=('legs', 'legs'))
    def s3(page):
        plan(page)
        check('nothing to spread with one workout: no note', page.locator('#pw-repeat').count() == 0)
    session_ok(pw, be, s3, 'single', width=390)

    be = Backend(); seed(be)
    def s4(page):
        plan(page)
        plan_workout(page, 'Upper'); page.wait_for_selector('#ed-delete', timeout=5000)
        page.click('#ed-delete'); page.wait_for_selector('#ed-delete.pop'); page.click('#ed-delete')
        check('deleting a workout takes it out of the order', until(lambda: sched(be)['rotation'] == ['legs', 'legs']), sched(be))
    session_ok(pw, be, s4, 'delete', width=390)

    be = Backend(); seed(be)
    root_data(be)['schedule'] = {'enabled': True, 'mode': 'fixed', 'week': {'Mon': 'legs', 'Wed': 'upper', 'Fri': 'legs', 'Tue': '', 'Thu': '', 'Sat': '', 'Sun': ''}}
    def s6(page):
        plan(page)
        check('a fixed week has no order to spread: no note and no page error', page.locator('#pw-repeat').count() == 0)
    session_ok(pw, be, s6, 'fixed week', width=390)

    be = Backend(); seed(be, order=('upper', 'upper', 'legs'))
    def s5(page):
        plan(page)
        note = page.inner_text('#pw-repeat')
        check('Dutch: the note is translated', 'twee keer achter elkaar' in note and 'Spreid ze' in note, note)
        if LOOK2:
            page.click('#pw-board .slab >> nth=0')
            check('Dutch: the menu of a place in the order is translated', until(lambda: page.locator('.sheet .gr-t').all_text_contents() == ['Naam, kleur en oefeningen', 'Hier een andere training', 'Omlaag', 'Eruit halen']), page.locator('.sheet .gr-t').all_text_contents())
        else: check('Dutch: the change select is translated', 'Wijzig naar' in page.locator('.pw-board select').first.inner_text(), page.locator('.pw-board select').first.inner_text())  # in the menu, hidden: its text is still there
    session_ok(pw, be, s5, 'nl', width=390, lang='nl')
done()
