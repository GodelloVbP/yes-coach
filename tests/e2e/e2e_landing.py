"""The signed-out start page, the user counter and its threshold; the changelog under More."""
import datetime, os
from harness import *

def people(n):
    """A backend whose counter says that n people train here."""
    be = Backend(); be.users = n; return be

with browse() as pw:
    # ---- a blue block with one button, two things it does, the rest behind rows and folds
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
        check('no picture, and none is fetched', pg.locator('#v-home img').count() == 0)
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
        check('no pictures are fetched', not seen, seen)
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


    # ---- signed in: the changelog lives under More
    def signed_in(pg):
        pg.click('#tab-settings'); pg.wait_for_selector('#more-news', state='visible')
        pg.click('#more-news'); pg.wait_for_selector('#v-news', state='visible')
        check('More > What\'s new lists the changes', pg.locator('#changelog .cl-item').count() > 5)
        check('the newest entry is there', 'New start page' in pg.text_content('#changelog'))
        check('the More tab stays marked', pg.get_attribute('#tab-settings', 'class').find('in-more') >= 0)
        pg.click('#nav-back'); pg.wait_for_selector('#v-settings', state='visible')
        check('back returns to More', pg.is_hidden('#v-news'))
        pg.click('#mark'); pg.wait_for_selector('#v-home', state='visible'); pg.wait_for_timeout(500)
        check('signed in: no bar with Sign in on Home, and no invitation to make an account', pg.is_hidden('#hm-login') and pg.is_hidden('#hm-login') and pg.is_hidden('#hm-signup') and pg.is_visible('#hm-train'))
    session_ok(pw, Backend(), signed_in, 'signed in', width=390)
    check('signed in: nothing asked of other sites', not EXTERNAL, EXTERNAL)
done()
