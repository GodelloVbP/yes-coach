"""The plate calculator: a Plates button on barbell exercises, the plates for a load, the nearest loads, the bar, and the settings."""
from harness import *

def seed(be):
    seed_root(be)
    seed_exercise(be, 'row', 'Barbell row', 'Back', library_id='l092')
    seed_exercise(be, 'crl', 'My own curl', 'Arms')
    seed_template(be, 'pull', 'Pull day', [item('row', 1, 2), item('crl', 2, 2)], kind='Pull', focus='Back', weekday=WEEKDAY)

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        start_workout(page, 'row', 'text=Start Pull day', settle=0)
        check('a barbell exercise has a Plates button', page.locator('.ex:not(.off) .ex-plates').count() == 1)
        page.fill('#f-row_1-load', '100')
        page.click('.ex-plates')
        check('the panel opens with the typed load', page.is_visible('#plates-row') and page.input_value('#pl-total-row') == '100', page.input_value('#pl-total-row'))
        sides = lambda: [t.strip() for t in page.locator('#plates-row .pl-p').all_text_contents()]
        check('100 kg on the 20 kg bar: 25 and 15 a side', sides() == ['25', '15'], sides())
        check('it states the sum', '100 kg' in page.text_content('#plates-row'), page.text_content('#plates-row'))
        page.fill('#pl-total-row', '61')
        check('61 kg cannot be built and says so', until(lambda: 'Your plates cannot make' in page.text_content('#plates-row')), page.text_content('#plates-row'))
        check('it offers the nearest loads', page.locator('#plates-row .pl-near button').count() == 2)
        page.click('#plates-row .pl-near button >> nth=0')
        check('Use sets the load on the set', page.input_value('#f-row_1-load') == '60', page.input_value('#f-row_1-load'))
        check('and the panel shows the plates for it', sides() == ['20'], sides())
        page.click('#plates-row .pl-bars button >> text=15 kg')
        check('a lighter bar changes the plates', until(lambda: sides() == ['20', '2.5']) and '15 kg bar' in page.text_content('#plates-row'), sides())
        page.fill('#pl-total-row', '10')
        check('lighter than the bar is said', until(lambda: 'lighter than' in page.text_content('#plates-row').lower()), page.text_content('#plates-row'))
        # the other exercise is not a barbell
        page.click('.fchip >> nth=1')
        check('an exercise that is not a barbell has no button', page.locator('#plates-crl').count() == 0)
    session_ok(pw, be, s1, 'plates', width=390)

    be = Backend(); seed(be)
    def s2(page):
        page.goto(BASE); page.wait_for_selector('#tab-settings'); page.click('#tab-settings')
        page.wait_for_selector('#h-pref')
        sec = page.locator('section:has(#h-pref) .set-tog')
        if sec.get_attribute('aria-expanded') != 'true': sec.click()
        page.wait_for_selector('#set-bar', state='visible')
        check('settings list the seven plates', page.locator('#set-plates input[type=checkbox]').count() == 7)
        check('all are on by default', page.locator('#set-plates input:checked').count() == 7)
        page.select_option('#set-bar', '15')
        check('the bar is saved', until(lambda: (root_data(be).get('settings') or {}).get('plate_bar') == 15), root_data(be))
        page.uncheck('#set-plates input[value="25"]')
        check('plates are saved', until(lambda: (root_data(be).get('settings') or {}).get('plates') == [20, 15, 10, 5, 2.5, 1.25]), root_data(be))
        page.click('#tab-train'); page.wait_for_selector('text=Start Pull day'); page.click('text=Start Pull day')
        page.wait_for_selector('#f-row_1-load', state='visible')
        page.fill('#f-row_1-load', '95'); page.click('.ex-plates')
        sides = [t.strip() for t in page.locator('#plates-row .pl-p').all_text_contents()]
        check('settings drive the calculator: 95 kg, 15 kg bar, no 25s', sides == ['20', '20'], sides)
    session_ok(pw, be, s2, 'settings', width=390)
    no_outside_requests()
done()
