"""Weights in pounds: the switch in Settings, Logging (kept in the account's settings), and with it on every weight a person sees or
types is in lb while everything stored stays kg. Typing 135 stores 135 x 0.45359237 kg and shows 135 again after a reload; the suggested
weight, last time, the step, the plate calculator (lb plates, 45 lb bar), Progress (labels, e1RM, chart) and body weight follow; switching
back to kg shows kg and changes no stored number."""
import re
from harness import *

LB = 0.45359237
BACK = days_ago(7)
OLD = days_ago(12)
K135 = 135 * LB  # what an earlier session typed in lb left in the log

def seed(be, unit=None, row_kg=None):
    seed_root(be, **({'settings': {'weight_unit': unit}} if unit else {}))
    seed_exercise(be, 'row', 'Barbell row', 'Back', 'kg', library_id='l092')
    seed_exercise(be, 'pd', 'Lat machine', 'Back', 'stack')
    seed_template(be, 'pull', 'Pull day', [item('row', 1, 3, target_at=OLD), item('pd', 2, 1, target_at=OLD)], kind='Pull', focus='Back', weekday=WEEKDAY)
    seed_session(be, OLD, {'row_%d' % (i + 1): work_set('row', i + 1, 6, row_kg or K135) for i in range(3)}, 'pull')
    sets = {'row_%d' % (i + 1): work_set('row', i + 1, 8, row_kg or K135) for i in range(3)}
    sets['pd_1'] = work_set('pd', 1, 8, 7, at=9)
    seed_session(be, BACK, sets, 'pull')

def add_today(be, loads, body=None):
    # a workout already logged today (the scenarios do not hand state to each other: the runner may split them over workers)
    seed_session(be, TODAY, {k: work_set(k.split('_')[0], int(k.split('_')[1]), 8, v, at=1, unit='kg:total') for k, v in loads.items()}, 'pull')
    if body: seed_doc(be, 'yc/body/' + TODAY, {'kg': body})

def logged(be): return {d['path']: d['data'] for d in docs_under(be, 'yc/sessions/') if d['path'] != 'yc/sessions/' + TODAY}

def open_logging(page):
    if page.locator('#sb-back').is_visible(): page.click('#sb-back')
    page.click('#tab-settings'); page.wait_for_selector('#h-pref', state='attached')
    open_fold(page, '#wunit-row')
    page.wait_for_selector('#wunit-row button', state='visible')

def pick_unit(page, u):
    open_logging(page)
    page.click('#wunit-row button:text-is("%s")' % u)

def open_day(page):
    page.click('#tab-train'); page.wait_for_selector('#btn-start', state='visible', timeout=8000); page.click('#btn-start')
    page.wait_for_selector('#f-row_1-load', state='visible'); page.wait_for_timeout(300)

def reopen(page):
    # today's workout again, in a fresh page: it has ticked sets, so the start card offers to look back or correct it
    if not page.locator('#f-row_1-load').is_visible():
        until(lambda: any(page.locator(b).is_visible() for b in (RESUME, '#btn-look')))
        page.click(RESUME if page.locator(RESUME).is_visible() else '#btn-look')
    page.wait_for_selector('#f-row_1-load', state='visible')

def sug_text(page):
    loc = page.locator('.ex:not(.off) .ex-sug')
    return (loc.first.text_content() or '').strip() if loc.count() and loc.first.is_visible() else ''

with browse() as pw:
    be = Backend(); seed(be)
    before = logged(be)
    def s1(page):
        on_train(page, '#v-train')
        open_logging(page)
        check('the switch starts on kg', page.get_attribute('#wunit-row button:text-is("kg")', 'aria-checked') == 'true')
        page.click('#wunit-row button:text-is("lb")')
        check('lb is kept in the account settings', until(lambda: (root_data(be).get('settings') or {}).get('weight_unit') == 'lb'), root_data(be).get('settings'))
        check('the plate settings offer lb plates and a 45 lb bar', until(lambda: page.locator('#set-plates input[type=checkbox]').count() == 6) and bar_weight(page) == '45', page.inner_text('#set-plates'))
        open_day(page)
        check('the suggested weight is in lb: 135 + 5 = 140', page.input_value('#f-row_1-load') == '140', page.input_value('#f-row_1-load'))
        check('the reason says +5 lb', '+5 lb: all 3 sets reached 8 last time' in sug_text(page), sug_text(page))
        check('the step is 5 lb', step_text('5 lb') in page.text_content('.ex:not(.off) .ex-sug-step'), page.text_content('.ex:not(.off) .ex-sug-step'))
        brief = page.text_content('.ex:not(.off) .ex-brief') # the Last time line shows with big text; the LAST column has it set by set
        check('last time in lb', '135 lb × 8, 8, 8' in brief, brief)
        check('the target in lb', '140 lb' in brief, brief)
        check('the column says lb', 'LB' in page.inner_text('.ex:not(.off) .set.now .pf-load').upper())
        check('the Last column in lb', last_of(page, 'row_1').endswith('135 × 8'), page.locator('.set:has(#f-row_1-load) .set-last').inner_text())
        # a pin stays a pin
        page.click('.fchip >> nth=1')
        page.wait_for_selector('#f-pd_1-load', state='visible')
        check('a machine pin is not converted', page.input_value('#f-pd_1-load') in ('7', '8'), page.input_value('#f-pd_1-load'))
        page.click('.fchip >> nth=0'); page.wait_for_selector('#f-row_1-load', state='visible')
        page.fill('#f-row_1-load', '135')
        tick(page, 'row_1')
        check('typing 135 stores 135 lb in kg', until(lambda: abs((stored_set(be, 'row_1').get('load') or 0) - K135) < 1e-6), stored_set(be, 'row_1'))
        check('the suggestion it kept is kg too', abs((stored_set(be, 'row_1').get('sug') or {}).get('load', 0) - 140 * LB) < 1e-6, stored_set(be, 'row_1'))
        # the untouched suggestion ticked as it is: exactly 140 lb in kg
        tick(page, 'row_2')
        check('a ticked suggestion stores 140 lb in kg', until(lambda: abs((stored_set(be, 'row_2').get('load') or 0) - 140 * LB) < 1e-6), stored_set(be, 'row_2'))
        # the plate calculator in lb
        page.fill('#f-row_3-load', '225')
        page.click('.ex:not(.off) .ex-plates')
        sides = lambda: [t.strip() for t in page.locator('#plates-row .pl-p').all_text_contents()]
        check('the calculator is in lb', 'Total load (lb)' in page.inner_text('#plates-row') and page.input_value('#pl-total-row') == '225', page.inner_text('#plates-row'))
        check('225 lb on a 45 lb bar: 45 + 45 a side', sides() == ['45', '45'], sides())
        check('the bars are lb bars', '45 lb' in page.inner_text('#plates-row .pl-bars'), page.inner_text('#plates-row .pl-bars'))
        page.fill('#pl-total-row', '137')
        check('137 lb cannot be built; nearest 135 and 140', until(lambda: [b.inner_text().strip().lower() for b in page.locator('#plates-row .pl-near button').all()] == ['use 135 lb', 'use 140 lb']),
              [b.inner_text() for b in page.locator('#plates-row .pl-near button').all()])
    session_ok(pw, be, s1, 'lb on, logging', width=390)
    check('the earlier sessions are untouched', logged(be) == before)

    be = Backend(); seed(be, unit='lb'); add_today(be, {'row_1': K135, 'row_2': 140 * LB})
    def s2(page):
        on_train(page, '#v-train')
        reopen(page)
        check('after a reload the typed 135 shows as 135', until(lambda: page.input_value('#f-row_1-load') == '135'), page.input_value('#f-row_1-load'))
        check('and the ticked suggestion as 140', page.input_value('#f-row_2-load') == '140', page.input_value('#f-row_2-load'))
        # a done set left as it is keeps its kg; a correction is stored exactly
        page.fill('#f-row_1-load', '145')
        check('a correction in lb is stored exactly', until(lambda: abs((stored_set(be, 'row_1').get('load') or 0) - 145 * LB) < 1e-6, 4), stored_set(be, 'row_1'))
        # Progress: labels and e1RM in lb
        page.click('#sb-back'); page.wait_for_selector('#tab-progress', state='visible')
        page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
        row = page.locator('#plist .prow').filter(has_text='Barbell row')
        txt = row.inner_text()
        check('Progress: the latest set in lb', '145 lb × 8' in txt, txt)
        check('Progress: e1RM in lb', 'kg' not in txt, txt)
        row.click()
        check('the chart is drawn', until(lambda: page.locator(LIFT + ' .chart:visible svg .val-lab').count() >= 1, 10))
        lab = page.locator(LIFT + ' .chart:visible svg .val-lab').first.text_content()
        check('the chart label is in lb', 'lb' in lab and '145' in lab, lab)
        ticks = page.locator(LIFT + ' .chart:visible svg text').all_text_contents()
        check('the axis runs in lb (no kg-sized numbers like 61)', not any(t.strip() in ('60', '61', '62', '65') for t in ticks), ticks)
        check('best set in lb', ('145\nlb, best × 8' in page.inner_text('.figs') and 'lb, 1 rep est.' in page.inner_text('.figs')))
        # body weight in lb, stored in kg
        page.click('#nav-back'); page.wait_for_selector('#p-tabs .seg-b'); prog_tab(page, 'body')
        page.fill('#bw-kg', '180'); page.click('#bw-save')
        check('body weight: 180 lb stored as kg', until(lambda: abs(((doc(be, 'yc/body/' + TODAY) or {}).get('kg') or 0) - 180 * LB) < 1e-6), doc(be, 'yc/body/' + TODAY))
        check('the field label says lb', '(lb)' in page.inner_text('#bw-lab').lower(), page.inner_text('#bw-lab'))
        check('it shows 180 again', until(lambda: page.input_value('#bw-kg') == '180') and '180' in page.inner_text('#bw-stats') and 'lb' in page.inner_text('#bw-stats'), page.inner_text('#bw-stats'))
        check('About you keeps the exact kg', until(lambda: abs((root_data(be).get('profile') or {}).get('weight_kg', 0) - 180 * LB) < 1e-6), root_data(be).get('profile'))
    session_ok(pw, be, s2, 'after reload', width=390)

    be = Backend(); seed(be, unit='lb'); add_today(be, {'row_1': 145 * LB, 'row_2': 140 * LB}, body=180 * LB)
    before = logged(be)
    def s3(page):
        on_train(page, '#v-train')
        stored_before = {k: dict(v) for k, v in ((doc(be, 'yc/sessions/' + TODAY) or {}).get('sets') or {}).items()}
        body_before = dict(doc(be, 'yc/body/' + TODAY))
        pick_unit(page, 'kg')
        check('kg is kept', until(lambda: (root_data(be).get('settings') or {}).get('weight_unit') == 'kg'), root_data(be).get('settings'))
        check('the kg plates are back', until(lambda: page.locator('#set-plates input[type=checkbox]').count() == 7))
        page.click('#tab-train')
        reopen(page)
        check('back in kg: 145 lb shows as 65.77 kg', until(lambda: page.input_value('#f-row_1-load') == '65.77'), page.input_value('#f-row_1-load'))
        check('last time in kg', '61.23 kg' in page.text_content('.ex:not(.off) .ex-brief'), page.text_content('.ex:not(.off) .ex-brief'))
        page.wait_for_timeout(600)
        after = (doc(be, 'yc/sessions/' + TODAY) or {}).get('sets') or {}
        check('switching changed no stored set', after == stored_before, (after, stored_before))
        check('and no body weight', doc(be, 'yc/body/' + TODAY) == body_before)
        page.click('#sb-back'); page.wait_for_selector('#tab-progress', state='visible')
        page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
        txt = page.locator('#plist .prow').filter(has_text='Barbell row').inner_text()
        check('Progress back in kg', '65.77 kg × 8' in txt, txt)
    session_ok(pw, be, s3, 'back to kg', width=390)
    check('the earlier sessions are still untouched', logged(be) == before)

    # ---- a weight typed but not ticked yet turns into the new unit; the finish screen and its volume in lb
    be = Backend(); seed(be)
    def s4(page):
        page.goto(BASE); open_day(page)
        page.fill('#f-row_3-load', '100')
        pick_unit(page, 'lb')
        page.click('#tab-train'); reopen(page)
        check('a draft of 100 kg now reads 220.5 lb', until(lambda: page.input_value('#f-row_3-load') == '220.5'), page.input_value('#f-row_3-load'))
        page.fill('#f-row_1-load', '135'); page.fill('#f-row_1-reps', '10')
        tick(page, 'row_1')
        page.wait_for_timeout(900)
        page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go')
        page.wait_for_selector('.fin', timeout=5000)
        tiles = [t.replace('\u202f', ' ') for t in page.locator('.fin-t').all_text_contents()]
        check('finish: the volume is in lb', any('1 350 lb' in t or '1350 lb' in t for t in tiles), tiles)
        check('finish: the record is in lb', '135 lb' in page.inner_text('.fin'), page.inner_text('.fin'))
    session_ok(pw, be, s4, 'drafts, finish', width=390)

    # ---- a kg history in lb: last time is the honest 132.3, the step up lands on a loadable 140; a pin record says pin
    be = Backend(); seed(be, unit='lb', row_kg=60)
    def s6(page):
        page.goto(BASE); open_day(page)
        check('last time stays the conversion of 60 kg', '132.3 lb × 8, 8, 8' in page.text_content('.ex:not(.off) .ex-brief'), page.text_content('.ex:not(.off) .ex-brief'))
        v = page.input_value('#f-row_1-load')
        check('the step up is a multiple of 5 lb (140)', v == '140' and float(v) % 5 == 0, v)
        tick(page, 'row_1')
        check('ticked as it is, it stores exactly 140 lb', until(lambda: abs((stored_set(be, 'row_1').get('load') or 0) - 140 * LB) < 1e-6), stored_set(be, 'row_1'))
        page.click('.fchip >> nth=1'); page.wait_for_selector('#f-pd_1-load', state='visible')
        page.fill('#f-pd_1-load', '9'); page.fill('#f-pd_1-reps', '8')
        tick(page, 'pd_1')
        check('a pin record is shown', until(lambda: page.locator('.ex:not(.off) .ex-pr').is_visible()))
        pr = page.inner_text('.ex:not(.off) .ex-pr')
        check('a pin record speaks of pin, not lb or kg', 'pin' in pr.lower() and ' lb' not in pr and ' kg' not in pr, pr)
    session_ok(pw, be, s6, 'kg history in lb', width=390)

    # ---- a step set in kg reads as a step that exists in lb, and assistance that goes up says so with the weight in the field
    def own(unit, load, back, plan='8', **more):
        be = Backend(); seed_root(be, settings={'weight_unit': 'lb'})
        seed_exercise(be, 'row', 'Barbell row' if unit == 'kg' else 'Assisted pull-up', 'Back', unit, **more)
        seed_template(be, 'pull', 'Pull day', [item('row', 1, 3, plan, target_at=days_ago(60))], kind='Pull', focus='Back', weekday=WEEKDAY)
        seed_session(be, days_ago(back), {'row_%d' % n: work_set('row', n, 8, load, unit='kg:total' if unit == 'kg' else unit) for n in (1, 2, 3)}, 'pull')
        return be
    def s7(page):
        page.goto(BASE); open_day(page)
        check('an own step of 2.5 kg is 5 lb: 135 + 5 = 140', page.input_value('#f-row_1-load') == '140' and '+5 lb:' in sug_text(page), (page.input_value('#f-row_1-load'), sug_text(page)))
        check('and the menu and its box say 5 lb', step_text('5 lb') in page.text_content('.ex:not(.off) .ex-sug-step') and page.input_value('#step-row') == '5', (page.text_content('.ex:not(.off) .ex-sug-step'), page.input_value('#step-row')))
    session_ok(pw, own('kg', K135, 5, inc=2.5), s7, 'own step from kg', width=390)
    for lang, say in (('en', 'More help, 40 lb assist: 40 days since your last session'), ('de', 'Mehr Hilfe, 40 lb Unterstützung: 40 Tage seit deinem letzten Training')):
        def s8(page):
            page.goto(BASE); open_day(page)
            check('%s: more help after a long break, 40 lb in the field and in the sentence' % lang, page.input_value('#f-row_1-load') == '40' and say in sug_text(page), (page.input_value('#f-row_1-load'), sug_text(page)))
        session_ok(pw, own('assist', 15, 40), s8, 'assistance ' + lang, width=390, lang=lang)

    # ---- lb chosen on another device, in German: the words stay lb
    be = Backend(); seed(be, unit='lb')
    def s5(page):
        page.goto(BASE); open_day(page)
        check('German: the suggestion is in lb', page.input_value('#f-row_1-load') == '140' and 'lb' in sug_text(page), sug_text(page))
        check('German: the column says lb', 'LB' in page.inner_text('.ex:not(.off) .set-head').upper())
    session_ok(pw, be, s5, 'German', width=390, lang='de')
    no_outside_requests()
done()
