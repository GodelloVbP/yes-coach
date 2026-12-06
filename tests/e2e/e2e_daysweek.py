"""Training days a week is one number. With a schedule it comes from the plan: About you shows it (not editable) and the stored profile
follows it, so the plan, About you and a connected AI never give two numbers. Without a schedule About you is the place to set it."""
from harness import *

EX = {'bench': ('Bench press', 'Chest'), 'row': ('Barbell row', 'Back')}

def seed(be, schedule, profile_days=4):
    root = {'profile': {'experience': 'some', 'session_length': 'medium', 'days_per_week': profile_days, 'where': 'gym'}}
    if schedule: root['schedule'] = schedule
    seed_root(be, **root)
    for k, (nm, g) in EX.items(): seed_exercise(be, k, nm, g)
    for i, tid in enumerate(('day-a', 'day-b')):
        seed_template(be, tid, tid.title(), [item('bench', 1, 3, '8 to 12', target_at='2026-10-01')], order=i, kind='Other', focus='')

def about(page):
    page.goto(BASE); page.wait_for_selector('#today-card', timeout=8000)
    page.click('#tab-settings'); page.wait_for_selector('#me-days_per_week', state='attached', timeout=6000)
    if not page.locator('#me-days_per_week').is_visible():
        page.locator('#v-settings section.fold').filter(has=page.locator('#me-fields')).locator('.set-tog').click()
    page.wait_for_selector('#me-days_per_week', state='visible'); page.wait_for_timeout(300)

with browse() as pw:
    # 1. the schedule says 5 a week, About you said 4: both say 5 now, and About you cannot be set apart from the plan
    be = Backend(); seed(be, {'enabled': True, 'mode': 'rotation', 'days': list(WEEKDAYS), 'per_week': 5, 'rotation': ['day-a', 'day-b']})
    def s1(page):
        about(page)
        check('About you shows the plan\'s 5, not its own 4', page.input_value('#me-days_per_week') == '5', page.input_value('#me-days_per_week'))
        check('and cannot be changed there', page.locator('#me-days_per_week').is_disabled())
        check('it says where to change it', 'Follows your plan' in page.locator('.ed-f:has(#me-days_per_week)').inner_text(), page.locator('.ed-f:has(#me-days_per_week)').inner_text())
        check('the stored profile was brought in line (an AI reads it)', until(lambda: root_data(be)['profile'].get('days_per_week') == 5), root_data(be)['profile'])
        check('the rest of the profile is kept', root_data(be)['profile'].get('experience') == 'some' and root_data(be)['profile'].get('where') == 'gym')
        # changing it in the plan moves both
        page.click('.mainnav [data-view="plan"]'); page.wait_for_selector('.pw-set', timeout=5000)
        page.click('.pw-days[aria-label="Workouts a week"] .pk-chip >> nth=2')
        check('picking 3 in Plan saves 3 in the profile as well', until(lambda: root_data(be)['schedule'].get('per_week') == 3 and root_data(be)['profile'].get('days_per_week') == 3), (root_data(be)['schedule'], root_data(be)['profile']))
        page.click('#tab-settings'); page.wait_for_timeout(400)
        check('About you follows', page.input_value('#me-days_per_week') == '3', page.input_value('#me-days_per_week'))
    session_ok(pw, be, s1, 'schedule', width=390)

    # 2. a fixed week counts the days that have a workout
    be = Backend(); seed(be, {'enabled': True, 'mode': 'fixed', 'week': {'Mon': 'day-a', 'Wed': 'day-b', 'Fri': 'day-a', 'Tue': '', 'Thu': '', 'Sat': '', 'Sun': ''}}, profile_days=6)
    def s2(page):
        about(page)
        check('fixed week with 3 workout days: 3', page.input_value('#me-days_per_week') == '3', page.input_value('#me-days_per_week'))
        check('and the profile says 3', until(lambda: root_data(be)['profile'].get('days_per_week') == 3), root_data(be)['profile'])
    session_ok(pw, be, s2, 'fixed', width=390)

    # 3. no schedule: About you is where it is set, and it saves
    be = Backend(); seed(be, None)
    def s3(page):
        about(page)
        check('without a schedule the field is yours', page.locator('#me-days_per_week').is_enabled() and page.input_value('#me-days_per_week') == '4')
        page.select_option('#me-days_per_week', '5')
        check('and saves', until(lambda: root_data(be)['profile'].get('days_per_week') == 5), root_data(be)['profile'])
    session_ok(pw, be, s3, 'none', width=390)

    # 4. Dutch note
    be = Backend(); seed(be, {'enabled': True, 'mode': 'rotation', 'days': list(WEEKDAYS), 'per_week': 5, 'rotation': ['day-a', 'day-b']})
    def s4(page):
        about(page)
        check('Dutch: the note is translated', 'Volgt je schema' in page.locator('.ed-f:has(#me-days_per_week)').inner_text(), page.locator('.ed-f:has(#me-days_per_week)').inner_text())
    session_ok(pw, be, s4, 'nl', width=390, lang='nl')
done()
