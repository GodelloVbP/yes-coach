"""Weights in pounds: the switch in Settings, Logging (kept in the account's settings), and with it on every weight a person sees or
types is in lb while everything stored stays kg. Typing 135 stores 135 x 0.45359237 kg and shows 135 again after a reload; the suggested
weight, last time, the step, the plate calculator (lb plates, 45 lb bar), Progress (labels, e1RM, chart) and body weight follow; switching
back to kg shows kg and changes no stored number."""
import datetime, re
from playwright.sync_api import sync_playwright
from harness import *
from harness import EXTERNAL

LB = 0.45359237
TODAY = datetime.date.today().isoformat()
BACK = (datetime.date.today() - datetime.timedelta(days=5)).isoformat()
OLD = (datetime.date.today() - datetime.timedelta(days=12)).isoformat()
K135 = 135 * LB  # what an earlier session typed in lb left in the log

def seed(be, unit=None, row_kg=None):
    root = {'app': 'yes-coach', 'schema': 1, 'intro_seen': True}
    if unit: root['settings'] = {'weight_unit': unit}
    be.docs.append({'path': 'yc', 'data': root})
    be.docs.append({'path': 'yc/exercises/row', 'data': {'name': 'Barbell row', 'library_id': 'l092', 'group': 'Back', 'category': 'strength', 'unit': 'kg', 'better': 'higher'}})
    be.docs.append({'path': 'yc/exercises/pd', 'data': {'name': 'Lat machine', 'group': 'Back', 'category': 'strength', 'unit': 'stack', 'better': 'higher'}})
    wd = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][datetime.date.today().weekday()]
    it = lambda ex, o, n: {'ex': ex, 'order': o, 'sets': n, 'reps': '8', 'target': '', 'target_at': OLD, 'rest_s': 90, 'note': None}
    be.docs.append({'path': 'yc/templates/pull', 'data': {'name': 'Pull day', 'order': 1, 'kind': 'Pull', 'focus': 'Back', 'weekday': wd, 'items': [it('row', 1, 3), it('pd', 2, 1)]}})
    be.docs.append({'path': 'yc/sessions/' + OLD, 'data': {'date': OLD, 'template': 'pull', 'sets': {
        'row_%d' % (i + 1): {'ex': 'row', 'n': i + 1, 'kind': 'work', 'reps': 6, 'load': row_kg or K135, 'done': True, 'at': i + 1} for i in range(3)}}})
    sets = {'row_%d' % (i + 1): {'ex': 'row', 'n': i + 1, 'kind': 'work', 'reps': 8, 'load': row_kg or K135, 'done': True, 'at': i + 1} for i in range(3)}
    sets['pd_1'] = {'ex': 'pd', 'n': 1, 'kind': 'work', 'reps': 8, 'load': 7, 'done': True, 'at': 9}
    be.docs.append({'path': 'yc/sessions/' + BACK, 'data': {'date': BACK, 'template': 'pull', 'sets': sets}})

def add_today(be, loads, body=None):
    # a workout already logged today (the scenarios do not hand state to each other: the runner may split them over workers)
    be.docs.append({'path': 'yc/sessions/' + TODAY, 'data': {'date': TODAY, 'template': 'pull', 'sets': {
        k: {'ex': k.split('_')[0], 'n': int(k.split('_')[1]), 'kind': 'work', 'reps': 8, 'load': v, 'done': True, 'at': 1, 'unit': 'kg:total'} for k, v in loads.items()}}})
    if body: be.docs.append({'path': 'yc/body/' + TODAY, 'data': {'kg': body}})

def doc(be, path): return next((d['data'] for d in be.docs if d['path'] == path), None)
def root(be): return doc(be, 'yc') or {}
def stored(be, key): return ((doc(be, 'yc/sessions/' + TODAY) or {}).get('sets') or {}).get(key) or {}
def logged(be): return {d['path']: d['data'] for d in be.docs if d['path'].startswith('yc/sessions/') and d['path'] != 'yc/sessions/' + TODAY}

def open_logging(page):
    if page.locator('#sb-back').is_visible(): page.click('#sb-back')
    page.click('#tab-settings'); page.wait_for_selector('#h-pref', state='attached')
    tog = page.locator('section:has(#h-pref) .set-tog')
    if tog.count() and tog.get_attribute('aria-expanded') != 'true': tog.click()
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
        until(lambda: any(page.locator(b).is_visible() for b in ('#resume-btn', '#btn-look')))
        page.click('#resume-btn' if page.locator('#resume-btn').is_visible() else '#btn-look')
    page.wait_for_selector('#f-row_1-load', state='visible')

def sug_text(page):
    loc = page.locator('.ex:not(.off) .ex-sug')
    return (loc.first.text_content() or '').strip() if loc.count() and loc.first.is_visible() else ''

server = serve()
try:
    with sync_playwright() as pw:
        be = Backend(); seed(be)
        before = logged(be)
        def s1(page):
            page.goto(BASE); page.wait_for_selector('#tab-settings', timeout=8000)
            open_logging(page)
            check('the switch starts on kg', page.get_attribute('#wunit-row button:text-is("kg")', 'aria-checked') == 'true')
            page.click('#wunit-row button:text-is("lb")')
            check('lb is kept in the account settings', until(lambda: (root(be).get('settings') or {}).get('weight_unit') == 'lb'), root(be).get('settings'))
            check('the plate settings offer lb plates and a 45 lb bar', until(lambda: page.locator('#set-plates input[type=checkbox]').count() == 6) and page.locator('#set-bar').input_value() == '45', page.inner_text('#set-plates'))
            open_day(page)
            check('the suggested weight is in lb: 135 + 5 = 140', page.input_value('#f-row_1-load') == '140', page.input_value('#f-row_1-load'))
            check('the reason says +5 lb', '+5 lb: all 3 sets reached 8 last time' in sug_text(page), sug_text(page))
            check('the step is 5 lb', 'Step 5 lb' in sug_text(page), sug_text(page))
            brief = page.inner_text('.ex:not(.off) .ex-brief')
            check('last time in lb', '3 × 8 @ 135 lb' in brief, brief)
            check('the target in lb', '140 lb' in brief, brief)
            check('the column says lb', 'LB' in page.inner_text('.ex:not(.off) .set-head').upper(), page.inner_text('.ex:not(.off) .set-head'))
            check('the Last column in lb', page.locator('.set:has(#f-row_1-load) .set-last').inner_text().strip() == '8 @ 135', page.locator('.set:has(#f-row_1-load) .set-last').inner_text())
            # a pin stays a pin
            page.click('.fchip >> nth=1')
            page.wait_for_selector('#f-pd_1-load', state='visible')
            check('a machine pin is not converted', page.input_value('#f-pd_1-load') in ('7', '8'), page.input_value('#f-pd_1-load'))
            page.click('.fchip >> nth=0'); page.wait_for_selector('#f-row_1-load', state='visible')
            page.fill('#f-row_1-load', '135')
            page.locator('.set:has(#f-row_1-load) .set-tick').click()
            check('typing 135 stores 135 lb in kg', until(lambda: abs((stored(be, 'row_1').get('load') or 0) - K135) < 1e-6), stored(be, 'row_1'))
            check('the suggestion it kept is kg too', abs((stored(be, 'row_1').get('sug') or {}).get('load', 0) - 140 * LB) < 1e-6, stored(be, 'row_1'))
            # the untouched suggestion ticked as it is: exactly 140 lb in kg
            page.locator('.set:has(#f-row_2-load) .set-tick').click()
            check('a ticked suggestion stores 140 lb in kg', until(lambda: abs((stored(be, 'row_2').get('load') or 0) - 140 * LB) < 1e-6), stored(be, 'row_2'))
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
        errs = session(pw, be, ALICE, s1, width=390); check('no page errors (lb on, logging)', not errs, errs)
        check('the earlier sessions are untouched', logged(be) == before)

        be = Backend(); seed(be, unit='lb'); add_today(be, {'row_1': K135, 'row_2': 140 * LB})
        def s2(page):
            page.goto(BASE); page.wait_for_selector('#tab-train', timeout=8000)
            reopen(page)
            check('after a reload the typed 135 shows as 135', until(lambda: page.input_value('#f-row_1-load') == '135'), page.input_value('#f-row_1-load'))
            check('and the ticked suggestion as 140', page.input_value('#f-row_2-load') == '140', page.input_value('#f-row_2-load'))
            # a done set left as it is keeps its kg; a correction is stored exactly
            page.fill('#f-row_1-load', '145')
            check('a correction in lb is stored exactly', until(lambda: abs((stored(be, 'row_1').get('load') or 0) - 145 * LB) < 1e-6, 4), stored(be, 'row_1'))
            # Progress: labels and e1RM in lb
            page.click('#sb-back'); page.wait_for_selector('#tab-progress', state='visible')
            page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
            row = page.locator('#plist .prow').filter(has_text='Barbell row')
            txt = row.inner_text()
            check('Progress: the latest set in lb', '145 lb × 8' in txt, txt)
            check('Progress: e1RM in lb', 'lb' in row.locator('.p-e1').inner_text() and 'kg' not in txt, txt)
            row.click()
            check('the chart is drawn', until(lambda: page.locator('#plist .p-detail svg .val-lab').count() >= 1, 10))
            lab = page.locator('#plist .p-detail svg .val-lab').first.text_content()
            check('the chart label is in lb', 'lb' in lab and '145' in lab, lab)
            ticks = page.locator('#plist .p-detail svg text').all_text_contents()
            check('the axis runs in lb (no kg-sized numbers like 61)', not any(t.strip() in ('60', '61', '62', '65') for t in ticks), ticks)
            check('best set in lb', '145 lb × 8' in page.inner_text('#plist .p-detail .p-best'), page.inner_text('#plist .p-detail .p-best'))
            # body weight in lb, stored in kg
            page.fill('#bw-kg', '180'); page.click('#bw-save')
            check('body weight: 180 lb stored as kg', until(lambda: abs(((doc(be, 'yc/body/' + TODAY) or {}).get('kg') or 0) - 180 * LB) < 1e-6), doc(be, 'yc/body/' + TODAY))
            check('the field label says lb', '(lb)' in page.inner_text('#bw-lab').lower(), page.inner_text('#bw-lab'))
            check('it shows 180 again', until(lambda: page.input_value('#bw-kg') == '180') and '180' in page.inner_text('#bw-stats') and 'lb' in page.inner_text('#bw-stats'), page.inner_text('#bw-stats'))
            check('About you keeps the exact kg', until(lambda: abs((root(be).get('profile') or {}).get('weight_kg', 0) - 180 * LB) < 1e-6), root(be).get('profile'))
        errs = session(pw, be, ALICE, s2, width=390); check('no page errors (after reload)', not errs, errs)

        be = Backend(); seed(be, unit='lb'); add_today(be, {'row_1': 145 * LB, 'row_2': 140 * LB}, body=180 * LB)
        before = logged(be)
        def s3(page):
            page.goto(BASE); page.wait_for_selector('#tab-settings', timeout=8000)
            stored_before = {k: dict(v) for k, v in ((doc(be, 'yc/sessions/' + TODAY) or {}).get('sets') or {}).items()}
            body_before = dict(doc(be, 'yc/body/' + TODAY))
            pick_unit(page, 'kg')
            check('kg is kept', until(lambda: (root(be).get('settings') or {}).get('weight_unit') == 'kg'), root(be).get('settings'))
            check('the kg plates are back', until(lambda: page.locator('#set-plates input[type=checkbox]').count() == 7))
            page.click('#tab-train')
            reopen(page)
            check('back in kg: 145 lb shows as 65.77 kg', until(lambda: page.input_value('#f-row_1-load') == '65.77'), page.input_value('#f-row_1-load'))
            check('last time in kg', '61.23 kg' in page.inner_text('.ex:not(.off) .ex-brief'), page.inner_text('.ex:not(.off) .ex-brief'))
            page.wait_for_timeout(600)
            after = (doc(be, 'yc/sessions/' + TODAY) or {}).get('sets') or {}
            check('switching changed no stored set', after == stored_before, (after, stored_before))
            check('and no body weight', doc(be, 'yc/body/' + TODAY) == body_before)
            page.click('#sb-back'); page.wait_for_selector('#tab-progress', state='visible')
            page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
            txt = page.locator('#plist .prow').filter(has_text='Barbell row').inner_text()
            check('Progress back in kg', '65.77 kg × 8' in txt, txt)
        errs = session(pw, be, ALICE, s3, width=390); check('no page errors (back to kg)', not errs, errs)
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
            page.locator('.set:has(#f-row_1-load) .set-tick').click()
            page.wait_for_timeout(900)
            page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go')
            page.wait_for_selector('.fin', timeout=5000)
            tiles = [t.replace('\u202f', ' ') for t in page.locator('.fin-t').all_text_contents()]
            check('finish: the volume is in lb', any('1 350 lb' in t or '1350 lb' in t for t in tiles), tiles)
            check('finish: the record is in lb', '135 lb' in page.inner_text('.fin'), page.inner_text('.fin'))
        errs = session(pw, be, ALICE, s4, width=390); check('no page errors (drafts, finish)', not errs, errs)

        # ---- a kg history in lb: last time is the honest 132.3, the step up lands on a loadable 140; a pin record says pin
        be = Backend(); seed(be, unit='lb', row_kg=60)
        def s6(page):
            page.goto(BASE); open_day(page)
            check('last time stays the conversion of 60 kg', '3 × 8 @ 132.3 lb' in page.inner_text('.ex:not(.off) .ex-brief'), page.inner_text('.ex:not(.off) .ex-brief'))
            v = page.input_value('#f-row_1-load')
            check('the step up is a multiple of 5 lb (140)', v == '140' and float(v) % 5 == 0, v)
            page.locator('.set:has(#f-row_1-load) .set-tick').click()
            check('ticked as it is, it stores exactly 140 lb', until(lambda: abs((stored(be, 'row_1').get('load') or 0) - 140 * LB) < 1e-6), stored(be, 'row_1'))
            page.click('.fchip >> nth=1'); page.wait_for_selector('#f-pd_1-load', state='visible')
            page.fill('#f-pd_1-load', '9'); page.fill('#f-pd_1-reps', '8')
            page.locator('.set:has(#f-pd_1-load) .set-tick').click()
            check('a pin record is shown', until(lambda: page.locator('.ex:not(.off) .ex-pr').is_visible()))
            pr = page.inner_text('.ex:not(.off) .ex-pr')
            check('a pin record speaks of pin, not lb or kg', 'pin' in pr.lower() and ' lb' not in pr and ' kg' not in pr, pr)
        errs = session(pw, be, ALICE, s6, width=390); check('no page errors (kg history in lb)', not errs, errs)

        # ---- lb chosen on another device, in German: the words stay lb
        be = Backend(); seed(be, unit='lb')
        def s5(page):
            page.goto(BASE); open_day(page)
            check('German: the suggestion is in lb', page.input_value('#f-row_1-load') == '140' and 'lb' in sug_text(page), sug_text(page))
            check('German: the column says lb', 'LB' in page.inner_text('.ex:not(.off) .set-head').upper())
        errs = session(pw, be, ALICE, s5, width=390, lang='de'); check('no page errors (German)', not errs, errs)
        check('no outside requests', not EXTERNAL, EXTERNAL)
finally:
    server.terminate()
done()
