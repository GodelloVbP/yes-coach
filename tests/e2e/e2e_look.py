"""The look of December 2026: one orange button leads Train, the mark in the bottom bar glides to the tab, pages below another slide in and out,
the workout menus open and close the same way, nothing moves with reduced motion, everything stays readable and big enough to tap, and the look
from before comes back with the switch under More, Appearance or with newLook: false."""
import harness
from harness import *

harness.MOTION = True  # this file is about what moves

OUTSIDE = BASE.replace('index.html', 'privacy.html')
LOOK = "document.documentElement.classList.contains('look2')"
MENU = "document.documentElement.classList.contains('menu2')"
# how the page on screen came in: the distance it started from and whether it moved at all
SLID = """() => { const v = document.querySelector('.view:not([hidden])'); return { dx: v.style.getPropertyValue('--dx'), on: v.classList.contains('enter') && getComputedStyle(v).animationName !== 'none' }; }"""
# the middle of the orange mark against the middle of the tab you are on
MARK = """() => { const m = document.querySelector('.nav-mk').getBoundingClientRect(), t = document.querySelector('.mainnav .tab[aria-current="page"], .mainnav .tab.in-more').getBoundingClientRect(); return Math.round(Math.abs(m.left + m.width / 2 - t.left - t.width / 2)); }"""
SMALL = """() => [...document.querySelectorAll('button, a[href], input:not([type=hidden]), summary')].filter((e) => e.checkVisibility({ checkVisibilityCSS: true }) && e.getClientRects().length && !e.closest('.sr-only'))
  .map((e) => { const l = e.matches('input') && e.closest('label'); const r = (l || e).getBoundingClientRect(); return [e.id || e.className || e.tagName, Math.round(e.offsetWidth > r.width ? e.offsetWidth : r.width), Math.round(r.height)]; }).filter((x) => x[1] < 44 || x[2] < 44)"""
# text against the nearest solid background behind it; large or bold headings need 3, the rest 4.5
LOW = r"""(root) => { const cv = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const px = (c) => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); return [...cv.getImageData(0, 0, 1, 1).data]; };
  const L = (c) => { const f = c.slice(0, 3).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]; };
  const solid = (e, p) => { const c = px(getComputedStyle(e, p).backgroundColor); return c[3] > 250 && (!p || getComputedStyle(e, p).content !== 'none') ? c : null; };
  const behind = (e) => { for (; e; e = e.parentElement) { const c = (e.matches('.seg-b, .chip, .fd-chip') && solid(e, '::before')) || solid(e); if (c) return c; } return [255, 255, 255, 255]; };
  const out = [];
  document.querySelectorAll(root).forEach((e) => { if (!e.checkVisibility({ checkVisibilityCSS: true }) || e.closest('.sr-only, [disabled], svg') || ![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) return;
    const s = getComputedStyle(e), size = parseFloat(s.fontSize); if (size < 2) return;
    const a = L(px(s.color)), b = L(behind(e)), k = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    if (k < (size >= 24 || (size >= 18.6 && s.fontWeight >= 700) ? 3 : 4.5)) out.push([e.textContent.trim().slice(0, 30), Math.round(k * 100) / 100]); });
  return out; }"""

def full():
    be = Backend(); seed_root(be, nutrition={'kcal': 2200, 'protein': 140}); seed_push_day(be)
    seed_template(be, 'pull', 'Pull day', [item('bench', 1, 3)], order=2)
    for d in range(3, 60, 3): seed_session(be, days_ago(d), {'bench_%d' % n: work_set('bench', n, load=60 + (60 - d) // 6) for n in (1, 2, 3)})
    for d in range(0, 6): seed_food(be, days_ago(d), {'e%d' % i: {'name': 'Oats %d' % i, 'kcal': 300, 'p': 12, 'c': 50, 'f': 6, 'at': i} for i in range(3)})
    return be

def fresh(page, sel='#btn-start'):
    page.goto(OUTSIDE); page.goto(BASE); page.wait_for_selector(sel, timeout=8000)

def look_page(page):
    page.click('#tab-settings'); page.click('#more-look'); page.wait_for_selector('#look2-row [role=radio]', state='visible')

if __name__ == '__main__' and not OLD_MENUS and not OLD_LOOK:
  with browse() as pw:
    # ---- Train: one thing leads
    def s1(page):
        fresh(page); check('the new look is on', page.evaluate(LOOK))
        orange = page.evaluate("[...document.querySelectorAll('#v-train .skew.pop')].filter((b) => b.getClientRects().length).map((b) => b.id)")
        check('Start is the one orange button on Train', orange == ['btn-start'], orange)
        g = page.evaluate("(() => { const r = (s) => document.querySelector(s).getBoundingClientRect(); return { start: r('#btn-start').width, card: r('#today-card').width, below: r('#btn-swap').top >= r('#btn-start').bottom }; })()")
        check('Start takes the width of the card', g['start'] > g['card'] * 0.85, g); check("Change today's workout is under it", g['below'], g)
        check('the logo is shown once, in the top bar', page.is_hidden('#v-train .brand') and page.is_visible('#mark .ab-logo'))
        page.click('#mark'); check('Home opens on what the app is for, and Train is one tap away', until(lambda: page.is_visible('#h-home') and page.is_visible('#hm-train'))); page.click('#tab-train'); page.wait_for_selector('#btn-start', state='visible')
        check('and the button still says what it is', page.get_attribute('#mark', 'aria-label') == 'Yes Coach! home')
        page.click('#btn-swap'); page.wait_for_selector('.sheet .slab', state='visible'); check('the other workouts come up in a sheet, each in its colour', page.evaluate("[...document.querySelectorAll('.sheet .slab')].every((b) => getComputedStyle(b).backgroundColor !== getComputedStyle(document.querySelector('#today-card')).backgroundColor)"))
        page.keyboard.press('Escape'); check('and it closes again', until(lambda: page.locator('.sheet').count() == 0))
    session_ok(pw, full(), s1, 'train', width=390)

    # ---- the rest bar in the dark: Next is dark on orange, as every orange button
    def rest(page):
        page.evaluate("localStorage.setItem('yc-theme', JSON.stringify('dark'))"); page.reload(); start_workout(page)
        for k in ('bench_1', 'bench_2', 'bench_3'): log_set(page, k, 60, 8)
        page.wait_for_selector('.rest-next', state='visible'); low = page.evaluate(LOW, '.rest-next'); check('Next in the rest bar is readable', not low, low)
    be = Backend(); seed_root(be); seed_push_day(be); session_ok(pw, be, rest, 'rest bar', width=390)

    # ---- movement: the mark, the pages, the menus
    def s2(page):
        fresh(page); check('the mark is over Train', page.evaluate(MARK) <= 1, page.evaluate(MARK))
        for tab in ('plan', 'food', 'settings', 'progress'):
            page.click('#tab-' + tab); check('the mark goes to ' + tab, until(lambda: page.evaluate(MARK) <= 1, 2), page.evaluate(MARK))
            check(tab + ' fades in and does not slide', page.evaluate(SLID)['dx'] == '0px', page.evaluate(SLID))
        page.click('#tab-train'); page.wait_for_timeout(400); page.click('#tab-settings'); mid = page.evaluate(MARK)
        check('and it glides there', mid > 1, mid)
        for row in ('look', 'exercises', 'news', 'logging'):
            page.click('#more-' + row); page.wait_for_selector('#nav-back', state='visible'); check(row + ' comes in from the right', page.evaluate(SLID) == {'dx': '40px', 'on': True}, page.evaluate(SLID))
            page.click('#nav-back'); page.wait_for_selector('#more-list', state='visible'); check('the way back from %s comes in from the left' % row, page.evaluate(SLID) == {'dx': '-40px', 'on': True}, page.evaluate(SLID))
        plan_workout(page, 'Push day'); check('Edit day comes in from the right', page.evaluate(SLID)['dx'] == '40px', page.evaluate(SLID))
        page.evaluate('history.back()'); page.wait_for_selector('#editor .slab', state='visible'); check("the phone's Back slides it out", until(lambda: page.evaluate(SLID)['dx'] == '-40px', 2), page.evaluate(SLID))
        check('no sideways scroll while a page moves', page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        page.click('#tab-train'); page.click('#btn-start'); page.wait_for_selector('#f-bench_1-load', state='visible')
        # each menu: closed for the app at once, its picture gone a moment later
        fading = "(sel) => { const e = document.querySelector(sel); return !!e && (e.hidden || e.gone === true) && e.getAnimations().length > 0; }"
        for name, btn, sel in (('exercise menu', '.ex:not(.off) .ex-menu-btn', '.ex:not(.off) .ex-menu'), ('workout menu', '#sb-more', '#sb-menu'), ('set menu', '.ex:not(.off) .set-n >> nth=1', '.kmenu')):
            page.locator(btn).click(); page.wait_for_selector(sel, state='visible'); page.wait_for_timeout(250)
            check(name + ' closes with a short movement', page.evaluate("(sel) => { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); const f = %s; return f(sel); }" % fading, sel))
            check(name + ' is gone after it', until(lambda: page.locator(sel).count() == 0 or page.is_hidden(sel), 2))
        # Measure: a question, one line, two equal choices
        page.locator('.ex:not(.off) .ex-menu-btn').click(); page.locator('.ex:not(.off) .ex-measure').click(); box = page.locator('.ex:not(.off) .ex-measure-box'); box.wait_for(state='visible')
        check('Measure has no orange button', box.locator('.pop').count() == 0); check('and Keep is a link', box.locator('.textbtn.confirm-keep').count() == 1)
        check('and says it in few words', len(box.inner_text().split()) < 40, box.inner_text())
    session_ok(pw, full(), s2, 'movement', width=390)

    # ---- the phone set to less motion: the same screens, nothing moves
    def s3(page):
        page.emulate_media(reduced_motion='reduce'); fresh(page); page.click('#tab-settings'); check('the mark is there at once', page.evaluate(MARK) <= 1, page.evaluate(MARK))
        page.click('#more-look'); page.wait_for_selector('#nav-back', state='visible'); check('a page does not slide', page.evaluate(SLID)['on'] is False, page.evaluate(SLID))
        page.click('#tab-train'); page.click('#btn-start'); page.wait_for_selector('#f-bench_1-load', state='visible'); page.click('#sb-more')
        check('the menu does not move', page.evaluate("document.querySelector('#sb-menu').getAnimations().length") == 0); page.keyboard.press('Escape'); check('and is gone at once', page.is_hidden('#sb-menu'))
    session_ok(pw, full(), s3, 'less motion', width=390)

    # ---- food: what you add is seen going into the bar
    def s4(page):
        fresh(page); page.click('#tab-food'); page.wait_for_selector('.fd-bar', state='visible'); was = page.evaluate("document.querySelector('.fd-bar.p i').style.width")
        page.evaluate("() => { window.moved = []; const go = Element.prototype.animate; Element.prototype.animate = function (f, o) { if (this.matches('.fd-bar.p i')) window.moved.push(f.map((x) => x.width)); return go.call(this, f, o); }; }")
        page.locator('#fd-list .fd-row [aria-label^="Remove"]').first.click()
        check('a bar moves to its new length', until(lambda: page.evaluate("document.querySelector('.fd-bar.p i').style.width") != was), was)
        now = page.evaluate("document.querySelector('.fd-bar.p i').style.width"); check('and is seen going there from the old one', [[round(float(w.rstrip('%'))) for w in m] for m in page.evaluate('window.moved')] == [[round(float(w.rstrip('%'))) for w in (was, now)]], (page.evaluate('window.moved'), was, now))
    session_ok(pw, full(), s4, 'food', width=390)

    # ---- readable and big enough, light and dark; German on a small phone and large text stay on the screen
    for theme in ('light', 'dark'):
        def s5(page):
            page.evaluate("(t) => localStorage.setItem('yc-theme', JSON.stringify(t))", theme); fresh(page)
            low = page.evaluate(LOW, '#today-card, #today-card *, #today-more *'); check(theme + ': Train is readable', not low, low)
            page.click('#btn-swap'); page.wait_for_selector('.sheet .slab', state='visible'); low = page.evaluate(LOW, '.sheet *'); check(theme + ': the sheet is readable', not low, low); page.keyboard.press('Escape'); page.wait_for_selector('.sheet', state='detached')
            for tab in ('plan', 'progress', 'food', 'settings'):
                page.click('#tab-' + tab); page.wait_for_timeout(500); low = page.evaluate(LOW, '.view:not([hidden]) :is(.seg-b, .chip, .prow *, .slab *, .gorow *, .say, .sec, .p-head *, .fd-meter *, .more-row *, .note)'); check('%s: %s is readable' % (theme, tab), not low, low)
        session_ok(pw, full(), s5, theme, width=390)
    def s6(page):
        fresh(page); page.wait_for_timeout(300)
        for tab in ('train', 'settings'):
            page.click('#tab-' + tab); page.wait_for_timeout(300); small = [x for x in page.evaluate(SMALL) if 'wk-blk' not in str(x[0]) and 'mo-blk' not in str(x[0])]  # seven days on one row: as wide as the phone allows
            check(tab + ': everything is 44 px or more', not small, small)
        page.click('#more-logging'); page.wait_for_selector('#set-rir', state='visible'); check('a switch is a switch you can tap', page.evaluate("document.querySelector('#set-rir').closest('label').offsetHeight") >= 44)
        on = page.is_checked('#set-rir'); page.click('#set-rir'); check('and it switches', page.is_checked('#set-rir') != on)
        page.click('#tab-settings'); icons = page.evaluate("[...document.querySelectorAll('#more-list .more-row')].filter((r) => { const s = r.querySelector('svg.more-ico'); return !s || !s.childElementCount || s.getAttribute('aria-hidden') !== 'true'; }).map((r) => r.id)"); check('every row of More has an icon', not icons, icons)
        page.click('#tab-train'); page.click('#btn-start'); page.wait_for_selector('.ex:not(.off) .ex-menu-btn', state='visible'); r = page.locator('.ex:not(.off) .ex-menu-btn').bounding_box(); check('the … button is 44 px', min(r['width'], r['height']) >= 44, r)
    session_ok(pw, full(), s6, 'sizes', width=390)
    WIDE = "document.documentElement.scrollWidth - innerWidth"
    for name, kw, size in (('German at 360 px', dict(width=360, lang='de'), None), ('200% text', dict(width=390), '200%')):
        def s7(page):
            fresh(page)
            if size: page.evaluate("(s) => { document.documentElement.style.fontSize = s; window.dispatchEvent(new Event('resize')); }", size); page.wait_for_timeout(300)
            for tab in ('train', 'plan', 'progress', 'food', 'settings'):
                page.click('#tab-' + tab); page.wait_for_timeout(350); check('%s: %s does not scroll sideways' % (name, tab), page.evaluate(WIDE) <= 0, page.evaluate(WIDE))
            plan_page(page, 'days'); rows = page.evaluate("new Set([...document.querySelectorAll('.pw-days:not(.pw-nums) .pk-chip')].map((b) => Math.round(b.getBoundingClientRect().top))).size")
            check(name + ': the seven days are one row' if not size else name + ': the days take two rows, so the names fit', rows == (2 if size else 1), rows)
            cut = page.evaluate("[...document.querySelectorAll('.pw-days .pk-chip')].filter((b) => b.firstElementChild.offsetWidth > b.clientWidth).map((b) => b.textContent)"); check(name + ': no day is cut off', not cut, cut)
        session_ok(pw, full(), s7, name, **kw)

    # ---- the way back, on this device and for everyone
    def s8(page):
        fresh(page); look_page(page); page.locator('#look2-row [role=radio]', has_text='Old').click(); page.wait_for_function('() => !' + LOOK, timeout=8000)
        check('Old brings the look from before', until(lambda: page.is_visible('#look2-row')) and page.evaluate(MENU)); check('on the page you were on', page.evaluate('location.hash') == '#settings/look', page.evaluate('location.hash'))
        page.click('#tab-train'); check('with its two buttons side by side and the logo on the page', until(lambda: page.is_visible('#v-train .brand')) and page.evaluate("document.querySelector('#btn-swap').classList.contains('skew')")); check('and no mark or icons of the new one', page.locator('.nav-mk, .more-ico').count() == 0)
        look_page(page); page.locator('#look2-row [role=radio]', has_text='New').click(); page.wait_for_function('() => ' + LOOK, timeout=8000); check('New goes forward again', page.evaluate(LOOK))
        page.wait_for_selector('#menu-row [role=radio]', state='visible'); page.locator('#menu-row [role=radio]', has_text='Old').click(); page.wait_for_function('() => !' + MENU, timeout=8000)
        check('the old menus take the new look with them', not page.evaluate(LOOK))
    session_ok(pw, full(), s8, 'the switch')
    def off(page):
        page.route('**/config.js*', lambda r: r.fulfill(content_type='text/javascript', body=(pathlib.Path(REPO) / 'config.js').read_text().replace('newLook: true', 'newLook: false')))
        fresh(page); check('newLook: false gives everyone the look from before', not page.evaluate(LOOK) and page.evaluate(MENU))
        page.click('#tab-settings'); page.click('#more-look'); page.wait_for_selector('#menu-row', state='visible'); check('and hides the choice', page.is_hidden('#look2-pick'))
        page.click('#nav-back'); page.click('#more-news'); page.wait_for_selector('#v-news:not([hidden])'); check("and What's new does not mention it", 'new look' not in page.inner_text('#v-news').lower())
    session_ok(pw, full(), off, 'config off')
    no_outside_requests()
    done()
elif __name__ == '__main__': print('passed 0 failed 0 (this file is about the new look; YC_MENU=old and YC_LOOK=old run the ones from before)')
