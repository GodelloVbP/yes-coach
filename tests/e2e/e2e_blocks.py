"""Colour means one thing: the workout. So Train has one coloured block, today, in the colour the workout has in Plan, and the other pages
have none."""
from harness import *

SAT = datetime.datetime(2026, 11, 7, 10, 0)
def run(page):
    for _ in range(3): wz_next(page); page.wait_for_timeout(150)
    until(lambda: page.is_visible('#wz-start')); page.click('#wz-start'); until(lambda: page.is_visible('#btn-start')); page.wait_for_timeout(300)
    solid = "() => [...document.querySelectorAll('.view:not([hidden]) .blk')].filter((b) => b.getClientRects().length && getComputedStyle(b).backgroundColor !== 'rgba(0, 0, 0, 0)').map((b) => [b.id, getComputedStyle(b).backgroundColor])"
    t = page.evaluate(solid); check('Train: one coloured block, today', [x[0] for x in t] == ['today-card'], t)
    on_week(page); bar = day_bar(page, '2026-11-07'); want = bar.evaluate('(b) => getComputedStyle(b).backgroundColor')
    check('and it has the colour of that workout in Plan', t[0][1] == want, (t, want))
    for tab in ('progress', 'food', 'settings'):
        page.click('#tab-' + tab); page.wait_for_timeout(300); check(tab + ': no coloured blocks', not page.evaluate(solid), page.evaluate(solid))
        check(tab + ': no sideways scroll on a phone', page.evaluate('document.documentElement.scrollWidth <= innerWidth'))

with browse() as pw:
    session_ok(pw, Backend(), run, width=390, clock=SAT)
    check('nothing left the machine', not EXTERNAL, EXTERNAL[:3])
done()
