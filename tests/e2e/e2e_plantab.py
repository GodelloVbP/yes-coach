"""First run, Plan tab and Exercises tab (audit 05): the plan check never says "Nothing to fix" above a muscle under its range, a status line under
the Plan title, an empty Plan, one "..." menu per day card with an Undo, the miss-a-day toggle with an Undo (in the new look: the pages Plan
check, Training days and the page of a workout), one-line day cards in the preview,
the Exercises tab without "For you" while searching, one row of chips, pages, the shoulder flag only with a note, and a body part that must be chosen."""
import re
from harness import *

EX = {'squat': ('Back squat', 'Legs'), 'bench': ('Bench press', 'Chest'), 'row': ('Barbell row', 'Back'), 'rdl': ('Romanian deadlift', 'Legs')}

def seed(be, sets=3, extra_root=None, templates=True):
    seed_root(be, **dict({'profile': {'experience': 'some', 'session_length': 'medium', 'days_per_week': 2},
                          'schedule': {'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Thu'], 'rotation': ['a', 'b']}}, **(extra_root or {})))
    for k, (nm, g) in EX.items(): seed_exercise(be, k, nm, g)
    if not templates: return
    for i, (tid, ids) in enumerate((('a', ['squat', 'bench', 'row']), ('b', ['rdl', 'bench', 'row']))):
        seed_template(be, tid, tid.upper(), [item(ex, j + 1, sets, '8 to 12', rest_s=120) for j, ex in enumerate(ids)], order=i, kind='Other', focus='')

def to_plan(page):
    page.click('#tab-plan'); page.wait_for_selector('#editor > *' if LOOK2 else '.pw-top', state='attached', timeout=8000); page.wait_for_timeout(300)
def one_line(page, sel):
    """Whether the text of every element that sel finds is on one line."""
    return page.evaluate("(sel) => { const n = [...document.querySelectorAll(sel)]; return n.length > 0 && n.every((x) => { const r = document.createRange(); r.selectNodeContents(x.firstChild); return r.getClientRects().length === 1; }); }", sel)

def to_ex(page):
    page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-list .xl-row', timeout=8000); page.wait_for_timeout(300)

with browse() as pw:
    # 1. a muscle under its range is a suggestion in the list, never "Nothing to fix" above red muscles; the status line says so
    be = Backend(); seed(be)
    def s1new(page):
        to_plan(page)
        row = page.locator('#pl-check')
        check('a line on Plan says how many, not that all is good', re.search(r'\b\d+ tips?$', row.inner_text().strip()) is not None and 'All good' not in row.inner_text(), row.inner_text())
        check('the page title is Plan', page.text_content('#page-h1').strip() == 'Plan')
        check('no button of the page is coral', page.locator('#v-plan .pop:visible').count() == 0)
        page.evaluate('window.scrollTo(0, 400)'); row.click()
        check('the line opens the Plan check, at its top', until(lambda: page.is_visible('#pc-head')) and page.text_content('#page-h1').strip() == 'Plan check' and page.evaluate('window.scrollY') == 0)
        head = page.inner_text('#pc-head'); m = re.match(r'(.+): (\d+) more sets a week$', head, re.I)
        check('Every muscle gets enough is not said above low muscles', page.locator('.pc-mus .low').count() > 0 and m is not None, head)
        mus = {li.locator('.mb-n').text_content().lower(): li.locator('b').text_content() for li in page.locator('.pc-mus li').all()}
        got = re.match(r'([\d.]+) of (\d+) to \d+$', mus.get(m.group(1).lower() if m else '', ''))
        check('the muscle under its range is in the list with its sets and its range, and the number of sets asked for closes the gap', got and float(got.group(1)) < int(got.group(2)) <= float(got.group(1)) + int(m.group(2)) < int(got.group(2)) + 1, (head, mus))
        check('and it is not an error (not red)', page.locator('#editor .bad').count() == 0 and page.evaluate("getComputedStyle(document.querySelector('#pc-head')).color === getComputedStyle(document.body).color"), page.inner_text('#editor'))
        check('no Fix my plan for suggestions', page.locator('#pc-fix').count() == 0)
        check('the names and the numbers do not wrap', one_line(page, '.pc-mus .mb-n') and one_line(page, '.pc-mus b'))
    def s1(page):
        if LOOK2: return s1new(page)
        to_plan(page)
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
        check('the range does not wrap', page.evaluate("(() => { document.querySelector('#pc-mus-tog').click(); return [...document.querySelectorAll('.pc-mus .mus-rng')].every((n) => { const r = document.createRange(); r.selectNodeContents(n); return r.getClientRects().length === 1; }); })()"))
    session_ok(pw, be, s1, 'check', width=390, config={'planCheckOnly': ['alice@example.com']})

    # 2. the plan check, easier week, effort tap and calendar link have their own lists
    be = Backend(); seed(be)
    def s2(page):
        to_plan(page)
        if LOOK2: check('not on the plan check list: no line for it, the other three are there', page.locator('#pl-check').count() == 0 and page.locator('#editor .gorow').count() == 3)
        else: check('not on the plan check list: no card and no status', page.locator('#plan-check').count() == 0 and page.locator('#pc-status').count() == 0)
    session_ok(pw, be, s2, 'gate', width=390, config={'planCheckOnly': ['bob@example.com']})

    # 3. an empty plan: the block Train has, and no schedule controls
    be = Backend(); seed(be, templates=False, extra_root={'schedule': {'enabled': True, 'mode': 'fixed', 'week': {}}})
    def s3(page):
        on_train(page, '#today-card'); to_plan(page)
        check('empty Plan says no training days yet', ('no plan yet' if LOOK2 else 'no training days yet') in page.inner_text('#editor').lower(), page.inner_text('#editor'))
        check('with Build my plan and Create a training day', page.locator('#plan-build').count() == 1 and page.locator('#plan-create').count() == 1)
        if LOOK2: check('no week, no month and no lines to its pages', page.is_hidden('#week') and page.is_hidden('#plan-view') and page.locator('#v-plan .gorow').count() == 0)
        else: check('no weekday chips or miss-a-day control', page.locator('.pw-set').count() == 0 and page.locator('.pw-board').count() == 0)
        if LOOK2:
            page.click('#plan-create')
            check('Make my own opens a new workout with its name ready to type', until(lambda: page.evaluate("document.activeElement.id") == 'ed-name'))
    session_ok(pw, be, s3, 'empty plan', width=390)

    # 4. one "..." menu per day card: move, remove with a name and an Undo, change to
    be = Backend(); seed(be)
    def s4new(page):
        on_train(page, '#today-card'); plan_page(page, 'days')
        sched = lambda: next(d['data'] for d in reversed(be.docs) if d['path'] == 'yc')['schedule']
        rows = page.locator('#pw-board .ord')
        check('a place in the order is one bar, with only an arrow up behind it (not on the first)', [r.locator('button').count() for r in rows.all()] == [1, 2], rows.count())
        rows.nth(1).locator('[aria-label="Move B up"]').click()
        check('the arrow moves it up', until(lambda: sched()['rotation'] == ['b', 'a']), sched())
        rows.nth(0).locator('.slab').click(); page.click('.sheet #pw-down')
        check('Move down in its menu moves it back', until(lambda: sched()['rotation'] == ['a', 'b']), sched())
        check('the menu is closed, and the focus is back in the order', page.locator('.sheet').count() == 0 and page.evaluate("!!document.activeElement.closest('#pw-board .ord')"))
        rows.nth(0).locator('.slab').click()
        menu = page.locator('.sheet .gr-t').all_text_contents()
        check('menu: its page, another workout, move down, take it out; the first cannot move up', menu == ['Name, colour and exercises', 'Another workout here', 'Move down', 'Take it out'], menu)
        page.click('.sheet #pw-out')
        check('removed from the week', until(lambda: sched()['rotation'] == ['b']), sched())
        check('the toast offers Undo', page.is_visible('#toast-undo') and 'A is out of your order' in page.inner_text('#toast-text'), page.inner_text('#toast-text'))
        page.click('#toast-undo')
        check('Undo puts it back', until(lambda: sched()['rotation'] == ['a', 'b']), sched())
        # what a missed day does has an Undo too
        page.click('#pw-mode button:has-text("Skip it")')
        check('Skip it is stored', until(lambda: sched()['mode'] == 'fixed'), sched())
        check('and the toast has Undo', page.is_visible('#toast-undo') and 'skipped' in page.inner_text('#toast-text'), page.inner_text('#toast-text'))
        page.click('#toast-undo')
        check('Undo goes back to moving to the next day', until(lambda: sched()['mode'] == 'rotation') and page.get_attribute('#pw-mode button:has-text("Do it next time")', 'aria-checked') == 'true', sched())
    def s4(page):
        if LOOK2: return s4new(page)
        on_train(page, '#today-card'); to_plan(page)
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
    session_ok(pw, be, s4, 'menu', width=390)

    # 5. Workouts a week is one row; the Edit day page
    be = Backend(); seed(be)
    def s5(page):
        on_train(page, '#today-card')
        if LOOK2:
            plan_page(page, 'days')
            check('Workouts a week is folded: it is as many as the days', page.inner_text('#pw-less summary') == '2 workouts a week' and not page.is_visible('.pw-nums'), page.inner_text('#pw-less'))
            page.click('#pw-less summary')
        else: to_plan(page)
        ys = page.evaluate("[...document.querySelectorAll('.pw-days[aria-label=\"Workouts a week\"] .pk-chip')].map((c) => Math.round(c.getBoundingClientRect().top))")
        check('Workouts a week: 7 chips on one row', len(ys) == 7 and len(set(ys)) == 1, ys)
        plan_workout(page, 'A')
        title = lambda: page.locator('#editor .bar h2' if OLD_MENUS else '#page-h1').text_content().strip()
        if LOOK2:
            check('the page is called after the workout, and its name can be changed there', title() == 'A' and page.input_value('#ed-name') == 'A' and page.text_content('label[for=ed-name]') == 'Name', title())
            page.fill('#ed-name', 'Upper')
            check('a new name is saved and is the title of the page', until(lambda: (doc(be, 'yc/templates/a') or {}).get('name') == 'Upper' and title() == 'Upper'), (doc(be, 'yc/templates/a').get('name'), title()))
            page.fill('#ed-name', 'A'); until(lambda: doc(be, 'yc/templates/a')['name'] == 'A')
        else: check('the day name is said once (title is Edit day)', title() == 'Edit day' and page.input_value('#ed-name') == 'A')
        page.click('.pw-tap >> nth=0')
        if LOOK2:
            check('the weight says Auto when empty: the app works it out', page.get_attribute('#ed-target-0', 'placeholder') == 'Auto', page.get_attribute('#ed-target-0', 'placeholder'))
            for b in ('Sets up', 'Reps up', 'kg up', 'kg up', 'kg down'): page.locator('.pw-det').get_by_role('button', name=b, exact=True).click()
            it = lambda: {k: str(doc(be, 'yc/templates/a')['items'][0].get(k)) for k in ('sets', 'reps', 'target')}
            check('plus and minus change the sets, both ends of the reps and the weight', until(lambda: it() == {'sets': '4', 'reps': '9 to 13', 'target': page.input_value('#ed-target-0')}) and float(it()['target']) > 0, it())
        else: check('Target says the app suggests the weight when empty', page.get_attribute('#ed-target-0', 'placeholder') == 'App suggests')
        check('the type label is just Type', page.locator('#editor summary', has_text='type of day').count() == 1)
        page.click('.pw-daymore summary'); check('Type', 'Type (sets' not in page.inner_text('.pw-daymore'), page.inner_text('.pw-daymore'))
        if LOOK2:
            links = page.locator('.pw-det .pw-links button:visible').all_text_contents()
            check('besides the handle: Replace, the rest, Move down and Remove; the first cannot move up', links == ['Replace', 'Rest 2:00', 'Move down', 'Remove'] and page.get_attribute('#ed-remove-0', 'aria-label') == 'Remove Back squat from A', links)
        else:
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
    session_ok(pw, be, s5, 'edit day', width=390)

    # 6. the Exercises tab
    be = Backend(); seed(be)
    def s6(page):
        on_train(page, '#today-card'); to_ex(page)
        check('the search says what it searches', re.fullmatch(r'Search \d+ exercises' if LOOK2 else 'Search exercises', page.get_attribute('#xl-search', 'placeholder')), page.get_attribute('#xl-search', 'placeholder'))
        check('a first page of rows, not all 300', page.locator('#xl-list .xl-row:visible').count() <= 40 and page.is_visible('#xl-more'), page.locator('#xl-list .xl-row:visible').count())
        ys = page.evaluate("[...document.querySelectorAll('#xl-tabs .pk-chip')].map((c) => Math.round(c.getBoundingClientRect().top))")
        check('categories are one row of chips', len(ys) == (9 if LOOK2 else 8) and len(set(ys)) == 1, ys)
        if LOOK2: page.click('#xl-tabs [data-xt="For you"]'); check('For you takes the place of the list', page.is_hidden('#xl-list'))
        check('For you shows when nothing is searched', page.is_visible('#xr-sec'))
        page.fill('#xl-search', 'bench'); page.wait_for_timeout(200)
        check('For you is hidden while searching', not page.is_visible('#xr-sec') and page.is_visible('#xl-list'))
        page.fill('#xl-search', ''); page.click('#xl-tabs [data-xt="Chest"]'); page.wait_for_timeout(200)
        on = lambda: page.locator('#xl-tabs [aria-pressed="true"]').get_attribute('data-xt')
        page.fill('#xl-search', 'bench'); page.wait_for_timeout(200); check('a search stays in the body part you chose', on() == 'Chest' and page.locator('#xl-list .xl-row:visible').count() > 0, on())
        page.fill('#xl-search', 'barbell curl'); page.wait_for_timeout(200)
        check('what is not in it is found in the others', on() == 'All' and page.locator('#xl-list .xl-row:visible').count() > 0, (on(), page.locator('#xl-list .xl-row:visible').count()))
        page.fill('#xl-search', ''); page.click('#xl-tabs [data-xt="Chest"]'); page.wait_for_timeout(200)
        check('and while a category is chosen', not page.is_visible('#xr-sec'))
        page.click('#xl-tabs [data-xt="All"]'); page.wait_for_timeout(200)
        if not LOOK2: check('it comes back', page.is_visible('#xr-sec'))
        check('no shoulder flags without a shoulder note', 'Shoulder:' not in page.inner_text('#xl-list'))
        page.click('#xl-more'); page.wait_for_timeout(200)
        check('Show more adds a page', 40 < page.locator('#xl-list .xl-row:visible').count() <= 80)
        page.click('#xl-list .xl-row:visible >> nth=0')
        check('the button says where it goes', page.locator(XL_DETAIL + ':visible button', has_text='Add to a workout' if LOOK2 else 'Add to a training day').count() == 1)
        if LOOK2: page.click('#nav-back')
        page.click('#xl-new')
        check('body part has no preselected value', page.input_value('#xl-f-group') == '')
        page.fill('#xl-f-name', 'Zottman thing'); page.click('#xl-form button[type=submit]')
        check('a body part is required', 'Choose a body part' in page.inner_text('#xl-f-msg'), page.inner_text('#xl-f-msg'))
        check('placeholders look like examples', 'For example' in page.get_attribute('#xl-f-inc', 'placeholder'))
    session_ok(pw, be, s6, 'exercises', width=390)
    be = Backend(); seed(be, extra_root={'export_ctx': 'My right shoulder hurts when pressing.'})
    def s7(page):
        on_train(page, '#today-card'); to_ex(page)
        check('with a shoulder note the flags show', 'Shoulder:' in page.inner_text('#xl-list'))
        if LOOK2: page.locator('#xl-list .xl-row:visible', has_text='Shoulder:').first.click(); check('and on the page of the exercise', 'Shoulder:' in page.inner_text(XL), page.inner_text(XL))
    session_ok(pw, be, s7, 'shoulder', width=390)

    # 7. the landing page says what is free (kg or lb is in the FAQ, not here)
    be = Backend(); seed(be)
    def s8(page):
        if LOOK2: page.locator('.hm-fold > summary', has_text='Why is it free?').click()
        t = page.inner_text('.hm-free')
        check('the landing line names what is free', all(x in t for x in ('rest timer', 'plate calculator', 'suggested weights', 'no limits')) and 'kg or lb' not in t, t)
    session_ok(pw, be, s8, 'landing', width=390, home=True)

    # 8. the first run: no "Days a week" note, a short preview with one-line days and the action within reach, the length behind Change
    be = Backend()
    def s9(page):
        page.wait_for_selector('#wiz .wz-opt', timeout=8000)
        check('question 1 has no "Days a week" note', 'Days a week' not in page.inner_text('#wiz'), page.inner_text('#wiz'))
        for _ in range(3):
            wz_next(page); page.wait_for_timeout(150)
        until(lambda: page.is_visible('#wz-start'), 6)
        t = page.inner_text('#wiz')
        check('Missed workouts is not said in the first preview', 'Missed workouts move' not in t, t)
        heads = page.locator('#wiz .wz-day > button')
        if LOOK2: check('each day is one bar with its weekday and its name', heads.count() == 3 and re.fullmatch(r'\w{3}\s+Full body A', heads.first.text_content().replace('Full', ' Full')) is not None, heads.first.text_content())
        else: check('each day is one line with its number of exercises', heads.count() >= 2 and re.search(r'\d+ exercises', heads.first.inner_text()) is not None, heads.first.inner_text())
        check('the exercises are closed until a day is tapped', page.locator('#wiz .wz-day ul:visible').count() == 0)
        heads.first.click()
        check('a tap opens the day', until(lambda: page.locator('#wiz .wz-day ul:visible').count() == 1 and heads.first.get_attribute('aria-expanded') == 'true'))
        check('the workout length is behind Change', page.locator('#wiz [role=radiogroup][aria-label="Workout length"]').count() == 0 and ('days a week, about 60 minutes.' if LOOK2 else 'Workouts of about 60 minutes.') in t)
        page.click('#wiz button[aria-label="Change workout length"]')
        check('Change opens the length', page.locator('#wiz [aria-label="Workout length"] button').count() == 3)
        check('Start training is in view without scrolling to the end', page.evaluate("document.querySelector('#wz-start').getBoundingClientRect().bottom") <= 900, page.evaluate("document.querySelector('#wz-start').getBoundingClientRect().bottom"))
        check('and the bar is sticky', page.evaluate("getComputedStyle(document.querySelector('#wz-start').closest('.wz-sticky')).position") == 'sticky')
    session_ok(pw, be, s9, 'preview', width=390)

    # 9. German day names are long ("Ganzkörper A"): a name breaks between words, never inside one
    be = Backend()
    def s10(page):
        page.wait_for_selector('#wiz .wz-opt', timeout=8000)
        for _ in range(3):
            wz_next(page); page.wait_for_timeout(150)
        until(lambda: page.is_visible('#wiz .wz-day'), 6)
        broken = page.evaluate('''() => [...document.querySelectorAll('#wiz .wz-day > button :is(.ed-name, .sl-n)')].filter((el) => {
          const r = document.createRange(); const tn = el.firstChild; if (!tn) return false;
          const words = tn.textContent.split(/\\s+/); let i = 0;
          return words.some((w) => { const at = tn.textContent.indexOf(w, i); i = at + w.length; r.setStart(tn, at); r.setEnd(tn, at + w.length); return r.getClientRects().length > 1; });
        }).map((el) => el.textContent)''')
        names = page.eval_on_selector_all('#wiz .wz-day > button :is(.ed-name, .sl-n)', 'els => els.map(e => e.textContent)')
        check('German day names do not break inside a word', names and not broken, (names, broken))
    session_ok(pw, be, s10, 'German preview', width=390, lang='de')
    session_ok(pw, be, s10, 'German preview, 320', width=320, lang='de')
done()
