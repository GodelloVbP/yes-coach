"""Quieter Food trends, shorter Progress notes, honest suggestions, and a workout that shows one Finish button."""
from harness import *

def seed(be, show_cal=True, history=True):
    seed_root(be, settings={'show_calories': show_cal})
    seed_push_day(be)
    if history:
        for k in (7, 14, 21):
            seed_session(be, days_ago(k), {'bench_%d' % n: work_set('bench', n, 8, 60 + k) for n in (1, 2, 3)})

def food_on(be, n, **e):
    seed_food(be, days_ago(n), {'a': dict({'name': 'Rice', 'at': 1}, **e)})

TRENDS = "(() => { const v = (s) => { const e = document.querySelector(s); return !!e && !e.hidden && e.getClientRects().length > 0; }; const sec = document.querySelector('#fd-range').closest('section'); return { range: v('#fd-range'), sum: v('#fd-sum'), metric: v('#fd-metric'), note: v('#fd-chart-note'), chart: v('#fd-chart'), take: document.querySelector('#fd-take').hidden ? '' : document.querySelector('#fd-take').textContent, height: Math.round(sec.getBoundingClientRect().height) }; })()"

def add_food(page):
    food_page(page, 'mine')
    page.click('#fd-own-new'); page.fill('#fd-own-name', 'Rice'); page.fill('#fd-kcal', '130'); page.fill('#fd-p', '3'); page.fill('#fd-c', '28'); page.fill('#fd-f', '0.3'); page.click('#fd-add')
    until(lambda: page.is_visible('#fd-g')); page.fill('#fd-g', '200'); page.click('#fd-add')

with browse() as pw:
    # ---- 6. Food trends
    be = Backend(); seed(be, history=False)
    def f1(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-body:not([hidden])', timeout=8000); food_page(page, 'trend'); page.wait_for_timeout(400)
        r = page.evaluate(TRENDS)
        check('no food at all: one note, nothing else', r['take'] == 'Log food to see your trends.' and not (r['range'] or r['sum'] or r['metric'] or r['note'] or r['chart']), r)
        check('and no blank chart-sized region', r['height'] < 120, r)
        add_food(page); page.wait_for_timeout(300); food_page(page, 'trend')
        check('after logging food the summary is back', until(lambda: page.evaluate(TRENDS)['sum']), page.evaluate(TRENDS))
        r = page.evaluate(TRENDS)
        check('one day makes no chart yet: the period control and summary stay, no note, no leftover message', r['range'] and r['sum'] and not (r['chart'] or r['note'] or r['metric']) and r['take'] == '', r)
        check('and the summary says 1 of 30 days logged', '1 of 30' in page.inner_text('#fd-sum').replace('\n', ' ') and 'days logged' in page.inner_text('#fd-sum'), page.inner_text('#fd-sum'))
    session_ok(pw, be, f1, 'food, empty', width=390)

    be = Backend(); seed(be, history=False); [food_on(be, n, kcal=200, p=10, c=20, f=5) for n in (150, 151, 152)]
    def f2(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-body:not([hidden])', timeout=8000); food_page(page, 'trend'); page.wait_for_timeout(400)
        r = page.evaluate(TRENDS)
        check('food only outside this period: says so and keeps the period control', r['take'] == 'No food logged in this period.' and r['range'] and not (r['sum'] or r['chart'] or r['note'] or r['metric']), r)
        page.locator('#fd-range .seg-b', has_text='All').click()
        check('a longer period brings the chart back', until(lambda: page.evaluate(TRENDS)['chart']) and page.evaluate(TRENDS)['take'] == '', page.evaluate(TRENDS))
        page.locator('#fd-range .seg-b', has_text='1M').click()
        r = page.evaluate(TRENDS)
        check('and back to the short period hides it again, without stale pieces', r['take'] == 'No food logged in this period.' and not (r['sum'] or r['chart'] or r['note']), r)
    session_ok(pw, be, f2, 'food, other period', width=390)

    be = Backend(); seed(be, history=False); [food_on(be, n, p=20) for n in (2, 3, 4)]
    def f3(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-body:not([hidden])', timeout=8000); food_page(page, 'trend'); page.wait_for_timeout(400)
        r = page.evaluate(TRENDS)
        check('calories on but food without them: the protein shows', r['take'] == '' and r['range'] and r['sum'] and r['chart'] and 'protein' in page.inner_text('#fd-sum') and 'kcal' not in page.inner_text('#fd-sum'), (r, page.inner_text('#fd-sum')))
        check('its chart says what it is', page.inner_text('#fd-metric') == 'Protein' and page.locator('#fd-metric .seg-b').count() == 0 and page.locator('#fd-chart svg rect').count() == 3, page.inner_text('#fd-metric'))
        page.click('#tab-settings'); page.wait_for_selector('#set-cal', state='attached'); page.evaluate("(() => { const c = document.querySelector('#set-cal'); c.checked = false; c.dispatchEvent(new Event('change', { bubbles: true })); })()"); page.wait_for_timeout(300)
        page.click('#tab-food'); food_page(page, 'trend'); page.wait_for_timeout(400)
        r = page.evaluate(TRENDS)
        check('calories off: the protein shows and the message is gone', r['chart'] and r['sum'] and r['take'] == '', r)
        page.click('#tab-settings'); page.evaluate("(() => { const c = document.querySelector('#set-cal'); c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); })()"); page.wait_for_timeout(300)
        page.click('#tab-food'); food_page(page, 'trend'); page.wait_for_timeout(400)
        check('calories on again: still the protein, nothing stale', page.evaluate(TRENDS)['take'] == '' and page.evaluate(TRENDS)['chart'] and page.inner_text('#fd-metric') == 'Protein', page.evaluate(TRENDS))
    session_ok(pw, be, f3, 'food, calorie mode', width=390)

    be = Backend(); seed(be, history=False); [food_on(be, n) for n in (2, 3, 4)]
    def f4(page):
        food_page(page, 'trend'); page.wait_for_timeout(400); r = page.evaluate(TRENDS)
        check('food without any number: says so and keeps the period control', r['take'] == 'No nutrient values for this period.' and r['range'] and not (r['sum'] or r['chart']), r)
    session_ok(pw, be, f4, 'food, no numbers', width=390)

    # some days with calories, some with protein only: every average is over the days that have its number, on Trends and in the text for an AI app
    def exported(page):
        page.click('#tab-settings'); page.click('#more-backup'); page.click('#ex-copy'); until(lambda: '## ' in page.input_value('#ex-out'))
        t = page.input_value('#ex-out'); i = t.find('## Nutrition'); return t[i:].split('\n')[2] if i >= 0 else ''
    MIX = [(1, dict(kcal=2000, p=80, c=200, f=60)), (2, dict(kcal=2000, p=80, c=200, f=60)), (3, dict(kcal=2000, p=80, c=200, f=60)), (4, dict(kcal=None, p=160)), (5, dict(kcal=None, p=160)), (6, dict(kcal=1000)), (7, dict(kcal=1000))]
    be = Backend(); seed(be, history=False); [food_on(be, n, **e) for n, e in MIX]
    def f5(page):
        food_page(page, 'trend'); page.wait_for_timeout(400); s = page.inner_text('#fd-sum').replace('\n', ' ')
        check('calories over the five days that have them, protein over its own five', '1,600 kcal a day' in s and '112 g protein a day' in s and '7 of 30 days logged' in s, s)
        n = []
        for k in (0, 1): page.locator('#fd-metric .seg-b').nth(k).click(); page.wait_for_timeout(150); n.append(page.locator('#fd-chart svg rect').count())
        check('each chart has the days with its number', n == [5, 5], n)
        t = exported(page)
        check('and the export says the same', 'Logged 7 of 28 days' in t and '1600 kcal (on the 5 days' in t and '112 g protein' in t and 'on the 5 days with a number for it)' in t.split('g fat')[1], t)
    session_ok(pw, be, f5, 'food, days with one number', width=390)
    be = Backend(); seed(be, history=False); [food_on(be, n, kcal=2000, p=80, c=200, f=60) for n in (1, 2, 3)]
    def f6(page):
        t = exported(page)
        check('days with every number: the export reads as before', t == '- Logged 3 of 28 days. Average per logged day: 2000 kcal, 80 g protein, 200 g carbs, 60 g fat. Days are only as complete as the lifter logged them.', t)
    session_ok(pw, be, f6, 'food, full days', width=390)
    be = Backend(); seed(be, history=False); [food_on(be, n, p=90) for n in (1, 2, 3)]
    def f7(page):
        t = exported(page); check('protein only is exported too', 'Logged 3 of 28 days' in t and '90 g protein' in t and 'kcal' not in t, t)
    session_ok(pw, be, f7, 'food, protein only', width=390)

    # ---- 7. Progress notes
    be = Backend(); seed(be)
    def p1(page):
        page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000); page.wait_for_timeout(500)
        prog_tab(page, 'days')
        check('training days note, without the orange border line', 'training day' in page.inner_text('#days-note') and 'orange' not in page.inner_text('#days-note') and page.inner_text('#days-note').endswith('.'), page.inner_text('#days-note'))
        check('the legend is still there', page.locator('#days-legend').count() == 1 and page.inner_text('#days-legend').strip() != '', page.inner_text('#days-legend'))
        w = page.inner_text('#weekly-note')
        check('volume note names the unit once, and says how to see workouts', w.startswith('Working sets by body part, ') and 'Workouts per ' not in w and len(w.split('. ')) <= 2, w)
    session_ok(pw, be, p1, 'progress', width=390)
    def p2(page):
        page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000); page.wait_for_timeout(500)
        prog_tab(page, 'days')
        check('German: volume note', page.inner_text('#weekly-note').startswith('Arbeitssätze nach Körperpartie, '), page.inner_text('#weekly-note'))
        check('German: training days note', 'Trainingstag' in page.inner_text('#days-note'), page.inner_text('#days-note'))
    session_ok(pw, be, p2, 'progress, German', width=390, lang='de')

    # ---- 8. suggestions
    be = Backend(); seed_root(be)
    def r1(page):
        page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xr-note', state='attached'); page.wait_for_timeout(400)
        check('no basis: says when suggestions appear', page.text_content('#xr-note') == 'Log a workout or create a plan to see suggestions.', page.text_content('#xr-note'))
    session_ok(pw, be, r1, 'suggestions, no basis', width=390)
    be = Backend(); seed(be)
    def r2(page):
        page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xr-note', state='attached'); page.wait_for_timeout(500)
        note = page.text_content('#xr-note')
        check('with a basis: one plain line', note in ('Based on your last 4 weeks.', 'Based on your plan.', 'No suggestions based on your last 4 weeks.', 'No suggestions based on your plan.'), note)
        body = page.text_content('#v-exercises')
        for bad in ('you know your body best', 'Nice.', 'You like', 'might like'):
            check('gone: ' + bad, bad not in body, body[:200])
        whys = page.locator('#xr-list .gr-t small').all_text_contents()
        check('reasons are factual', whys and all(w.startswith(('No ', 'Little ', 'Alternative to ')) for w in whys), whys)
    session_ok(pw, be, r2, 'suggestions', width=390)

    # ---- 9. the workout
    def day(page):
        start_workout(page, ready='#sess-chips', settle=400)
    be = Backend(); seed(be)
    def w1(page):
        day(page)
        check('phone, one at a time: the bar has Finish', page.is_visible('#focusbar') and page.is_visible('#focus-finish'))
        check('and the footer does not repeat it, nor its note', page.locator('.sess-foot .fin-row').is_hidden())
        check('the next button says Next exercise, not a long name', (page.get_attribute('#focus-next', 'aria-label') == 'Next exercise: Row'))
        check('the destination is in the tab strip', 'Row' in page.locator('.fchip').nth(1).text_content())
        show_all(page)
        check('all exercises: no bar, and the footer has Finish and its note', page.is_hidden('#focusbar') and page.locator('.sess-foot .fin-row').is_visible() and 'Ticked sets are already saved' in page.inner_text('.sess-foot .fin-row') and page.locator('.sess-foot .fin-row button').inner_text().strip().lower() == 'finish workout')
        show_all(page, False)
        check('back to one at a time: the footer Finish hides again', page.locator('.sess-foot .fin-row').is_hidden())
        check('the workout note and Copy workout are named plainly', 'Workout note' in page.text_content('.sess-foot') and page.locator('.sess-foot button', has_text='Copy workout').count() == 1 and 'Copy day' not in page.text_content('.sess-foot') and 'Session note for Coach' not in page.text_content('.sess-foot'))
        check('no sentence on who to paste it to', 'trainer' not in page.text_content('.sess-foot') and page.locator('.sess-foot .copy-msg, .sess-foot [aria-live="polite"]').count() >= 1)
        page.locator('.sess-foot button', has_text='Copy workout').click()
        check('copying still reports in the same live status', until(lambda: page.evaluate("[...document.querySelectorAll('.sess-foot [aria-live=polite]')].some(e => e.textContent.trim().length > 0)")), page.inner_text('.sess-foot'))
    session_ok(pw, be, w1, 'workout, phone', width=390)
    def w2(page):
        day(page)
        check('desktop: no focus bar, the footer has Finish', page.is_hidden('#focusbar') and page.locator('.sess-foot .fin-row').is_visible())
    session_ok(pw, be, w2, 'workout, desktop', width=1280)
    def w3(page):
        day(page)
        check('German: the next button is one complete accessible name', page.get_attribute('#focus-next', 'aria-label') == 'Nächste Übung: Row', page.get_attribute('#focus-next', 'aria-label'))
        check('German: the button text fits its box', page.evaluate("(() => { const b = document.querySelector('#focus-finish'); const s = b.querySelector('span'); return s.scrollWidth <= s.clientWidth + 1; })()"))
    session_ok(pw, be, w3, 'workout, German', width=360, lang='de')
done()
