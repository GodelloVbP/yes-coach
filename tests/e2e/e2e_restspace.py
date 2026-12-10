"""The rest bar takes room at the bottom: the end of the page and an open exercise list both stay above it, whichever came first, and when
the bar comes up at the end of the page, the page moves up with it."""
from harness import *

def seed(be):
    seed_root(be)
    for k in ('bench', 'row', 'curl'): seed_exercise(be, k, k.title())
    seed_template(be, 'a', 'Upper A', [item(k, i, 3, '10', target_at='2026-01-01') for i, k in enumerate(('bench', 'row', 'curl'))], kind='Other', focus='', weekday=WEEKDAY)

GEOM = """() => { const rb = document.querySelector('#restbar'); const fb = document.querySelector('.focusbar');
  const bars = [rb, fb].filter((b) => b && b.getClientRects().length).map((b) => b.getBoundingClientRect().top);
  const barTop = bars.length ? Math.min(...bars) : innerHeight;
  const els = [...document.querySelectorAll('main *')].filter((e) => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && e.offsetHeight > 0 && !e.closest('[hidden]') && !e.closest('.focusbar') && !e.closest('#restbar'));
  const low = els.reduce((m, e) => Math.max(m, e.getBoundingClientRect().bottom), 0);
  return { barTop: Math.round(barTop), lowest: Math.round(low), left: Math.round(document.documentElement.scrollHeight - innerHeight - scrollY), resting: document.body.classList.contains('resting') }; }"""

PK = """() => { const l = document.querySelector('.pk-list'); const r = l.getBoundingClientRect(); const rb = document.querySelector('#restbar'); const fb = document.querySelector('.focusbar');
  const bars = [rb, fb].filter((b) => b && b.getClientRects().length).map((b) => b.getBoundingClientRect().top); const bar = bars.length ? Math.min(...bars) : innerHeight;
  return { listBottom: Math.round(r.bottom), barTop: Math.round(bar), h: Math.round(r.height), resting: document.body.classList.contains('resting') }; }"""

with browse() as pw:
    # the end of the page with the bar up, in both views
    for mode in ('one exercise at a time', 'all exercises'):
        be = Backend(); seed(be)
        def sc(page, mode=mode):
            page.set_viewport_size({'width': 390, 'height': 760})
            start_workout(page, settle=400)
            if mode == 'all exercises':
                page.get_by_text('All exercises').first.click(); page.wait_for_timeout(500)
            tick(page, 'bench_1'); page.wait_for_selector('#restbar', state='visible'); page.wait_for_timeout(500)
            page.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)"); page.wait_for_timeout(600)
            g = page.evaluate(GEOM)
            check('%s: at the end of the page nothing is under the bar' % mode, g['lowest'] <= g['barTop'] + 1 and g['left'] <= 2, g)
        errs = session(pw, be, ALICE, sc, width=390); check('no page errors (%s)' % mode, not errs, errs)

    # an open exercise list and the bar, in either order
    for order in ('the bar first, then the list', 'the list first, then the bar'):
        be = Backend(); seed(be)
        def sc3(page, order=order):
            page.set_viewport_size({'width': 390, 'height': 760})
            start_workout(page, settle=400)
            if order.startswith('the bar'):
                tick(page, 'bench_1'); page.wait_for_selector('#restbar', state='visible'); page.wait_for_timeout(500)
                page.get_by_role('button', name='+ Add exercise').first.click(); page.wait_for_timeout(600)
            else:
                page.get_by_role('button', name='+ Add exercise').first.click(); page.wait_for_timeout(600)
                page.evaluate("() => window.scrollTo(0, 0)")
                tick(page, 'bench_1'); page.wait_for_selector('#restbar', state='visible'); page.wait_for_timeout(500)
                page.evaluate("() => document.querySelector('.pk:not([hidden])').scrollIntoView({block: 'start'})"); page.wait_for_timeout(500)
            g = page.evaluate(PK)
            check('%s: the bar is up' % order, g['resting'], g)
            check('%s: the list ends above the bar' % order, g['listBottom'] <= g['barTop'] + 1, g)
            check('%s: and still has room' % order, g['h'] >= 200, g)
        errs = session(pw, be, ALICE, sc3, width=390); check('no page errors (%s)' % order, not errs, errs)
    # the bar going away gives the room back to the list
    be = Backend(); seed(be)
    def sc4(page):
        page.set_viewport_size({'width': 390, 'height': 760})
        start_workout(page, settle=400)
        tick(page, 'bench_1'); page.wait_for_selector('#restbar', state='visible'); page.wait_for_timeout(500)
        page.get_by_role('button', name='+ Add exercise').first.click(); page.wait_for_timeout(600)
        page.evaluate("() => document.activeElement && document.activeElement.blur()"); page.wait_for_timeout(900)   # stop typing: the bars come back
        check('the bar is back after typing stops', page.locator('#restbar').is_visible())
        h1 = page.evaluate(PK)['h']
        check('with the bar back, the list ends above it', page.evaluate(PK)['listBottom'] <= page.evaluate(PK)['barTop'] + 1, page.evaluate(PK))
        page.evaluate("() => document.querySelector('#rest-skip').click()"); page.wait_for_timeout(600)
        g = page.evaluate(PK)
        check('skipping the rest: the workout bar takes the rest bar\'s place and the list fits above it again', not g['resting'] and g['listBottom'] <= g['barTop'] + 1 and g['barTop'] - g['listBottom'] <= 24, (h1, g))
    session_ok(pw, be, sc4, 'skip', width=390)
done()
