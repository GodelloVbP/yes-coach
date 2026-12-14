"""Blocks: every function or option on a page sits in a block, and neighbouring blocks take turns between two tints."""
from harness import *

SAT = datetime.datetime(2026, 11, 7, 10, 0)
TONES = """() => [...document.querySelectorAll('.view:not([hidden]) .blk')].filter((b) => b.getClientRects().length)
  .map((b) => ({ id: b.id || b.className, tone: b.dataset.tone, bg: getComputedStyle(b).backgroundColor }))"""

def alternate(page, name, need=2):
    # tints are assigned after layout: poll until the tint of every drawn block is set and two reads in a row agree
    last = [None]
    def stable():
        t = page.evaluate(TONES)
        ok = len(t) >= need and all(b['tone'] for b in t) and t == last[0]
        last[0] = t
        return ok
    until(stable, 10)
    t = page.evaluate(TONES)
    check(name + ': has blocks', len(t) >= need, t)
    check(name + ': neighbours never share a tint', all(a['tone'] != b['tone'] for a, b in zip(t, t[1:])), t)
    check(name + ': the tints differ on screen', all(a['bg'] != b['bg'] for a, b in zip(t, t[1:])), t)
    return t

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
    page.click('#tab-settings')
    ROWS = "() => [...document.querySelectorAll('#v-settings .blk-row')].filter((r) => r.getClientRects().length).map((r) => r.dataset.tone)"
    until(lambda: (lambda r: 'a' in r and 'b' in r)(page.evaluate(ROWS)), 10)
    rows = page.evaluate("[...document.querySelectorAll('#v-settings .blk-row')].filter((r) => r.getClientRects().length).map((r) => r.dataset.tone)")
    check('More: groups take turns', 'a' in rows and 'b' in rows, rows)
    check('no sideways scroll on a phone', page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
with browse() as pw:
    session_ok(pw, be, run, width=390, clock=SAT)
    check('nothing left the machine', not EXTERNAL, EXTERNAL[:3])
done()
