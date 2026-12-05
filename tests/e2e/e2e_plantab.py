"""First run, Plan tab and Exercises tab (audit 05): the plan check never says "Nothing to fix" above a muscle under its range, a status line under
the Plan title, an empty Plan, one "..." menu per day card with an Undo, the miss-a-day toggle with an Undo, one-line day cards in the preview,
the Exercises tab without "For you" while searching, one row of chips, pages, the shoulder flag only with a note, and a body part that must be chosen."""
import re, subprocess, time, datetime
from playwright.sync_api import sync_playwright
from harness import *

D = datetime.date.today().isoformat()
EX = {'squat': ('Back squat', 'Legs'), 'bench': ('Bench press', 'Chest'), 'row': ('Barbell row', 'Back'), 'rdl': ('Romanian deadlift', 'Legs')}

def seed(be, sets=3, extra_root=None, templates=True):
    root = {'app': 'yes-coach', 'schema': 1, 'intro_seen': True, 'profile': {'experience': 'some', 'session_length': 'medium', 'days_per_week': 2},
            'schedule': {'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Thu'], 'rotation': ['a', 'b']}}
    root.update(extra_root or {})
    be.docs.append({'path': 'yc', 'data': root})
    for k, (nm, g) in EX.items():
        be.docs.append({'path': 'yc/exercises/' + k, 'data': {'name': nm, 'group': g, 'category': 'strength', 'unit': 'kg', 'better': 'higher'}})
    if not templates: return
    for i, (tid, ids) in enumerate((('a', ['squat', 'bench', 'row']), ('b', ['rdl', 'bench', 'row']))):
        be.docs.append({'path': 'yc/templates/' + tid, 'data': {'name': tid.upper(), 'order': i, 'kind': 'Other', 'focus': '', 'items': [
            {'ex': ex, 'order': j + 1, 'sets': sets, 'reps': '8 to 12', 'target': '', 'target_at': D, 'rest_s': 120, 'note': None} for j, ex in enumerate(ids)]}})

def cfg(page, **lists):
    def fix(r):
        t = r.fetch().text()
        for k, v in lists.items(): t = re.sub(k + r": \[[^\]]*\]", '%s: [%s]' % (k, v), t, count=1)
        r.fulfill(status=200, content_type='application/javascript', body=t)
    page.route('**/config.js*', fix)
    page.goto(BASE); page.wait_for_selector('#today-card', timeout=8000)

def to_plan(page):
    page.click('#tab-plan'); page.wait_for_selector('.pw-top', timeout=8000); page.wait_for_timeout(300)

def to_ex(page):
    page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-list .xl-row', timeout=8000); page.wait_for_timeout(300)

ME = "'alice@example.com'"
server = serve()
try:
    with sync_playwright() as pw:
        # 1. a muscle under its range is a suggestion in the list, never "Nothing to fix" above red muscles; the status line says so
        be = Backend(); seed(be)
        def s1(page):
            cfg(page, planCheckOnly=ME); to_plan(page)
            card = page.locator('#plan-check'); text = card.inner_text()
            check('Nothing to fix is not said above low muscles', 'Nothing to fix' not in text, text)
            check('a muscle under its range is a finding with its range', re.search(r'(Chest|Triceps|Biceps|Calves|Side delts|Rear delts) [\d.]+ sets a week, range \d+ to \d+', text) is not None, text)
            low = page.locator('#plan-check li.bad')
            check('and it is not an error (not red), the card says suggestions', low.count() == 0 and 'suggestions' in text.lower(), text)
            check('no Fix my plan for suggestions', page.locator('#pc-fix').count() == 0)
            st = page.locator('#pc-status')
            check('a status line under the title says how many', st.count() == 1 and re.search(r'Plan check: \d+ suggestions?', st.inner_text()) is not None, st.inner_text() if st.count() else '')
            check('the page title is Plan', page.locator('.pw-top h2').text_content().strip() == 'Plan')
            check('the top button is not coral', 'pop' not in (page.locator('.pw-top button').first.get_attribute('class') or ''))
            page.evaluate('window.scrollTo(0, 0)')
            page.click('#pc-status'); page.wait_for_timeout(300)
            check('the status line scrolls to the card', page.evaluate("window.scrollY") > 100 and page.evaluate("document.querySelector('#plan-check').getBoundingClientRect().top") < 600)
            check('the range does not wrap', page.evaluate("(() => { document.querySelector('#pc-mus-tog').click(); return [...document.querySelectorAll('.pc-mus .note')].every((n) => n.getBoundingClientRect().height < 30); })()"))
        errs = session(pw, be, ALICE, s1, width=390); check('no page errors (check)', not errs, errs)

        # 2. the plan check, easier week, effort tap and calendar link have their own lists
        be = Backend(); seed(be)
        def s2(page):
            cfg(page, planCheckOnly="'bob@example.com'"); to_plan(page)
            check('not on the plan check list: no card and no status', page.locator('#plan-check').count() == 0 and page.locator('#pc-status').count() == 0)
        errs = session(pw, be, ALICE, s2, width=390); check('no page errors (gate)', not errs, errs)

        # 3. an empty plan: the block Train has, and no schedule controls
        be = Backend(); seed(be, templates=False, extra_root={'schedule': {'enabled': True, 'mode': 'fixed', 'week': {}}})
        def s3(page):
            page.goto(BASE); page.wait_for_selector('#today-card', timeout=8000); to_plan(page)
            check('empty Plan says no training days yet', 'No training days yet' in page.inner_text('#editor'), page.inner_text('#editor'))
            check('with Build my plan and Create a training day', page.locator('#plan-build').count() == 1 and page.locator('#plan-create').count() == 1)
            check('no weekday chips or miss-a-day control', page.locator('.pw-set').count() == 0 and page.locator('.pw-board').count() == 0)
        errs = session(pw, be, ALICE, s3, width=390); check('no page errors (empty plan)', not errs, errs)

        # 4. one "..." menu per day card: move, remove with a name and an Undo, change to
        be = Backend(); seed(be)
        def s4(page):
            page.goto(BASE); page.wait_for_selector('#today-card', timeout=8000); to_plan(page)
            check('a card has Edit day and one more button, not four', page.locator('.pw-card >> nth=0 >> .pw-acts > button:visible').count() == 2, page.locator('.pw-card >> nth=0 >> .pw-acts > button:visible').count())
            check('the menu is closed', page.locator('.pw-menu >> nth=0').is_hidden())
            page.click('.pw-card >> nth=0 >> .pw-more-btn')
            menu = page.locator('.pw-card >> nth=0 >> .pw-menu').inner_text()
            check('menu: move earlier, move later, remove from your week, change to', all(x in menu for x in ('Move earlier', 'Move later', 'Remove A from your week', 'Change to')), menu)
            check('the first card cannot move earlier', page.locator('.pw-card >> nth=0 >> .pw-menu button:has-text("Move earlier")').is_disabled())
            page.click('.pw-card >> nth=0 >> .pw-menu button:has-text("Remove A from your week")')
            sched = lambda: next(d['data'] for d in reversed(be.docs) if d['path'] == 'yc')['schedule']
            check('removed from the week', until(lambda: sched()['rotation'] == ['b']), sched())
            check('the toast offers Undo', page.is_visible('#toast-undo') and 'out of your week' in page.inner_text('#toast-text'), page.inner_text('#toast-text'))
            page.click('#toast-undo')
            check('Undo puts it back', until(lambda: sched()['rotation'] == ['a', 'b']), sched())
            # the miss-a-day toggle has an Undo too
            page.click('.pw-mode button:has-text("Skip it")')
            check('Skip it is stored', until(lambda: sched()['mode'] == 'fixed'), sched())
            check('and the toast has Undo', page.is_visible('#toast-undo') and 'skipped' in page.inner_text('#toast-text'), page.inner_text('#toast-text'))
            page.click('#toast-undo')
            check('Undo goes back to moving to the next day', until(lambda: sched()['mode'] == 'rotation'), sched())
        errs = session(pw, be, ALICE, s4, width=390); check('no page errors (menu)', not errs, errs)

        # 5. Workouts a week is one row; the Edit day page
        be = Backend(); seed(be)
        def s5(page):
            page.goto(BASE); page.wait_for_selector('#today-card', timeout=8000); to_plan(page)
            ys = page.evaluate("[...document.querySelectorAll('.pw-days[aria-label=\"Workouts a week\"] .pk-chip')].map((c) => Math.round(c.getBoundingClientRect().top))")
            check('Workouts a week: 7 chips on one row', len(ys) == 7 and len(set(ys)) == 1, ys)
            page.click('.pw-card >> nth=0 >> text=Edit day'); page.wait_for_selector('#ed-name', timeout=5000)
            check('the day name is said once (title is Edit day)', page.locator('#editor .bar h2').text_content().strip() == 'Edit day' and page.input_value('#ed-name') == 'A')
            page.click('.pw-tap >> nth=0')
            check('Target says the app suggests the weight when empty', page.get_attribute('#ed-target-0', 'placeholder') == 'App suggests')
            check('the type label is just Type', page.locator('#editor summary', has_text='type of day').count() == 1)
            page.click('.pw-daymore summary'); check('Type', 'Type (sets' not in page.inner_text('.pw-daymore'), page.inner_text('.pw-daymore'))
            page.click('#editor .pw-more-btn >> nth=0')
            check('one way to reorder besides the handle: a menu with Move up/down/Remove', page.locator('.pw-det .pw-menu button').count() == 3 and 'Remove Back squat from A' in page.inner_text('.pw-det .pw-menu'), page.inner_text('.pw-det .pw-menu'))
            page.click('#ed-remove-0')
            check('removing an exercise gives an Undo', page.is_visible('#toast-undo') and page.locator('.pw-tap').count() == 2)
            page.click('#toast-undo')
            check('and Undo brings it back first', until(lambda: page.locator('.pw-tap').count() == 3 and 'Back squat' in page.locator('.pw-tap >> nth=0').inner_text()))
            # replace: heading, verb, same muscle first
            page.click('.pw-tap >> nth=1'); page.click('.pw-det button:has-text("Replace")')
            page.wait_for_selector('.pk-heading', timeout=3000)
            check('the picker says what is replaced', page.inner_text('.pk-heading') == 'Replace Bench press with…', page.inner_text('.pk-heading'))
            check('and starts on the same muscle', page.get_attribute('.pk-chip[aria-pressed="true"]', 'aria-pressed') == 'true' and page.locator('.pk-chip[aria-pressed="true"]').text_content().strip() == 'Chest', page.locator('.pk-chip[aria-pressed="true"]').text_content())
            check('the verb is Use', 'Use' == page.locator('.pk-go:visible >> nth=0').text_content().strip(), page.locator('.pk-go:visible >> nth=0').text_content())
        errs = session(pw, be, ALICE, s5, width=390); check('no page errors (edit day)', not errs, errs)

        # 6. the Exercises tab
        be = Backend(); seed(be)
        def s6(page):
            page.goto(BASE); page.wait_for_selector('#today-card', timeout=8000); to_ex(page)
            check('the search says Search exercises', page.get_attribute('#xl-search', 'placeholder') == 'Search exercises')
            check('a first page of rows, not all 300', page.locator('#xl-list .xl-row:visible').count() <= 40 and page.is_visible('#xl-more'), page.locator('#xl-list .xl-row:visible').count())
            ys = page.evaluate("[...document.querySelectorAll('#xl-tabs .pk-chip')].map((c) => Math.round(c.getBoundingClientRect().top))")
            check('categories are one row of chips', len(ys) == 8 and len(set(ys)) == 1, ys)
            check('For you shows when nothing is searched', page.is_visible('#xr-sec'))
            page.fill('#xl-search', 'bench'); page.wait_for_timeout(200)
            check('For you is hidden while searching', not page.is_visible('#xr-sec'))
            page.fill('#xl-search', ''); page.click('#xl-tabs [data-xt="Chest"]'); page.wait_for_timeout(200)
            check('and while a category is chosen', not page.is_visible('#xr-sec'))
            page.click('#xl-tabs [data-xt="All"]'); page.wait_for_timeout(200)
            check('it comes back', page.is_visible('#xr-sec'))
            check('no shoulder flags without a shoulder note', 'Shoulder:' not in page.inner_text('#xl-list'))
            page.click('#xl-more'); page.wait_for_timeout(200)
            check('Show more adds a page', 40 < page.locator('#xl-list .xl-row:visible').count() <= 80)
            page.click('#xl-list .xl-row:visible >> nth=0')
            check('the button says Add to a training day', page.locator('#xl-list .xl-detail:visible button', has_text='Add to a training day').count() == 1)
            page.click('#xl-new')
            check('body part has no preselected value', page.input_value('#xl-f-group') == '')
            page.fill('#xl-f-name', 'Zottman thing'); page.click('#xl-form button[type=submit]')
            check('a body part is required', 'Choose a body part' in page.inner_text('#xl-f-msg'), page.inner_text('#xl-f-msg'))
            check('placeholders look like examples', 'For example' in page.get_attribute('#xl-f-inc', 'placeholder'))
        errs = session(pw, be, ALICE, s6, width=390); check('no page errors (exercises)', not errs, errs)
        be = Backend(); seed(be, extra_root={'export_ctx': 'My right shoulder hurts when pressing.'})
        def s7(page):
            page.goto(BASE); page.wait_for_selector('#today-card', timeout=8000); to_ex(page)
            check('with a shoulder note the flags show', 'Shoulder:' in page.inner_text('#xl-list'))
        errs = session(pw, be, ALICE, s7, width=390); check('no page errors (shoulder)', not errs, errs)

        # 7. the landing page says what is free and that weights are in kg or lb
        be = Backend(); seed(be)
        def s8(page):
            t = page.inner_text('.hm-free')
            check('the landing line names what is free', all(x in t for x in ('rest timer', 'plates', 'progression', 'unlimited')) and 'Weights in kg or lb' in t, t)
        errs = session(pw, be, ALICE, s8, width=390, home=True); check('no page errors (landing)', not errs, errs)

        # 8. the first run: no "Days a week" note, a short preview with one-line days and the action within reach, the length behind Change
        be = Backend()
        def s9(page):
            page.wait_for_selector('#wz-go', timeout=8000)
            check('question 1 has no "Days a week" note', 'Days a week' not in page.inner_text('#wiz'), page.inner_text('#wiz'))
            for _ in range(3):
                until(lambda: page.is_visible('#wz-go')); page.click('#wz-go'); page.wait_for_timeout(150)
            until(lambda: page.is_visible('#wz-start'), 6)
            t = page.inner_text('#wiz')
            check('Missed workouts is not said in the first preview', 'Missed workouts move' not in t, t)
            heads = page.locator('#wiz .wz-dayhead')
            check('each day is one line with its number of exercises', heads.count() >= 2 and re.search(r'\d+ exercises', heads.first.inner_text()) is not None, heads.first.inner_text())
            check('the exercises are closed until a day is tapped', page.locator('#wiz .wz-day ul:visible').count() == 0)
            heads.first.click()
            check('a tap opens the day', page.locator('#wiz .wz-day ul:visible').count() == 1 and heads.first.get_attribute('aria-expanded') == 'true')
            check('the workout length is behind Change', page.locator('#wiz [role=radiogroup][aria-label="Workout length"]').count() == 0 and 'Workouts of about 60 minutes.' in t)
            page.click('#wiz button[aria-label="Change workout length"]')
            check('Change opens the length', page.locator('#wiz [aria-label="Workout length"] button').count() == 3)
            check('Start training is in view without scrolling to the end', page.evaluate("document.querySelector('#wz-start').getBoundingClientRect().bottom") <= 900, page.evaluate("document.querySelector('#wz-start').getBoundingClientRect().bottom"))
            check('and the bar is sticky', page.evaluate("getComputedStyle(document.querySelector('#wz-start').closest('.wz-sticky')).position") == 'sticky')
        errs = session(pw, be, ALICE, s9, width=390); check('no page errors (preview)', not errs, errs)

        # 9. German day names are long ("Ganzkörper A"): a name breaks between words, never inside one
        be = Backend()
        def s10(page):
            page.wait_for_selector('#wz-go', timeout=8000)
            for _ in range(3):
                until(lambda: page.is_visible('#wz-go')); page.click('#wz-go'); page.wait_for_timeout(150)
            until(lambda: page.is_visible('#wiz .wz-dayhead'), 6)
            broken = page.evaluate('''() => [...document.querySelectorAll('#wiz .wz-dayhead .ed-name')].filter((el) => {
              const r = document.createRange(); const tn = el.firstChild; if (!tn) return false;
              const words = tn.textContent.split(/\\s+/); let i = 0;
              return words.some((w) => { const at = tn.textContent.indexOf(w, i); i = at + w.length; r.setStart(tn, at); r.setEnd(tn, at + w.length); return r.getClientRects().length > 1; });
            }).map((el) => el.textContent)''')
            names = page.eval_on_selector_all('#wiz .wz-dayhead .ed-name', 'els => els.map(e => e.textContent)')
            check('German day names do not break inside a word', names and not broken, (names, broken))
        errs = session(pw, be, ALICE, s10, width=390, lang='de'); check('no page errors (German preview)', not errs, errs)
        errs = session(pw, be, ALICE, s10, width=320, lang='de'); check('no page errors (German preview, 320)', not errs, errs)
finally:
    server.terminate()
done()
