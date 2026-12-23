"""The numbers in a set row are never cut off: weights like 15,8 pin or 102,5 kg fit next to the RIR column on a small phone."""
from harness import *

LOADS = (('fp', 'stack', 15.8), ('bench', 'kg', 102.5), ('row', 'stack', 113))
CUT = """(ex) => ['1-reps', '1-load', '2-load'].map((s) => { const i = document.querySelector('#f-' + ex + '_' + s); return [i.id, i.clientWidth, i.scrollWidth > i.clientWidth + 1]; })"""
DOT = """(ex) => getComputedStyle(document.querySelector('#f-' + ex + '_1-load').parentElement.querySelector('small'), '::after').position"""

with browse() as pw:
    for rir in (True, False):
        be = Backend(); seed_root(be, settings={'show_rir': rir})
        for ex, unit, _ in LOADS: seed_exercise(be, ex, ex.title(), 'Shoulders', unit)
        seed_template(be, 'a', 'Upper A', [item(ex, i, 3, '15', target_at='2026-01-01', rest_s=60) for i, (ex, _, _) in enumerate(LOADS, 1)], kind='Other', focus='', weekday=WEEKDAY)
        seed_session(be, days_ago(3), {'%s_%d' % (ex, n): work_set(ex, n, 15, load) for ex, _, load in LOADS for n in (1, 2, 3)}, 'a')
        def sc(page, rir=rir):
            start_workout(page, 'fp', 'text=Start Upper A')
            for i, (ex, unit, load) in enumerate(LOADS):
                if i: page.locator('.fchip').nth(i).click(); page.wait_for_selector('#f-%s_1-load' % ex, state='visible')
                for width in (360, 390):
                    page.set_viewport_size({'width': width, 'height': 900})
                    page.fill('#f-%s_1-load' % ex, str(load)); page.wait_for_timeout(150)  # typed at this width: the size is worked out then, and the edited dot shows
                    r = page.evaluate(CUT, ex)
                    check('%dpx, %s %s, RIR %s: nothing cut off' % (width, unit, load, 'on' if rir else 'off'), all(w > 0 and not cut for _, w, cut in r), r)
                    if rir: check('%dpx, %s: the edited dot takes no width' % (width, load), page.evaluate(DOT, ex) == 'absolute', page.evaluate(DOT, ex))
        session_ok(pw, be, sc, 'RIR %s' % ('on' if rir else 'off'), width=360)
done()
