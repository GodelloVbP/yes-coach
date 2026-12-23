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
        # the week and the calendar button are on Plan
        check('today keeps the one coral action', page.evaluate("[...document.querySelectorAll('#v-train .pop')].filter((e) => e.checkVisibility()).map((e) => e.id)") == ['btn-start'])
        on_week(page)
        check('the week needs no hint', page.is_hidden('#wk-hint'))
        sheet = day_open(page, TODAY)
        check('the open day has one Start, the only one on screen', sheet.locator('.wk-start').count() == 1 and page.is_hidden('#btn-start'))
        check('Move, Replace and Skip are there', all(sheet.locator(x).count() == 1 for x in ('.wk-move', '.wk-replace', '.wk-remove')))
        plan_page(page, 'days')
        check('Add to calendar is outlined, not the main button', page.is_visible('#btn-cal') and 'pop' not in page.get_attribute('#btn-cal', 'class'))
    session_ok(pw, be, s1, 'train', width=390)

    be = Backend(); seed(be, weekday=OTHER)
    def s1b(page):
        on_train(page, '#today-card .t-head')
        card = page.text_content('#today-card')
        check('a rest day says so in the heading alone', page.text_content('#today-card .t-head') == 'Rest day' and card.lower().count('rest day') == 1 and 'No workout planned today.' not in card, card)
        more = page.inner_text('#today-more').lower()
        check('under it the next workout with its exercises', 'next workout' in more and page.text_content('#today-next .sl-n') == 'Push day' and page.locator('#today-more .lifts .lift').count() > 0, more)
        page.click('#today-next'); check('a tap shows it in the week', until(lambda: page.is_visible('#v-plan') and page.locator('.dayin').count() == 1)); page.click('#tab-train'); page.wait_for_selector('#btn-anyway')
        page.click('#btn-anyway'); pick_slab(page, 'Push day')
        check('the next workout can still be started', until(lambda: page.locator('#btn-start').count() == 1) and page.text_content('#today-card .t-head') == 'Push day', page.text_content('#today-card'))
    session_ok(pw, be, s1b, 'rest day', width=390)

    # ---- 2. the plan preview, in German
    be = Backend()
    def s2(page):
        for i in range(3):
            wz_next(page); page.wait_for_timeout(150)
            if i == 0: check('questions, German: Go back is the way back, not the body part', page.locator('#wiz button', has_text='Zurück').count() == 1 and 'Rücken' not in page.inner_text('#wiz'), page.inner_text('#wiz'))
        until(lambda: page.is_visible('#wz-start'))
        t = page.inner_text('#wiz')
        check('preview, German: a weekday on every bar, and when it starts', page.locator('#wiz .wz-slab .sl-d').count() == 3 and 'Erstes Training' in t and 'Heute' in page.text_content('#wiz'), t[:300])
        check('preview, German: no missed workouts line (moved out of the preview)', 'Verpasste Trainings' not in t)
    session_ok(pw, be, s2, 'preview', width=390, lang='de')

    # ---- 3. Food, nothing set up yet, on a phone
    be = Backend(); seed(be, root={'ask_cal': True, 'settings': {}})
    def s3(page):
        page.set_viewport_size({'width': 390, 'height': 844})
        page.click('#tab-food'); page.wait_for_selector('#fd-body:not([hidden])', timeout=8000); page.wait_for_timeout(500)
        check('the calorie question is still asked', page.is_visible('#fd-askcal'))
        check('Add food is on screen at 390 x 844, calorie question and all', page.evaluate("document.querySelector('#fd-go-add').getBoundingClientRect().bottom < document.querySelector('.mainnav').getBoundingClientRect().top"))
        check('then what you ate, then the pages below', page.evaluate("(() => { const t = (s) => document.querySelector(s).getBoundingClientRect().top; return t('#fd-go-add') < t('#fd-list') && t('#fd-list') < t('#fd-go-targets') && t('#fd-go-targets') < t('#fd-go-mine') && t('#fd-go-mine') < t('#fd-go-trend'); })()"))
        food_page(page, 'mine')
        check('New meal is the main button, New food is outlined', 'pop' in page.get_attribute('#fd-meal-new', 'class') and 'pop' not in page.get_attribute('#fd-own-new', 'class'))
        food_page(page, 'targets')
        check('the suggestion is under Daily targets', page.is_visible('#fd-sug') and page.locator('#fd-targets #fd-sug').count() == 1)
    session_ok(pw, be, s3, 'food', width=390)

    # ---- 4. calories hidden: the note sits in Daily targets and still leads to Settings
    be = Backend(); seed(be, root={'settings': {'show_calories': False}})
    def s4(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-body:not([hidden])', timeout=8000)
        check('the note is not in the main flow', page.locator('#fd-body > #fd-off').count() == 0 and page.locator('#fd-targets #fd-off').count() == 1)
        food_page(page, 'targets')
        # the setting itself is here, so no link to it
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
        row = '#more-list button'  # a bar that folds, or a row that opens a page
        geo = page.evaluate("""(row) => [...document.querySelectorAll(row)].filter((b) => b.getClientRects().length).map((b) => { const a = (b.closest('section.fold') || b.parentElement).getBoundingClientRect(), r = b.getBoundingClientRect(); return [Math.round(a.left - r.left), Math.round(a.right - r.right), Math.round(r.height)]; })""", row)
        check('there are sections to check', len(geo) >= 3, geo)
        check('each toggle spans its whole bar, edge to edge', all(g[0] == 0 and g[1] == 0 for g in geo), geo)
        check('and is at least 44 px tall', all(g[2] >= 44 for g in geo), geo)
        tog = page.locator(row).first
        bg = lambda: tog.evaluate("e => getComputedStyle(e).backgroundColor")
        bg_rest = bg(); tog.hover(); page.wait_for_timeout(500); bg_tog = bg()
        check('hovering colours the toggle, which is the whole bar', bg_tog not in ('rgba(0, 0, 0, 0)', 'transparent') and bg_tog != bg_rest, (bg_tog, bg_rest))
        tog.click(); page.wait_for_timeout(300)
        check('and a click opens it', (page.is_visible('#nav-back') and not page.is_visible('#more-list')))
    session_ok(pw, be, s5, 'settings bars', width=390)
done()
