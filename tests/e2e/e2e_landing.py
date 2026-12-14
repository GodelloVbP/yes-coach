"""The signed-out start page: header chip, hero, screenshots, feature cards, counter threshold; the changelog under More."""
import re, os, sys
src = open(str(__import__('pathlib').Path(__file__).resolve().parent / 'e2e_captcha.py')).read().split('def until(pg')[0]  # e2e_captcha.py binds an OS-assigned port, so this exec gets its own
__file__ = str(__import__('pathlib').Path(__file__).resolve().parent / 'e2e_captcha.py')
exec(src)

def until(pg, expr, timeout=8000):
    for _ in range(timeout // 100):
        if pg.evaluate(expr): return
        pg.wait_for_timeout(100)
    raise AssertionError('timeout: ' + expr)

def frames(pg, n=2):
    """Let n animation frames pass: layout, resize and scroll handlers have run, with no fixed time to guess."""
    pg.evaluate("(n) => new Promise((done) => { const f = (k) => k ? requestAnimationFrame(() => f(k - 1)) : done(); f(n); })", n)
def calm(pg):
    """The page has stopped moving: no CSS transition or finite animation is running (endless ones, like a float, do not count), and the frames after it are drawn."""
    until(pg, "document.getAnimations().every((a) => !a.effect || a.effect.getComputedTiming().endTime === Infinity || (a.playState !== 'running' && a.playState !== 'pending'))")
    frames(pg)
BAR_ON = "!document.querySelector('.hm-barcta').hasAttribute('aria-hidden') && getComputedStyle(document.querySelector('.hm-barcta')).opacity === '1'"  # the bar's button has faded in

with sync_playwright() as pw:
    # ---- signed out, phone
    br, pg, log = make(pw); pg.goto(BASE); pg.wait_for_selector('#hm-login', state='visible'); calm(pg)
    ok(pg.is_visible('#hm-chip') and pg.is_visible('#hm-logo svg'), 'header: logo and language chip')
    ok(pg.locator('.hm-h span').count() == 3, 'hero: a three-line headline')
    ok(pg.locator('.hm-hero .hm-tag').count() == 1 and pg.is_visible('.hm-tag'), 'hero: one subline')
    ok('no limits' in pg.inner_text('.hm-free') and pg.evaluate("!document.querySelector('.hm-hero').contains(document.querySelector('.hm-free'))"), 'what is free sits in the Free panel, not the hero')
    ok(pg.evaluate("document.querySelector('#hm-login').getBoundingClientRect().height") >= 44 and pg.evaluate("document.querySelector('#hm-trial').getBoundingClientRect().height") >= 56, 'hero: Build my plan first is the big button, Sign in a link of at least 44px')
    ok(pg.evaluate("(() => { const b = [...document.querySelectorAll('.hm-ctas button')].filter(e => e.offsetParent); return b[0].id === 'hm-trial' && b[0].classList.contains('pop') && !document.querySelector('#hm-signup').classList.contains('pop'); })()"), 'hero: Build my plan first comes first and is the coral button')
    ok(pg.is_visible('.hm-try') and 'three questions' in pg.inner_text('.hm-try').lower(), 'hero: says the plan takes three questions, before an account')
    ok(pg.evaluate("[...document.querySelectorAll('h1')].filter(e => e.checkVisibility()).every(e => e.classList.contains('hm-h')) && document.querySelector('#hm-brand').tagName === 'P'"), 'the headline is the h1, the brand is not a heading')
    ok(pg.is_visible('#hm-trial') and 'already have an account' in pg.inner_text('.hm-signin').lower(), 'hero: Build my plan first, and Sign in under "Already have an account?"')
    ok(pg.evaluate("document.querySelector('.hm-stage').getAttribute('aria-hidden') === 'true'"), 'hero: the two phones are decoration for a screen reader (the screenshots below carry the alt text)')
    # each point once: no strip that repeats the top line and the comparison; kg or lb and undo said in one place each
    ok(pg.locator('.hm-strip').count() == 0, 'no promise strip under the hero: the top line and the comparison already say it')
    page_txt = pg.text_content('#v-home').lower()
    ok(page_txt.count('kg or lb') == 1 and page_txt.count('undo') + page_txt.count('undone') == 1, 'kg or lb only in the FAQ, undo only in the chat example: %d %d' % (page_txt.count('kg or lb'), page_txt.count('undo') + page_txt.count('undone')))
    rows = pg.evaluate("[...document.querySelectorAll('.hm-cmp th[scope=row]')].map(t => t.textContent)")
    ok(not any(r in rows for r in ('Pounds (lbs)', 'Works offline', 'No ads')), 'the comparison has no rows where every app says yes: %s' % rows)
    ok('72.5 kg' in pg.inner_text('.hm-f1') and '75 kg' in pg.inner_text('.hm-f1'), 'the hero card shows last time and the suggested weight')
    ok(pg.is_visible('#hm-signup') and 'create an account' in pg.inner_text('#hm-signup').lower(), 'hero: Create an account')
    lead = pg.text_content('.hm-end > p')
    ok('how often you train' in lead.lower() and 'where you train' in lead.lower() and 'experience' in lead.lower() and 'goal' not in lead.lower(), 'three questions: the promise is the wizard (how often, where, experience), not a goal: %s' % lead)
    ok(pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), 'phone: no sideways page scroll')
    imgs = pg.evaluate("[...document.querySelectorAll('.hm-shots img')].map(i => ({src: i.getAttribute('src'), alt: i.alt, w: i.naturalWidth}))")
    ok(len(imgs) == 3 and all(i['alt'].strip() for i in imgs), 'three screenshots, each with alt text: %s' % imgs)
    for i in imgs:
        ok(i['src'].endswith('.webp') and not i['src'].startswith('http'), 'screenshot is self-hosted WebP: ' + i['src'])
        ok(os.path.getsize(ROOT + '/' + i['src']) < 80 * 1024, 'screenshot under 80 KB: %s %d' % (i['src'], os.path.getsize(ROOT + '/' + i['src'])))
    pg.locator('.hm-shots').scroll_into_view_if_needed()
    for k in range(3): pg.locator('.hm-shots img').nth(k).scroll_into_view_if_needed()
    until(pg, "[...document.querySelectorAll('.hm-shots img')].every(i => i.complete && i.naturalWidth > 0)")  # the lazy shots have loaded; the check below names what failed if not
    ok(pg.evaluate("[...document.querySelectorAll('.hm-shots img')].every(i => i.complete && i.naturalWidth > 0)"), 'screenshots load under the CSP')
    ok([x.lower() for x in pg.locator('.hm-cards h3').all_text_contents()] == ['your next weight, worked out', 'your week, checked'], 'two cards, in order: ' + str(pg.locator('.hm-cards h3').all_text_contents()))
    GRID = "(() => { const c = document.querySelector('.hm-cards'); const t = getComputedStyle(c).gridTemplateColumns.split(' ').length; const x = [...c.children].map(li => Math.round(li.getBoundingClientRect().left)); const fills = [...c.children].map(li => getComputedStyle(li).backgroundColor); return { tracks: t, lefts: x, fills, over: document.documentElement.scrollWidth > window.innerWidth }; })()"
    g = pg.evaluate(GRID)
    ok(g['tracks'] == 1 and len(set(g['lefts'])) == 1 and not g['over'], 'phone: the cards stack in one column: %s' % g)
    ok(len(set(g['fills'])) == 1, 'all cards share one faint fill: %s' % g['fills'])
    pg.set_viewport_size({'width': 1280, 'height': 900}); calm(pg)
    g = pg.evaluate(GRID)
    ok(g['tracks'] == 2 and len(set(g['lefts'])) == 2 and not g['over'], 'desktop: two equal columns, no empty track: %s' % g)
    pg.set_viewport_size({'width': 390, 'height': 844}); calm(pg)
    ok('Privacy page' in pg.inner_text('#v-home') and pg.is_visible('#hm-install'), 'privacy link and home screen button')
    ok(pg.locator('#changelog').count() == 1 and pg.locator('#v-home #changelog').count() == 0, 'the changelog is not on the start page')
    ok("what's new" not in pg.inner_text('#v-home').lower(), "signed out: no What's new on the start page")
    ok(pg.is_hidden('#hm-users'), 'counter hidden below 100')
    ok(not log['errors'] and not log['other'], 'no errors, no outside requests: %s %s' % (log['errors'], log['other']))
    br.close()

    # ---- the threshold is read from config.js
    br, pg, log = make(pw, users=7)
    pg.route(BASE + 'config.js*', lambda r: r.fulfill(status=200, content_type='application/javascript', body=open(ROOT + '/config.js').read().replace('userCounterMin: 100', 'userCounterMin: 5')))
    pg.goto(BASE); pg.wait_for_selector('#hm-login', state='visible')
    until(pg, "document.querySelector('#hm-users').hidden === false")
    ok('7' in pg.inner_text('#hm-users'), 'counter shows once the count reaches the config threshold')
    br.close()
    br, pg, log = make(pw, users=99)
    with pg.expect_response(lambda r: 'rpc/user_count' in r.url): pg.goto(BASE)  # a hidden counter only means something once the count has come back
    pg.wait_for_selector('#hm-login', state='visible'); calm(pg)
    ok(pg.is_hidden('#hm-users'), '99 is still hidden')
    br.close()
    br, pg, log = make(pw, users=100); pg.goto(BASE); pg.wait_for_selector('#hm-login', state='visible')
    until(pg, "document.querySelector('#hm-users').hidden === false")
    ok('100' in pg.inner_text('#hm-users'), '100 shows')
    br.close()

    # ---- desktop
    br, pg, log = make(pw); pg.set_viewport_size({'width': 1280, 'height': 860}); pg.goto(BASE); pg.wait_for_selector('#hm-login', state='visible'); calm(pg)
    sides = pg.evaluate("[...document.querySelectorAll('.hm-feat')].map(l => l.querySelector('.hm-phone').getBoundingClientRect().x < l.querySelector('.hm-ftext').getBoundingClientRect().x)")
    ok(sides == [True, False, True], 'desktop: each screen sits beside its text, on alternating sides: %s' % sides)
    hero = pg.evaluate("(() => { const a = document.querySelector('.hm-copy').getBoundingClientRect(), b = document.querySelector('.hm-stage').getBoundingClientRect(); return [a.right <= b.left + 1, a.top < 400]; })()")
    ok(hero == [True, True], 'desktop: the hero text and the phones side by side: %s' % hero)
    ys = pg.evaluate("[...document.querySelectorAll('.hm-cards li')].map(l => Math.round(l.getBoundingClientRect().y))")
    ok(len(ys) == 2 and len(set(ys)) == 1, 'desktop: the two cards sit side by side: %s' % ys)
    ok(pg.get_attribute('.hm-barcta', 'aria-hidden') == 'true' and pg.evaluate("getComputedStyle(document.querySelector('.hm-barcta')).opacity") == '0', 'the bar has no Build my plan first while the hero is in view')
    pg.evaluate("document.querySelector('.hm-ai').scrollIntoView()"); until(pg, BAR_ON); calm(pg)
    ok(pg.get_attribute('.hm-barcta', 'aria-hidden') is None and pg.evaluate("getComputedStyle(document.querySelector('.hm-barcta')).opacity") == '1' and pg.evaluate("document.querySelector('.hm-bar').getBoundingClientRect().top") == 0, 'scrolled past the hero: the bar stays on top with Build my plan first')
    ok(pg.get_attribute('.hm-barcta', 'data-go') == 'hm-trial', 'the bar button opens the plan, not sign-up')
    ok(pg.evaluate("[...document.querySelectorAll('#v-home .rv')].filter(e => e.getBoundingClientRect().bottom < innerHeight && e.getBoundingClientRect().top > 0).every(e => e.classList.contains('seen'))"), 'sections on screen have come in')
    ok(pg.locator('.hm-faq details').count() == 11 and pg.locator('.hm-faq details[open]').count() == 0, 'eleven questions, all closed')
    pg.click('.hm-faq summary >> nth=0'); ok(pg.is_visible('.hm-faq details >> nth=0 >> p'), 'a tap opens the answer')
    pg.click('.hm-faq summary >> nth=0'); calm(pg); ok(pg.locator('.hm-faq details[open]').count() == 0, 'a second tap folds it shut again')
    pg.click('.hm-end [data-go="hm-signup"]'); pg.wait_for_selector('#auth, .au-form', state='visible')
    ok(pg.is_visible('#auth') or pg.is_visible('.au-form'), 'the last Create an account opens sign-up')
    ok(pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), 'desktop: no sideways page scroll')
    br.close()

    # ---- the comparison table, the why panels and the home screen button
    br, pg, log = make(pw); pg.set_viewport_size({'width': 390, 'height': 844}); pg.goto(BASE); pg.wait_for_selector('#hm-login', state='visible'); calm(pg)
    ok(pg.evaluate("document.querySelectorAll('.hm-cmp tbody tr').length") >= 20 and pg.get_attribute('.hm-cmp', 'tabindex') == '0' and pg.get_attribute('.hm-cmp', 'role') == 'region', 'comparison: a table in a focusable region')
    COLS = "[...document.querySelectorAll('.hm-cmp thead th')].filter(t => getComputedStyle(t).display !== 'none').map(t => t.textContent)"
    ok(pg.evaluate("(() => { const c = document.querySelector('.hm-cmp'); return c.scrollWidth <= c.clientWidth + 1 && document.documentElement.scrollWidth <= innerWidth; })()"), 'comparison: on a phone nothing scrolls sideways')
    ok(pg.evaluate(COLS)[1:] == ['Yes Coach!', 'Hevy Pro'] and pg.is_visible('.hm-vs'), 'comparison: on a phone, Yes Coach! next to one app, Hevy first: %s' % pg.evaluate(COLS))
    pg.locator('.hm-vs .seg-b >> nth=1').scroll_into_view_if_needed(); pg.click('.hm-vs .seg-b >> nth=1')
    ok(pg.evaluate(COLS)[1:] == ['Yes Coach!', 'Strong PRO'] and pg.get_attribute('.hm-vs .seg-b >> nth=1', 'aria-checked') == 'true' and pg.get_attribute('.hm-vs .seg-b >> nth=0', 'aria-checked') == 'false', 'comparison: the buttons switch the app it is set against: %s' % pg.evaluate(COLS))
    ok(pg.evaluate("[...document.querySelectorAll('.hm-cmp .cm-not th[scope=row]')].map(t => t.textContent)").__contains__('Apple Watch app'), 'comparison: says what we do not have yet')
    vrow = pg.evaluate("(() => { const th = [...document.querySelectorAll('.hm-cmp th[scope=row]')].find(t => t.textContent === 'Exercise videos'); const td = th.nextElementSibling; return { not: !!th.closest('.cm-not'), cls: td.className, text: td.textContent }; })()")
    ok(vrow == {'not': False, 'cls': 'cm-y', 'text': 'For 198 exercises'}, 'comparison: exercise videos are in the main group, for 198 exercises: %s' % vrow)
    ok(pg.is_visible('#hm-install') and pg.evaluate("document.querySelector('#hm-install').closest('#hm-why-app') !== null"), 'the home screen button sits in Why not an app')
    pg.locator('#hm-install').scroll_into_view_if_needed(); pg.click('#hm-install'); pg.wait_for_selector('#hm-install-panel', state='visible')
    ok(pg.is_visible('#hm-install-panel') and pg.locator('#hm-install-panel li').count() >= 2, 'the home screen button shows the steps where the browser cannot install in one tap')
    ok(pg.locator('.hm-faq details').count() == 11, 'the free and the app question moved into their own panels')
    # the bar: Put on home screen next to the language, its steps in a panel under the bar
    pg.evaluate("window.scrollTo(0, 0)"); until(pg, "window.scrollY === 0"); calm(pg)
    ok(pg.is_visible('#hm-binst') and pg.evaluate("document.querySelector('#hm-binst b').textContent") == 'App' and 'Put on home screen' in pg.text_content('#hm-binst'), 'header: an App button, named Put on home screen for a screen reader')
    pg.click('#hm-binst'); pg.wait_for_selector('#hm-inst-pop', state='visible')
    ok(pg.is_visible('#hm-inst-pop') and pg.locator('#hm-inst-pop li').count() >= 2 and pg.get_attribute('#hm-binst', 'aria-expanded') == 'true', 'header: it opens the steps under the bar')
    pg.mouse.click(180, 760); pg.wait_for_selector('#hm-inst-pop', state='hidden')
    ok(not pg.is_visible('#hm-inst-pop') and pg.get_attribute('#hm-binst', 'aria-expanded') == 'false', 'header: a tap elsewhere closes them')
    br.close()

    # ---- second review round: the Feedback text has no button signed out; the stuck bar stays one line; dark mode fetches only dark shots; tablet hero clear of the strip
    en_h = None
    for lang in ('en', 'nl', 'fr'):
        br, pg, log = make(pw); pg.set_viewport_size({'width': 360, 'height': 740}); pg.add_init_script("localStorage.setItem('yc-lang', '%s')" % lang)
        pg.goto(BASE); pg.wait_for_selector('#hm-login', state='visible')
        # the widths below are only meaningful in the chosen language: wait until the headline is no longer the English one
        if en_h is None: en_h = pg.evaluate("document.querySelector('.hm-h').textContent")
        else: until(pg, "document.querySelector('.hm-h').textContent !== " + json.dumps(en_h))
        calm(pg)
        ok(pg.evaluate("getComputedStyle(document.querySelector('#hm-fb')).display") == 'none', '%s: signed out, no Feedback heading without its button' % lang)
        fit = pg.evaluate("(() => { const r = (s) => document.querySelector(s).getBoundingClientRect(); const l = r('#hm-logo'), i = r('#hm-binst'), c = r('#hm-chip'); return [Math.round(i.left - l.right), Math.round(c.left - i.right), Math.round(c.right), i.height]; })()")
        ok(fit[0] > 0 and fit[1] > 0 and fit[2] <= 360 and fit[3] <= 44, '%s at 360: logo, Home screen and the language fit in the bar: %s' % (lang, fit))
        top = pg.evaluate("document.querySelector('.hm-bar').getBoundingClientRect().height")
        pg.evaluate("document.querySelector('.hm-ai').scrollIntoView()"); until(pg, BAR_ON); calm(pg)
        r = pg.evaluate("(() => { const b = document.querySelector('.hm-bar').getBoundingClientRect(), c = document.querySelector('.hm-barcta').getBoundingClientRect(), l = document.querySelector('#hm-logo').getBoundingClientRect(); return [b.height, c.height, c.left - l.right]; })()")
        ok(top <= 56 and r[0] <= 56 and r[1] <= 44 and r[2] > 0, '%s at 360: the bar stays one line and clear of the logo, before and after it sticks: %s %s' % (lang, top, r))
        st = pg.evaluate("(() => { const i = document.querySelector('#hm-binst'), c = document.querySelector('.hm-barcta').getBoundingClientRect(), ir = i.getBoundingClientRect(), l = document.querySelector('#hm-logo').getBoundingClientRect(); return [getComputedStyle(i.querySelector('b')).display, Math.round(c.left - ir.right), Math.round(ir.left - l.right), Math.round(c.right)]; })()")
        ok(st[0] == 'none' and st[1] > 0 and st[2] > 0 and st[3] <= 360, '%s at 360, stuck: the home screen icon alone next to Build my plan: %s' % (lang, st))
        br.close()
    br, pg, log = make(pw); pg.set_viewport_size({'width': 1280, 'height': 860}); pg.add_init_script("localStorage.setItem('yc-theme', '\"dark\"')")
    shots = []; pg.on('request', lambda r: shots.append(r.url.split('/shots/')[1]) if '/shots/' in r.url else None)
    pg.goto(BASE); pg.wait_for_selector('#hm-login', state='visible')
    until(pg, "[...document.querySelectorAll('.hm-shots img')].some(i => i.complete && i.naturalWidth > 0)"); calm(pg)  # a shot has come in, so the requests for them have been made
    ok(shots and all(x.endswith('-dark.webp') for x in shots), 'dark mode: only the dark screenshots are fetched: %s' % shots)
    br.close()
    for w in (600, 820, 1000):
        br, pg, log = make(pw); pg.set_viewport_size({'width': w, 'height': 900}); pg.goto(BASE); pg.wait_for_selector('#hm-login', state='visible'); calm(pg)
        g = pg.evaluate("(() => { const ph = Math.max(...[...document.querySelectorAll('.hm-stage .hm-phone, .hm-stage .hm-float')].filter(e => e.offsetParent).map(e => e.getBoundingClientRect().bottom)); return [Math.round(ph), Math.round(document.querySelector('.hm-shots').getBoundingClientRect().top)]; })()")
        ok(g[0] <= g[1], 'at %d px the hero phones end above the screenshots: %s' % (w, g))
        br.close()

    # ---- signed in: the changelog lives under More
    br, pg, log = make(pw, signed_in=True); pg.goto(BASE + '#home'); pg.wait_for_selector('#v-home', state='visible'); calm(pg)  # signed in opens Train; #home asks for the landing view
    pg.click('#tab-settings'); pg.wait_for_selector('#more-news', state='visible')
    pg.click('#more-news'); pg.wait_for_selector('#v-news', state='visible')
    ok(pg.locator('#changelog .cl-item').count() > 5, 'More > What\'s new lists the changes')
    ok('New start page' in pg.text_content('#changelog'), 'the newest entry is there')
    ok(pg.get_attribute('#tab-settings', 'class').find('in-more') >= 0, 'the More tab stays marked')
    pg.click('#news-back'); pg.wait_for_selector('#v-settings', state='visible')
    ok(pg.is_hidden('#v-news'), 'back returns to More')
    pg.click('#mark'); pg.wait_for_selector('#v-home', state='visible'); calm(pg)
    ok(pg.is_hidden('#hm-chip') and pg.is_hidden('#hm-login'), 'signed in: no header chip and no sign-in on Home')
    ok(not log['errors'] and not log['other'], 'signed in: no errors: %s %s' % (log['errors'], log['other']))
    br.close()
print(n, 'landing checks passed')
