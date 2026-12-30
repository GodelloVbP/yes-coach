"""When the rest bar comes up the page does not jump: scrolled near the end (but not at it) the page stays where it is; at the very end
it moves up with the bar so the last content is not left under it. Rebuilding the cards (a weight step) keeps the scroll place."""
from harness import *

def seed(be):
    seed_root(be)
    seed_push_day(be)

def tickjs(page, key):
    b = page.locator('.set:has(#f-%s-load) .set-tick' % key).bounding_box()
    page.mouse.click(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2)
def maxy(page): return page.evaluate('document.documentElement.scrollHeight - innerHeight')

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        page.set_viewport_size({'width': 390, 'height': 844})
        start_workout(page, button='text=Start Push day', settle=400)
        page.fill('#f-bench_1-load', '60'); page.fill('#f-bench_1-reps', '8'); page.fill('#f-bench_2-load', '60'); page.fill('#f-bench_2-reps', '8'); page.fill('#f-bench_3-load', '60'); page.fill('#f-bench_3-reps', '8')
        # the first tick takes the + Warm-up button away (the button row can lose a line); measure after that, so the page keeps its height
        tickjs(page, 'bench_1'); page.wait_for_selector('#restbar', state='visible'); page.click('#rest-skip'); page.wait_for_timeout(400)
        page.click('.fold-note'); page.wait_for_timeout(400)  # open, so that the page is long enough to scroll
        m = maxy(page); y = m - 60
        check('the page can scroll', m > 150, m)
        page.evaluate('scrollTo(0, %d)' % y); page.wait_for_timeout(300)
        tickjs(page, 'bench_3')
        check('the bar comes up', until(lambda: vis(page, '#restbar')))
        page.wait_for_timeout(900)
        check('60 px from the end: the page stays where it is', abs(page.evaluate('scrollY') - y) <= 2, (y, page.evaluate('scrollY')))
        # at the very end: the page moves up with the bar
        page.click('#rest-skip') if page.locator('#rest-skip').count() else page.locator('.rest-acts button').nth(1).click()
        check('the bar goes away', until(lambda: not vis(page, '#restbar')))
        m = maxy(page); page.evaluate('scrollTo(0, %d)' % m); page.wait_for_timeout(300)
        page.evaluate("document.querySelector('.set:has(#f-bench_2-load) .set-tick').click()")  # at the very end it can sit under the sticky exercise list
        check('the bar comes up at the end', until(lambda: vis(page, '#restbar')))
        page.wait_for_timeout(600)
        check('at the very end: still at the end, nothing left under the bar', abs(page.evaluate('scrollY') - maxy(page)) <= 2, (page.evaluate('scrollY'), maxy(page)))
    session_ok(pw, be, s1, width=390)

    # ---- iPhone: after the keyboard the visible screen hangs below the page; the bars follow it to the bottom of what you see
    be = Backend(); seed(be)
    MOCK = """(() => { const L = {}; const m = { offsetTop: 0, offsetLeft: 0, pageTop: 0, scale: 1, width: innerWidth, height: innerHeight,
          addEventListener(t, f) { (L[t] = L[t] || []).push(f); }, removeEventListener() {} };
          Object.defineProperty(window, 'visualViewport', { value: m, configurable: true });
          window.__vv = (top, h) => { m.offsetTop = top; m.height = h; [].concat(L.scroll || [], L.resize || []).forEach((f) => f()); }; })()"""
    def s2(page):
        page.set_viewport_size({'width': 390, 'height': 844})
        page.add_init_script(MOCK)
        start_workout(page, button='text=Start Push day', settle=400)
        page.fill('#f-bench_1-load', '60'); page.fill('#f-bench_1-reps', '8'); tickjs(page, 'bench_1')
        check('the bar is up', until(lambda: vis(page, '#restbar')))
        top = lambda sel: page.evaluate("document.querySelector('%s').getBoundingClientRect().bottom" % sel)
        page.wait_for_timeout(800)
        r0 = f0 = top('#restbar')
        check('resting: the rest bar ends at the bottom of the screen, the workout bar steps aside', abs(f0 - 844) <= 2 and not vis(page, '#focusbar'), f0)
        page.evaluate('window.__vv(300, 844)'); page.wait_for_timeout(300)
        check('screen hanging 300 px below the page: both bars move down 300', abs(top('#restbar') - r0 - 300) <= 2, (r0, top('#restbar')))
        page.evaluate('window.__vv(0, 844)'); page.wait_for_timeout(300)
        check('back to normal: the bars are back', abs(top('#restbar') - r0) <= 2, top('#restbar'))
        page.evaluate('window.__vv(0, 500)'); page.wait_for_timeout(300)
        check('a keyboard that is open (shorter screen) does not pull the bars down', abs(top('#restbar') - f0) <= 2, top('#restbar'))
    session_ok(pw, be, s2, 'visual viewport', width=390)
done()
