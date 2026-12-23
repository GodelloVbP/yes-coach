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
    on_train(page, '#today-card')
    page.click('#tab-settings'); page.wait_for_selector('#me-fields', state='attached', timeout=6000)
    open_fold(page, '#me-fields'); page.wait_for_selector('#me-fields', state='visible'); page.wait_for_timeout(300)

def follows(page, n, name):
    """With a schedule: About you says the days of the plan. In the new look it leaves the question out: Training days is where they are."""
    if LOOK2: check(name + ': the days are not asked a second time', page.locator('#me-days_per_week').count() == 0)
    else: check(name, page.input_value('#me-days_per_week') == n, page.input_value('#me-days_per_week'))

with browse() as pw:
    # 1. the schedule says 5 a week, About you said 4: both say 5 now, and About you cannot be set apart from the plan
    be = Backend(); seed(be, {'enabled': True, 'mode': 'rotation', 'days': list(WEEKDAYS), 'per_week': 5, 'rotation': ['day-a', 'day-b']})
    def s1(page):
        about(page)
        follows(page, '5', 'About you shows the plan\'s 5, not its own 4')
        if not LOOK2: check('and cannot be changed there', page.locator('#me-days_per_week').is_disabled())
        if not LOOK2: check('it says where to change it', 'Follows your plan' in page.locator('.ed-f:has(#me-days_per_week)').inner_text(), page.locator('.ed-f:has(#me-days_per_week)').inner_text())
        check('the stored profile was brought in line (an AI reads it)', until(lambda: root_data(be)['profile'].get('days_per_week') == 5), root_data(be)['profile'])
        check('the rest of the profile is kept', root_data(be)['profile'].get('experience') == 'some' and root_data(be)['profile'].get('where') == 'gym')
        # changing it in the plan moves both
        per_week(page, 3)
        check('picking 3 in Plan saves 3 in the profile as well', until(lambda: root_data(be)['schedule'].get('per_week') == 3 and root_data(be)['profile'].get('days_per_week') == 3), (root_data(be)['schedule'], root_data(be)['profile']))
        page.click('#tab-settings'); page.wait_for_timeout(400)
        follows(page, '3', 'About you follows')
    session_ok(pw, be, s1, 'schedule', width=390)

    # 2. a fixed week counts the days that have a workout
    be = Backend(); seed(be, {'enabled': True, 'mode': 'fixed', 'week': {'Mon': 'day-a', 'Wed': 'day-b', 'Fri': 'day-a', 'Tue': '', 'Thu': '', 'Sat': '', 'Sun': ''}}, profile_days=6)
    def s2(page):
        about(page)
        follows(page, '3', 'fixed week with 3 workout days: 3')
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

    # 4. Dutch note (the old look has one)
    be = Backend(); seed(be, {'enabled': True, 'mode': 'rotation', 'days': list(WEEKDAYS), 'per_week': 5, 'rotation': ['day-a', 'day-b']})
    def s4(page):
        about(page)
        check('Dutch: the note is translated', 'Volgt je schema' in page.locator('.ed-f:has(#me-days_per_week)').inner_text(), page.locator('.ed-f:has(#me-days_per_week)').inner_text())
    if not LOOK2: session_ok(pw, be, s4, 'nl', width=390, lang='nl')
done()
