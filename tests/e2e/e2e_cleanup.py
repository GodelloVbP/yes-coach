"""The design clean-up: no wallpaper, shorter Train copy with calmer buttons, and Food with the log ahead of the setup."""
from harness import *

OTHER = weekday_in(3)

def seed(be, root=None, weekday=None):
    seed_root(be, **dict({'settings': {'show_calories': True}}, **(root or {})))
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 2)], weekday=weekday or WEEKDAY)

with browse() as pw:
    # ---- 1. Train
    be = Backend(); seed(be)
    def s1(page):
        on_train(page)
        check('no wallpaper behind the pages', page.evaluate("getComputedStyle(document.body, '::after').content") == 'none')
        if LOOK2:  # the week and the calendar button are on Plan
            check('today keeps the one coral action', page.evaluate("[...document.querySelectorAll('#v-train .pop')].filter((e) => e.checkVisibility()).map((e) => e.id)") == ['btn-start'])
            on_week(page)
            check('the week needs no hint', page.is_hidden('#wk-hint'))
            sheet = day_open(page, TODAY)
            check('the open day has one Start, the only one on screen', sheet.locator('.wk-start').count() == 1 and page.is_hidden('#btn-start'))
            check('Move, Replace and Skip are there', all(sheet.locator(x).count() == 1 for x in ('.wk-move', '.wk-replace', '.wk-remove')))
            plan_page(page, 'days')
            check('Add to calendar is outlined, not the main button', page.is_visible('#btn-cal') and 'pop' not in page.get_attribute('#btn-cal', 'class'))
            return
        check('the week hint is one short line', page.inner_text('#wk-hint') == 'Tap a day for details. Drag to reschedule.', page.inner_text('#wk-hint'))
        check('Add to calendar is outlined, not the main button', 'pop' not in page.get_attribute('#btn-cal', 'class'))
        check('today keeps the one coral action', 'pop' in page.get_attribute('#btn-start', 'class'))
        page.click('#wk-rows .wk-blk.is-today')
        check('the day sheet does not start today again: Start is on the card above', page.locator('#wk-sheet .wk-start').count() == 0 and page.locator('#btn-start').count() == 1)
        check('Move to, Replace with and Remove session are still there', page.locator('#wk-sheet .wk-mv:not(.wk-replace)').count() == 1 and page.locator('#wk-sheet .wk-replace').count() == 1 and page.locator('#wk-sheet .wk-remove').count() == 1)
    session_ok(pw, be, s1, 'train', width=390)

    be = Backend(); seed(be, weekday=OTHER)
    def s1b(page):
        on_train(page, '#today-card .t-head')
        card = page.text_content('#today-card')
        if LOOK2:
            check('a rest day says so in the heading alone', page.text_content('#today-card .t-head') == 'Rest day' and card.lower().count('rest day') == 1 and 'No workout planned today.' not in card, card)
            more = page.inner_text('#today-more').lower()
            check('under it the next workout with its exercises', 'next workout' in more and page.text_content('#today-next .sl-n') == 'Push day' and page.locator('#today-more .lifts .lift').count() > 0, more)
            page.click('#today-next'); check('a tap shows it in the week', until(lambda: page.is_visible('#v-plan') and page.locator('.dayin').count() == 1)); page.click('#tab-train'); page.wait_for_selector('#btn-anyway')
            page.click('#btn-anyway'); pick_slab(page, 'Push day')
            check('the next workout can still be started', until(lambda: page.locator('#btn-start').count() == 1) and page.text_content('#today-card .t-head') == 'Push day', page.text_content('#today-card'))
            return
        check('a rest day says so in the heading alone', 'Rest day' in card and 'No workout planned today.' not in card and 'Train anyway' not in card and 'Pick any day below' not in card, card)
        check('the next workout can still be started', page.locator('#btn-start').count() == 1)
    session_ok(pw, be, s1b, 'rest day', width=390)

    # ---- 2. the plan preview, in German
    be = Backend()
    def s2(page):
        for i in range(3):
            wz_next(page); page.wait_for_timeout(150)
            if i == 0: check('questions, German: Go back is the way back, not the body part', page.locator('#wiz button', has_text='Zurück').count() == 1 and 'Rücken' not in page.inner_text('#wiz'), page.inner_text('#wiz'))
        until(lambda: page.is_visible('#wz-start'))
        t = page.inner_text('#wiz')
        if LOOK2: check('preview, German: a weekday on every bar, and when it starts', page.locator('#wiz .wz-slab .sl-d').count() == 3 and 'Erstes Training' in t and 'Heute' in page.text_content('#wiz'), t[:300])
        else: check('preview, German: first workout and training days', 'Erstes Training:' in t and 'Trainingstage:' in t, t[:300])
        check('preview, German: no missed workouts line (moved out of the preview)', 'Verpasste Trainings' not in t)
    session_ok(pw, be, s2, 'preview', width=390, lang='de')

    # ---- 3. Food, nothing set up yet, on a phone
    be = Backend(); seed(be, root={'ask_cal': True, 'settings': {}})
    def s3(page):
        page.set_viewport_size({'width': 390, 'height': 844})
        page.click('#tab-food'); page.wait_for_selector('#fd-body:not([hidden])', timeout=8000); page.wait_for_timeout(500)
        if LOOK2:
            check('the calorie question is still asked', page.is_visible('#fd-askcal'))
            check('Add food is on screen at 390 x 844, calorie question and all', page.evaluate("document.querySelector('#fd-go-add').getBoundingClientRect().bottom < document.querySelector('.mainnav').getBoundingClientRect().top"))
            check('then what you ate, then the pages below', page.evaluate("(() => { const t = (s) => document.querySelector(s).getBoundingClientRect().top; return t('#fd-go-add') < t('#fd-list') && t('#fd-list') < t('#fd-go-targets') && t('#fd-go-targets') < t('#fd-go-mine') && t('#fd-go-mine') < t('#fd-go-trend'); })()"))
            food_page(page, 'mine')
            check('New meal is the main button, New food is outlined', 'pop' in page.get_attribute('#fd-meal-new', 'class') and 'pop' not in page.get_attribute('#fd-own-new', 'class'))
            food_page(page, 'targets')
            check('the suggestion is under Daily targets', page.is_visible('#fd-sug') and page.locator('#fd-targets #fd-sug').count() == 1)
            return
        r = page.evaluate("""() => {
          const q = (s) => document.querySelector(s), top = (s) => q(s).getBoundingClientRect().top, bottom = (s) => q(s).getBoundingClientRect().bottom;
          return { search: [Math.round(top('#fd-name')), Math.round(bottom('#fd-name'))], nav: Math.round(top('.mainnav')), eaten: top('#fd-list'), own: top('#fd-ownfoods'), targets: top('#fd-targets'), trends: top('#fd-range') > 0 ? top('#fd-range') : 0, sugTop: !!q('#fd-sug-top') };
        }""")
        check('Add food search is on screen at 390 x 844, calorie question and all', r['search'][1] < r['nav'], r)
        check('the calorie question is still asked', page.is_visible('#fd-askcal'))
        check('Eaten comes before Your own foods', r['eaten'] < r['own'], r)
        check('Your own foods comes before Daily targets', r['own'] < r['targets'], r)
        check('the suggestion above the day is gone', not r['sugTop'])
        order = page.evaluate("[...document.querySelectorAll('#fd-list, #fd-ownfoods')].map((e) => e.id)")
        check('keyboard order follows: Eaten, then Your own foods', order == ['fd-list', 'fd-ownfoods'], order)
        check('own foods: one short line under the heading', page.text_content('#fd-ownfoods > .note') == 'Enter the numbers from its label.', page.text_content('#fd-ownfoods > .note'))
        check('Create a food is outlined', 'pop' not in page.get_attribute('#fd-own-new', 'class'))
        check('the suggestion lives inside Daily targets', page.locator('#fd-targets #fd-sug').count() == 1)
        check('Daily targets is not opened for you', page.get_attribute('#fd-targets', 'open') is None)
    session_ok(pw, be, s3, 'food', width=390)

    # ---- 4. calories hidden: the note sits in Daily targets and still leads to Settings
    be = Backend(); seed(be, root={'settings': {'show_calories': False}})
    def s4(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-body:not([hidden])', timeout=8000)
        check('the note is not in the main flow', page.locator('#fd-body > #fd-off').count() == 0 and page.locator('#fd-targets #fd-off').count() == 1)
        food_page(page, 'targets')
        if OLD_MENUS:
            check('it says calories are hidden', until(lambda: page.is_visible('#fd-off')) and 'Calories are hidden.' in page.inner_text('#fd-off'), page.inner_text('#fd-off'))
            check('the link is Show calories', page.inner_text('#fd-off-go').strip().lower() == 'show calories', page.inner_text('#fd-off-go'))
            page.click('#fd-off-go')
            check('it goes to Settings and does not switch calories on by itself', until(lambda: page.is_visible('#v-settings')) and page.evaluate("document.querySelector('#fd-off') && !document.querySelector('#fd-off').hidden"), page.evaluate("location.hash"))
        else:  # the setting itself is here, so no link to it
            sw = page.locator('#fd-targets #set-cal')
            check('Show calories is here, off', until(lambda: sw.is_visible()) and not sw.is_checked() and not page.is_visible('#fd-off'))
            check('and nowhere else', page.locator('#set-cal').count() == 1)
            sw.click()
            check('it switches calories on, and you stay on Food', until(lambda: (root_data(be).get('settings') or {}).get('show_calories') is True) and page.is_visible('#v-food'), root_data(be).get('settings'))
    session_ok(pw, be, s4, 'calories hidden', width=390)
    # ---- 5. Settings: a section's hover and press cover the whole bar, not a box round the text
    be = Backend(); seed(be)
    def s5(page):
        open_more(page)
        row = '#v-settings section.fold .set-tog' if OLD_MENUS else '#more-list button'  # a bar that folds, or a row that opens a page
        geo = page.evaluate("""(row) => [...document.querySelectorAll(row)].filter((b) => b.getClientRects().length).map((b) => { const a = (b.closest('section.fold') || b.parentElement).getBoundingClientRect(), r = b.getBoundingClientRect(); return [Math.round(a.left - r.left), Math.round(a.right - r.right), Math.round(r.height)]; })""", row)
        check('there are sections to check', len(geo) >= 3, geo)
        check('each toggle spans its whole bar, edge to edge', all(g[0] == 0 and g[1] == 0 for g in geo), geo)
        check('and is at least 44 px tall', all(g[2] >= 44 for g in geo), geo)
        tog = page.locator(row).first
        bg = lambda: tog.evaluate("e => getComputedStyle(e).backgroundColor")
        bg_rest = bg(); tog.hover(); page.wait_for_timeout(500); bg_tog = bg()
        check('hovering colours the toggle, which is the whole bar', bg_tog not in ('rgba(0, 0, 0, 0)', 'transparent') and bg_tog != bg_rest, (bg_tog, bg_rest))
        tog.click(); page.wait_for_timeout(300)
        check('and a click opens it', tog.get_attribute('aria-expanded') == 'true' if OLD_MENUS else page.is_visible('#nav-back') and not page.is_visible('#more-list'))
    session_ok(pw, be, s5, 'settings bars', width=390)
done()
