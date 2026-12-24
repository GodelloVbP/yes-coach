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
        on_train(page, '#v-train'); page.click('#tab-settings')
        page.wait_for_selector('#h-pref', state='attached')
        open_fold(page, '#set-plates')
        page.wait_for_selector('#set-plates', state='visible')
        check('settings list the seven plates', page.locator('#set-plates input[type=checkbox]').count() == 7)
        check('all are on by default', page.locator('#set-plates input:checked').count() == 7)
        bar_weight(page, '15')
        check('the bar is saved', until(lambda: (root_data(be).get('settings') or {}).get('plate_bar') == 15), root_data(be))
        page.locator('#set-plates label', has=page.locator('input[value="25"]')).click()
        check('plates are saved', until(lambda: (root_data(be).get('settings') or {}).get('plates') == [20, 15, 10, 5, 2.5, 1.25]), root_data(be))
        page.click('#tab-train'); page.wait_for_selector('text=Start Pull day'); page.click('text=Start Pull day')
        page.wait_for_selector('#f-row_1-load', state='visible')
        page.fill('#f-row_1-load', '95'); page.click('.ex-plates')
        sides = [t.strip() for t in page.locator('#plates-row .pl-p').all_text_contents()]
        check('settings drive the calculator: 95 kg, 15 kg bar, no 25s', sides == ['20', '20'], sides)
    session_ok(pw, be, s2, 'settings', width=390)
    # a weight the app makes up can be loaded, and the reason, the field and the plates name the same one
    LB = 0.45359237
    for unit, load, back, want, why in (('kg', 60, 40, '55', 'Down to 55 kg: 40 days since your last session'), ('lb', 155 * LB, 40, '140', 'Down to 140 lb: 40 days since your last session'),
                                        ('lb', 60, 7, '140', '+7.7 lb: all 2 sets reached 8 last time'), ('kg', 135 * LB, 7, '65', '+3.77 kg: all 2 sets reached 8 last time')):
        be = Backend(); seed(be); root_data(be).setdefault('settings', {})['weight_unit'] = unit
        seed_session(be, days_ago(back), {'row_%d' % n: work_set('row', n, 8, load, unit='kg:total') for n in (1, 2)}, 'pull')
        doc(be, 'yc/templates/pull')['items'][0]['target_at'] = days_ago(60)
        def made(page):
            start_workout(page, 'row', 'text=Start Pull day')
            got = page.input_value('#f-row_1-load'); say = page.text_content('.ex:not(.off) .ex-sug')
            page.click('.ex-plates'); plates = page.text_content('#plates-row')
            check('%s, %s: %s in the field, the reason and the plates' % (unit, round(load, 2), want), got == want and why in say and 'cannot make' not in plates and '= %s %s.' % (want, unit) in plates, (got, say, plates))
        session_ok(pw, be, made, 'made up %s %s' % (unit, want), width=390)
    no_outside_requests()
done()
