"""Blocks: in the old look every part of a page sits in a block, and neighbouring blocks take turns between two tints. In the new look colour means one
thing: the workout. So Train has one coloured block, today, in the colour the workout has in Plan, and the other pages have none."""
from harness import *

SAT = datetime.datetime(2026, 11, 7, 10, 0)
TONES = """() => [...document.querySelectorAll('.view:not([hidden]) .blk')].filter((b) => b.getClientRects().length)
  .map((b) => ({ id: b.id || b.className, tone: b.dataset.tone, bg: getComputedStyle(b).backgroundColor }))"""

def alternate(page, name, need=2):
    page.wait_for_timeout(400)
    t = page.evaluate(TONES)
    check(name + ': has blocks', len(t) >= need, t)
    check(name + ': neighbours never share a tint', all(a['tone'] != b['tone'] for a, b in zip(t, t[1:])), t)
    check(name + ': the tints differ on screen', all(a['bg'] != b['bg'] for a, b in zip(t, t[1:])), t)
    return t

def new_look(page):
    until(lambda: page.is_visible('#wz-go'))
    for _ in range(3): page.click('#wz-go'); page.wait_for_timeout(150)
    until(lambda: page.is_visible('#wz-start')); page.click('#wz-start'); until(lambda: page.is_visible('#btn-start')); page.wait_for_timeout(300)
    solid = "() => [...document.querySelectorAll('.view:not([hidden]) .blk')].filter((b) => b.getClientRects().length && getComputedStyle(b).backgroundColor !== 'rgba(0, 0, 0, 0)').map((b) => [b.id, getComputedStyle(b).backgroundColor])"
    t = page.evaluate(solid); check('Train: one coloured block, today', [x[0] for x in t] == ['today-card'], t)
    on_week(page); bar = day_bar(page, '2026-11-07'); want = bar.evaluate('(b) => getComputedStyle(b).backgroundColor')
    check('and it has the colour of that workout in Plan', t[0][1] == want, (t, want))
    for tab in ('progress', 'food', 'settings'):
        page.click('#tab-' + tab); page.wait_for_timeout(300); check(tab + ': no coloured blocks', not page.evaluate(solid), page.evaluate(solid))
        check(tab + ': no sideways scroll on a phone', page.evaluate('document.documentElement.scrollWidth <= innerWidth'))

be = Backend()
def run(page):
    until(lambda: page.is_visible('#wz-go'))
    for _ in range(3): page.click('#wz-go'); page.wait_for_timeout(150)
    until(lambda: page.is_visible('#wz-start')); page.click('#wz-start'); until(lambda: page.is_visible('#btn-start'))
    t = alternate(page, 'Train')
    check('Train: today, the week and the month are three blocks', [x['id'] for x in t] == ['today-card', 'week', 'ahead'], t)
    for tab in ('plan', 'progress', 'food'):
        page.click('#tab-' + tab); alternate(page, tab, 0 if tab == 'progress' else 2)  # Progress shows only its one message before the first session
    # a block that appears in between: the turns are worked out again
    page.evaluate("document.querySelector('#fd-meals').hidden = false")
    alternate(page, 'Food with Your meals shown')
    page.click('#tab-settings'); page.wait_for_timeout(500)
    rows = page.evaluate("[...document.querySelectorAll('#v-settings .blk-row')].filter((r) => r.getClientRects().length).map((r) => r.dataset.tone)")
    check('More: groups take turns', 'a' in rows and 'b' in rows, rows)
    check('no sideways scroll on a phone', page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
with browse() as pw:
    session_ok(pw, be, new_look if LOOK2 else run, width=390, clock=SAT)
    check('nothing left the machine', not EXTERNAL, EXTERNAL[:3])
done()
