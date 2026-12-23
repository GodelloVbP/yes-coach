"""The signed-out start page (in both looks), the user counter and its threshold; the changelog under More."""
import datetime, os
from harness import *

def people(n):
    """A backend whose counter says that n people train here."""
    be = Backend(); be.users = n; return be

with browse() as pw:
    # ---- the new look: a blue block with one button, two things it does, the rest behind rows and folds
    HEAD = "() => [...document.querySelectorAll('#v-home h1, #v-home h2')].filter((e) => e.checkVisibility()).map((e) => e.textContent)"
    COLS = "() => [...document.querySelectorAll('.hm-cmp thead th')].filter((t) => getComputedStyle(t).display !== 'none').map((t) => t.textContent)"
    SEEN = "(s) => [...document.querySelectorAll(s)].filter((e) => e.checkVisibility()).map((e) => e.id || e.dataset.go)"
    NO_SIDEWAYS = "document.documentElement.scrollWidth <= innerWidth"
    def fold(pg, name): pg.locator('.hm-fold > summary', has_text=name).click()
    def phone2(pg, log):
        check('the bar: the logo and Sign in, at least 44 px high', pg.is_visible('#hm-logo svg') and pg.locator('.hm-bar').inner_text().strip() == 'Sign in' and pg.evaluate("document.querySelector('#hm-login').getBoundingClientRect().height") >= 44, pg.locator('.hm-bar').inner_text())
        check('the headings, in order', pg.evaluate(HEAD) == ['Know what to lift today', 'Two taps per set', 'Bring your own AI', 'What it does', 'Next to the paid apps', 'Why is it free?', 'Why not an app from the store?', 'Questions'], pg.evaluate(HEAD))
        check('the blue block has one button: Build my plan', pg.evaluate(SEEN, '.hm-hero button') == ['hm-trial'] and 'pop' in pg.get_attribute('#hm-trial', 'class') and pg.inner_text('#hm-trial').lower() == 'build my plan')
        check('it is in view when the page opens', pg.evaluate("document.querySelector('#hm-trial').getBoundingClientRect().bottom") < 600)
        days = [datetime.date.fromisoformat(TODAY) - datetime.timedelta(days=datetime.date.fromisoformat(TODAY).weekday() - k) for k in (0, 1, 3, 4)]
        check('under it four workouts of this week, as decoration', pg.locator('.hm-stack .slab b').all_inner_texts() == [str(d.day) for d in days] and pg.get_attribute('.hm-stack', 'aria-hidden') == 'true', pg.locator('.hm-stack .slab').all_inner_texts())
        check('no sideways scroll', pg.evaluate(NO_SIDEWAYS))
        check('further down the same button again, and Create an account', pg.evaluate(SEEN, '.hm-does button') == ['hm-trial', 'hm-signup'], pg.evaluate(SEEN, '.hm-does button'))
        check('no picture of the old look, and none is fetched', pg.locator('#v-home img').count() == 0)
        check("nothing for people with an account: no Feedback, no What's new", pg.is_hidden('#hm-fb') and "what's new" not in pg.inner_text('#v-home').lower() and pg.locator('#v-home #changelog').count() == 0)
        check('counter hidden below 100', pg.is_hidden('#hm-users'))
        check('all folds are closed', pg.locator('.hm-fold').count() == 5 and pg.locator('.hm-fold[open]').count() == 0)
        fold(pg, 'What it does')
        check('What it does: the five things, food too', [x.lower() for x in pg.locator('.hm-what h3').all_text_contents()] == ['train', 'progress', 'food', 'your next weight, worked out', 'your week, checked'], pg.locator('.hm-what h3').all_text_contents())
        # the comparison
        fold(pg, 'Next to the paid apps')
        check('comparison: a table in a region you can reach with the keyboard', pg.locator('.hm-cmp tbody tr').count() >= 20 and pg.get_attribute('.hm-cmp', 'tabindex') == '0' and pg.get_attribute('.hm-cmp', 'role') == 'region' and pg.get_attribute('.hm-cmp', 'aria-labelledby') == 'h-cmp')
        check('comparison: on a phone one app at a time, Hevy first', pg.evaluate(COLS)[1:] == ['Yes Coach!', 'Hevy Pro'] and pg.is_visible('.hm-vs'), pg.evaluate(COLS))
        pg.click('.hm-vs .seg-b >> nth=1')
        check('comparison: the buttons switch the app', pg.evaluate(COLS)[1:] == ['Yes Coach!', 'Strong PRO'] and pg.get_attribute('.hm-vs .seg-b >> nth=1', 'aria-checked') == 'true', pg.evaluate(COLS))
        check('comparison: says what we do not have yet, and the videos', 'Apple Watch app' in pg.locator('.hm-cmp .cm-not th[scope=row]').all_text_contents() and 'For 198 exercises' in pg.text_content('.hm-cmp'))
        check('comparison: nothing scrolls sideways', pg.evaluate("(() => { const c = document.querySelector('.hm-cmp'); return c.scrollWidth <= c.clientWidth + 1; })()") and pg.evaluate(NO_SIDEWAYS))
        fold(pg, 'Why is it free?')
        check('why it is free: what is free, and the promises', 'no limits' in pg.inner_text('.hm-free') and pg.locator('.hm-checks li:visible').count() == 5 and 'no paid version' in pg.inner_text('.hm-fold[open] >> nth=2'))
        fold(pg, 'Questions'); check('eleven questions, all closed', pg.locator('.hm-faq details').count() == 11 and pg.locator('.hm-faq details[open]').count() == 0)
        pg.click('.hm-faq summary >> nth=0'); check('a tap opens the answer', pg.is_visible('.hm-faq details >> nth=0 >> p'))
        # the rows
        pg.click('#hm-install')
        check('Put on home screen shows the steps where the browser cannot do it in one tap', pg.is_visible('#hm-install-panel') and pg.locator('#hm-install-panel li').count() >= 2 and pg.get_attribute('#hm-install', 'aria-expanded') == 'true')
        check('Languages: says which one is on', 'English' in pg.inner_text('#hm-chip') and pg.is_hidden('#hm-lang-wrap'))
        pg.click('#hm-chip'); check('a tap shows the six', pg.locator('#hm-lang .lang-opt:visible').count() == 6 and pg.get_attribute('#hm-chip', 'aria-expanded') == 'true')
        pg.keyboard.press('Escape'); check('Escape closes them, and you are back on the row', pg.is_hidden('#hm-lang-wrap') and pg.evaluate("document.activeElement.id") == 'hm-chip')
        check('Privacy is a link', pg.get_attribute('.hm2 .gorows a', 'href') == 'privacy.html' and pg.locator('.hm2 .gorows > *:visible').count() == 9)
        pg.click('#hm-chip'); pg.locator('#hm-lang .lang-opt[lang=nl]').click()
        check('a language takes over the page', until(lambda: pg.is_visible('#h-home') and pg.inner_text('#h-home').lower() == 'weet wat je vandaag tilt'))
    def desktop2(pg, log):
        side = pg.evaluate("(() => { const a = document.querySelector('.hm-copy').getBoundingClientRect(), b = document.querySelector('.hm-stack').getBoundingClientRect(); return [a.right <= b.left + 30, a.top < 400]; })()")
        check('desktop: the text and the week side by side', side == [True, True], side)
        check('the bar has no Build my plan while the big one is in view', pg.get_attribute('.hm-barcta', 'aria-hidden') == 'true' and pg.evaluate("getComputedStyle(document.querySelector('.hm-barcta')).visibility") == 'hidden')
        pg.mouse.move(600, 400); pg.mouse.wheel(0, 2000); pg.wait_for_timeout(500)
        check('scrolled on: the bar stays on top, with Build my plan', pg.get_attribute('.hm-barcta', 'aria-hidden') is None and pg.evaluate("document.querySelector('.hm-bar').getBoundingClientRect().top") == 0 and pg.evaluate("getComputedStyle(document.querySelector('.hm-barcta')).opacity") == '1')
        check('no sideways scroll', pg.evaluate(NO_SIDEWAYS))
        pg.click('#hm-signup'); check('Create an account opens the form', until(lambda: pg.is_visible('#au-email')) and pg.inner_text('#au-h').lower() == 'make an account')
        pg.click('#au-alt'); check('I have an account: the same form to sign in', pg.inner_text('#au-h').lower() == 'welcome back' and pg.inner_text('#au-go').lower() == 'sign in')
        pg.click('#au-back'); check('the logo goes back to the home page', until(lambda: pg.is_visible('#h-home')))
        until(lambda: pg.evaluate("scrollTo(0, 2000)") or pg.wait_for_timeout(300) or pg.is_visible('.hm-barcta')); pg.click('.hm-barcta')  # going back puts the page at its old place first
        check('the button in the bar opens the questions, not an account', until(lambda: pg.is_visible('#wz-qh')))
    def narrow2(pg, log):
        lang = pg.evaluate('document.documentElement.lang'); pg.wait_for_timeout(200)
        BAR = "() => { const r = (s) => document.querySelector(s).getBoundingClientRect(), b = r('.hm-bar'), c = r('.hm-barcta'), l = r('#hm-logo'); return [b.height <= 57, c.left >= l.right, c.right <= innerWidth, r('#hm-login').width === 0]; }"
        check('%s at 360: no sideways scroll' % lang, pg.evaluate(NO_SIDEWAYS))
        pg.evaluate("document.querySelector('.hm2 .gorows').scrollIntoView()"); pg.wait_for_timeout(500)
        check('%s at 360: the bar is one line, the logo with Build my plan next to it' % lang, pg.evaluate(BAR) == [True] * 4, pg.evaluate(BAR))
        cut = pg.evaluate("[...document.querySelectorAll('#h-home, .hm-tag, .hm-do h2, .hm-do p, .hm2 .gorow')].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent)")
        check('%s at 360: no text is cut off' % lang, not cut, cut)
    def light_on_data(pg, log):
        pg.on('request', lambda r: seen.append(r.url) if '/shots/' in r.url else None); pg.reload(); pg.wait_for_selector('#hm-login', state='visible'); pg.wait_for_load_state('networkidle')
        check('the pictures of the old page are not fetched', not seen, seen)
    if LOOK2:
        visitor(pw, phone2, 'phone', be=people(7))
        visitor(pw, desktop2, 'desktop', width=1280, height=860, motion=True)
        for lang in ('en', 'nl', 'de', 'es', 'fr', 'it'): visitor(pw, narrow2, 'narrow ' + lang, lang=lang, width=360, height=740)
        seen = []; visitor(pw, light_on_data, 'data')

    # ---- the counter: hidden at 99, there at 100; the threshold is read from config.js
    def counter(pg, log):
        until(lambda: any('user_count' in x[1] for x in log['supa'])); pg.wait_for_timeout(200)
        check('99 is still hidden', pg.is_hidden('#hm-users'))
        crowd.users = 100; pg.reload()
        check('100 shows', until(lambda: pg.is_visible('#hm-users')) and '100' in pg.inner_text('#hm-users'))
    crowd = people(99); visitor(pw, counter, 'counter', be=crowd)
    def threshold(pg, log):
        check('counter shows once the count reaches the config threshold', until(lambda: pg.is_visible('#hm-users')) and '7' in pg.inner_text('#hm-users'))
    visitor(pw, threshold, 'threshold', be=people(7), config={'userCounterMin': 5})

    if not LOOK2:  # the old look: the page as it was
        # ---- a phone: the page from top to bottom, then the comparison table, the why panels and the home screen button, then tablets
        def phone(pg, log):
            pg.wait_for_function("() => document.querySelectorAll('.hm-shots img').length === 3")
            check('header: logo and language chip', pg.is_visible('#hm-chip') and pg.is_visible('#hm-logo svg'))
            check('hero: a three-line headline', pg.locator('.hm-h span').count() == 3)
            check('hero: one subline', pg.locator('.hm-hero .hm-tag').count() == 1 and pg.is_visible('.hm-tag'))
            check('what is free sits in the Free panel, not the hero', 'no limits' in pg.inner_text('.hm-free') and pg.evaluate("!document.querySelector('.hm-hero').contains(document.querySelector('.hm-free'))"))
            check('hero: Build my plan first is the big button, Sign in a link of at least 44px', pg.evaluate("document.querySelector('#hm-login').getBoundingClientRect().height") >= 44 and pg.evaluate("document.querySelector('#hm-trial').getBoundingClientRect().height") >= 56)
            check('hero: Build my plan first comes first and is the coral button', pg.evaluate("(() => { const b = [...document.querySelectorAll('.hm-ctas button')].filter(e => e.offsetParent); return b[0].id === 'hm-trial' && b[0].classList.contains('pop') && !document.querySelector('#hm-signup').classList.contains('pop'); })()"))
            check('hero: says the plan takes three questions, before an account', pg.is_visible('.hm-try') and 'three questions' in pg.inner_text('.hm-try').lower())
            check('the headline is the h1, the brand is not a heading', pg.evaluate("[...document.querySelectorAll('h1')].filter(e => e.checkVisibility()).every(e => e.classList.contains('hm-h')) && document.querySelector('#hm-brand').tagName === 'P'"))
            check('hero: Build my plan first, and Sign in under "Already have an account?"', pg.is_visible('#hm-trial') and 'already have an account' in pg.inner_text('.hm-signin').lower())
            check('hero: the two phones are decoration for a screen reader (the screenshots below carry the alt text)', pg.evaluate("document.querySelector('.hm-stage').getAttribute('aria-hidden') === 'true'"))
            # each point once: no strip that repeats the top line and the comparison; kg or lb and undo said in one place each
            check('no promise strip under the hero: the top line and the comparison already say it', pg.locator('.hm-strip').count() == 0)
            page_txt = pg.text_content('#v-home').lower()
            check('kg or lb only in the FAQ, undo only in the chat example: %d %d' % (page_txt.count('kg or lb'), page_txt.count('undo') + page_txt.count('undone')), page_txt.count('kg or lb') == 1 and page_txt.count('undo') + page_txt.count('undone') == 1)
            rows = pg.evaluate("[...document.querySelectorAll('.hm-cmp th[scope=row]')].map(t => t.textContent)")
            check('the comparison has no rows where every app says yes: %s' % rows, not any(r in rows for r in ('Pounds (lbs)', 'Works offline', 'No ads')))
            check('the hero card shows last time and the suggested weight', '72.5 kg' in pg.inner_text('.hm-f1') and '75 kg' in pg.inner_text('.hm-f1'))
            check('hero: Create an account', pg.is_visible('#hm-signup') and 'create an account' in pg.inner_text('#hm-signup').lower())
            lead = pg.text_content('.hm-end > p')
            check('three questions: the promise is the wizard (how often, where, experience), not a goal: %s' % lead, 'how often you train' in lead.lower() and 'where you train' in lead.lower() and 'experience' in lead.lower() and 'goal' not in lead.lower())
            check('phone: no sideways page scroll', pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))
            imgs = pg.evaluate("[...document.querySelectorAll('.hm-shots img')].map(i => ({src: i.getAttribute('src'), alt: i.alt, w: i.naturalWidth}))")
            check('three screenshots, each with alt text: %s' % imgs, len(imgs) == 3 and all(i['alt'].strip() for i in imgs))
            for i in imgs:
                check('screenshot is self-hosted WebP: ' + i['src'], i['src'].endswith('.webp') and not i['src'].startswith('http'))
                check('screenshot under 80 KB: %s %d' % (i['src'], os.path.getsize(REPO + '/' + i['src'])), os.path.getsize(REPO + '/' + i['src']) < 80 * 1024)
            pg.locator('.hm-shots').scroll_into_view_if_needed()
            for k in range(3): pg.locator('.hm-shots img').nth(k).scroll_into_view_if_needed(); pg.wait_for_timeout(200)
            check('screenshots load under the CSP', pg.evaluate("[...document.querySelectorAll('.hm-shots img')].every(i => i.complete && i.naturalWidth > 0)"))
            check('two cards, in order: ' + str(pg.locator('.hm-cards h3').all_text_contents()), [x.lower() for x in pg.locator('.hm-cards h3').all_text_contents()] == ['your next weight, worked out', 'your week, checked'])
            GRID = "(() => { const c = document.querySelector('.hm-cards'); const t = getComputedStyle(c).gridTemplateColumns.split(' ').length; const x = [...c.children].map(li => Math.round(li.getBoundingClientRect().left)); const fills = [...c.children].map(li => getComputedStyle(li).backgroundColor); return { tracks: t, lefts: x, fills, over: document.documentElement.scrollWidth > window.innerWidth }; })()"
            g = pg.evaluate(GRID)
            check('phone: the cards stack in one column: %s' % g, g['tracks'] == 1 and len(set(g['lefts'])) == 1 and not g['over'])
            check('all cards share one faint fill: %s' % g['fills'], len(set(g['fills'])) == 1)
            pg.set_viewport_size({'width': 1280, 'height': 900}); pg.wait_for_timeout(200)
            g = pg.evaluate(GRID)
            check('desktop: two equal columns, no empty track: %s' % g, g['tracks'] == 2 and len(set(g['lefts'])) == 2 and not g['over'])
            pg.set_viewport_size({'width': 390, 'height': 844}); pg.wait_for_timeout(200)
            check('privacy link and home screen button', 'Privacy page' in pg.inner_text('#v-home') and pg.is_visible('#hm-install'))
            check('the changelog is not on the start page', pg.locator('#changelog').count() == 1 and pg.locator('#v-home #changelog').count() == 0)
            check("signed out: no What's new on the start page", "what's new" not in pg.inner_text('#v-home').lower())
            check('counter hidden below 100', pg.is_hidden('#hm-users'))
            for w in (600, 820, 1000):
                pg.set_viewport_size({'width': w, 'height': 900}); pg.wait_for_timeout(150)
                g = pg.evaluate("(() => { const ph = Math.max(...[...document.querySelectorAll('.hm-stage .hm-phone, .hm-stage .hm-float')].filter(e => e.offsetParent).map(e => e.getBoundingClientRect().bottom)); return [Math.round(ph), Math.round(document.querySelector('.hm-shots').getBoundingClientRect().top)]; })()")
                check('at %d px the hero phones end above the screenshots: %s' % (w, g), g[0] <= g[1])
            pg.set_viewport_size({'width': 390, 'height': 844}); pg.evaluate("window.scrollTo(0, 0)"); pg.wait_for_timeout(150)
            check('comparison: a table in a focusable region', pg.evaluate("document.querySelectorAll('.hm-cmp tbody tr').length") >= 20 and pg.get_attribute('.hm-cmp', 'tabindex') == '0' and pg.get_attribute('.hm-cmp', 'role') == 'region')
            COLS = "[...document.querySelectorAll('.hm-cmp thead th')].filter(t => getComputedStyle(t).display !== 'none').map(t => t.textContent)"
            check('comparison: on a phone nothing scrolls sideways', pg.evaluate("(() => { const c = document.querySelector('.hm-cmp'); return c.scrollWidth <= c.clientWidth + 1 && document.documentElement.scrollWidth <= innerWidth; })()"))
            check('comparison: on a phone, Yes Coach! next to one app, Hevy first: %s' % pg.evaluate(COLS), pg.evaluate(COLS)[1:] == ['Yes Coach!', 'Hevy Pro'] and pg.is_visible('.hm-vs'))
            pg.locator('.hm-vs .seg-b >> nth=1').scroll_into_view_if_needed(); pg.click('.hm-vs .seg-b >> nth=1')
            check('comparison: the buttons switch the app it is set against: %s' % pg.evaluate(COLS), pg.evaluate(COLS)[1:] == ['Yes Coach!', 'Strong PRO'] and pg.get_attribute('.hm-vs .seg-b >> nth=1', 'aria-checked') == 'true' and pg.get_attribute('.hm-vs .seg-b >> nth=0', 'aria-checked') == 'false')
            check('comparison: says what we do not have yet', pg.evaluate("[...document.querySelectorAll('.hm-cmp .cm-not th[scope=row]')].map(t => t.textContent)").__contains__('Apple Watch app'))
            vrow = pg.evaluate("(() => { const th = [...document.querySelectorAll('.hm-cmp th[scope=row]')].find(t => t.textContent === 'Exercise videos'); const td = th.nextElementSibling; return { not: !!th.closest('.cm-not'), cls: td.className, text: td.textContent }; })()")
            check('comparison: exercise videos are in the main group, for 198 exercises: %s' % vrow, vrow == {'not': False, 'cls': 'cm-y', 'text': 'For 198 exercises'})
            check('the home screen button sits in Why not an app', pg.is_visible('#hm-install') and pg.evaluate("document.querySelector('#hm-install').closest('#hm-why-app') !== null"))
            pg.locator('#hm-install').scroll_into_view_if_needed(); pg.click('#hm-install'); pg.wait_for_timeout(300)
            check('the home screen button shows the steps where the browser cannot install in one tap', pg.is_visible('#hm-install-panel') and pg.locator('#hm-install-panel li').count() >= 2)
            check('the free and the app question moved into their own panels', pg.locator('.hm-faq details').count() == 11)
            # the bar: Put on home screen next to the language, its steps in a panel under the bar
            pg.evaluate("window.scrollTo(0, 0)"); pg.wait_for_timeout(300)
            check('header: an App button, named Put on home screen for a screen reader', pg.is_visible('#hm-binst') and pg.evaluate("document.querySelector('#hm-binst b').textContent") == 'App' and 'Put on home screen' in pg.text_content('#hm-binst'))
            pg.click('#hm-binst'); pg.wait_for_timeout(200)
            check('header: it opens the steps under the bar', pg.is_visible('#hm-inst-pop') and pg.locator('#hm-inst-pop li').count() >= 2 and pg.get_attribute('#hm-binst', 'aria-expanded') == 'true')
            pg.mouse.click(180, 760); pg.wait_for_timeout(200)
            check('header: a tap elsewhere closes them', not pg.is_visible('#hm-inst-pop') and pg.get_attribute('#hm-binst', 'aria-expanded') == 'false')
        visitor(pw, phone, 'phone', be=people(7))

        # ---- desktop, with the animations on: sections come in while you scroll
        def desktop(pg, log):
            pg.wait_for_timeout(600)
            sides = pg.evaluate("[...document.querySelectorAll('.hm-feat')].map(l => l.querySelector('.hm-phone').getBoundingClientRect().x < l.querySelector('.hm-ftext').getBoundingClientRect().x)")
            check('desktop: each screen sits beside its text, on alternating sides: %s' % sides, sides == [True, False, True])
            hero = pg.evaluate("(() => { const a = document.querySelector('.hm-copy').getBoundingClientRect(), b = document.querySelector('.hm-stage').getBoundingClientRect(); return [a.right <= b.left + 1, a.top < 400]; })()")
            check('desktop: the hero text and the phones side by side: %s' % hero, hero == [True, True])
            ys = pg.evaluate("[...document.querySelectorAll('.hm-cards li')].map(l => Math.round(l.getBoundingClientRect().y))")
            check('desktop: the two cards sit side by side: %s' % ys, len(ys) == 2 and len(set(ys)) == 1)
            check('the bar has no Build my plan first while the hero is in view', pg.get_attribute('.hm-barcta', 'aria-hidden') == 'true' and pg.evaluate("getComputedStyle(document.querySelector('.hm-barcta')).opacity") == '0')
            pg.evaluate("document.querySelector('.hm-ai').scrollIntoView()"); pg.wait_for_timeout(500)
            check('scrolled past the hero: the bar stays on top with Build my plan first', pg.get_attribute('.hm-barcta', 'aria-hidden') is None and pg.evaluate("getComputedStyle(document.querySelector('.hm-barcta')).opacity") == '1' and pg.evaluate("document.querySelector('.hm-bar').getBoundingClientRect().top") == 0)
            check('the bar button opens the plan, not sign-up', pg.get_attribute('.hm-barcta', 'data-go') == 'hm-trial')
            check('sections on screen have come in (above the bottom 8%, where the reveal starts)', pg.evaluate("[...document.querySelectorAll('#v-home .rv')].filter(e => e.getBoundingClientRect().bottom < innerHeight && e.getBoundingClientRect().top > 0 && e.getBoundingClientRect().top < innerHeight * 0.92).every(e => e.classList.contains('seen'))"))
            check('eleven questions, all closed', pg.locator('.hm-faq details').count() == 11 and pg.locator('.hm-faq details[open]').count() == 0)
            pg.click('.hm-faq summary >> nth=0'); check('a tap opens the answer', pg.is_visible('.hm-faq details >> nth=0 >> p'))
            pg.click('.hm-faq summary >> nth=0'); pg.wait_for_timeout(400); check('a second tap folds it shut again', pg.locator('.hm-faq details[open]').count() == 0)
            pg.click('.hm-end [data-go="hm-signup"]'); pg.wait_for_timeout(400)
            check('the last Create an account opens sign-up', pg.is_visible('#auth') or pg.is_visible('.au-form'))
            check('desktop: no sideways page scroll', pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))
        visitor(pw, desktop, 'desktop', width=1280, height=860, motion=True)

        # ---- the narrowest phone: the Feedback text has no button signed out; the stuck bar stays one line
        for lang in ('en', 'nl', 'fr'):
            def narrow(pg, log, lang=lang):
                pg.wait_for_function("(l) => document.documentElement.lang === l", arg=lang); pg.wait_for_timeout(200)
                check('%s: signed out, no Feedback heading without its button' % lang, pg.evaluate("getComputedStyle(document.querySelector('#hm-fb')).display") == 'none')
                fit = pg.evaluate("(() => { const r = (s) => document.querySelector(s).getBoundingClientRect(); const l = r('#hm-logo'), i = r('#hm-binst'), c = r('#hm-chip'); return [Math.round(i.left - l.right), Math.round(c.left - i.right), Math.round(c.right), i.height]; })()")
                check('%s at 360: logo, Home screen and the language fit in the bar: %s' % (lang, fit), fit[0] > 0 and fit[1] > 0 and fit[2] <= 360 and fit[3] <= 44)
                top = pg.evaluate("document.querySelector('.hm-bar').getBoundingClientRect().height")
                pg.evaluate("document.querySelector('.hm-ai').scrollIntoView()"); pg.wait_for_timeout(500)
                r = pg.evaluate("(() => { const b = document.querySelector('.hm-bar').getBoundingClientRect(), c = document.querySelector('.hm-barcta').getBoundingClientRect(), l = document.querySelector('#hm-logo').getBoundingClientRect(); return [b.height, c.height, c.left - l.right]; })()")
                check('%s at 360: the bar stays one line and clear of the logo, before and after it sticks: %s %s' % (lang, top, r), top <= 56 and r[0] <= 56 and r[1] <= 44 and r[2] > 0)
                st = pg.evaluate("(() => { const i = document.querySelector('#hm-binst'), c = document.querySelector('.hm-barcta').getBoundingClientRect(), ir = i.getBoundingClientRect(), l = document.querySelector('#hm-logo').getBoundingClientRect(); return [getComputedStyle(i.querySelector('b')).display, Math.round(c.left - ir.right), Math.round(ir.left - l.right), Math.round(c.right)]; })()")
                check('%s at 360, stuck: the home screen icon alone next to Build my plan: %s' % (lang, st), st[0] == 'none' and st[1] > 0 and st[2] > 0 and st[3] <= 360)
            visitor(pw, narrow, 'narrow ' + lang, lang=lang, width=360, height=740)

        # ---- dark mode fetches only dark screenshots
        def dark(pg, log):
            pg.on('request', lambda r: shots.append(r.url.split('/shots/')[1]) if '/shots/' in r.url else None)
            pg.reload(); pg.wait_for_selector('#hm-login', state='visible'); pg.wait_for_load_state('networkidle')
            check('dark mode: only the dark screenshots are fetched: %s' % shots, shots and all(x.endswith('-dark.webp') for x in shots))
        shots = []; visitor(pw, dark, 'dark', width=1280, height=860, init="localStorage.setItem('yc-theme', '\"dark\"')")

    # ---- signed in: the changelog lives under More
    def signed_in(pg):
        pg.click('#tab-settings'); pg.wait_for_selector('#more-news', state='visible')
        pg.click('#more-news'); pg.wait_for_selector('#v-news', state='visible')
        check('More > What\'s new lists the changes', pg.locator('#changelog .cl-item').count() > 5)
        check('the newest entry is there', 'New start page' in pg.text_content('#changelog'))
        check('the More tab stays marked', pg.get_attribute('#tab-settings', 'class').find('in-more') >= 0)
        pg.click('#news-back' if OLD_MENUS else '#nav-back'); pg.wait_for_selector('#v-settings', state='visible')
        check('back returns to More', pg.is_hidden('#v-news'))
        pg.click('#mark'); pg.wait_for_selector('#v-home', state='visible'); pg.wait_for_timeout(500)
        check('signed in: no bar with Sign in on Home, and no invitation to make an account', pg.is_hidden('#hm-login' if LOOK2 else '#hm-chip') and pg.is_hidden('#hm-login') and pg.is_hidden('#hm-signup') and pg.is_visible('#hm-train'))
    session_ok(pw, Backend(), signed_in, 'signed in', width=390)
    check('signed in: nothing asked of other sites', not EXTERNAL, EXTERNAL)
done()
