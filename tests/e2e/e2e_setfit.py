"""The numbers in a set row are never cut off: weights like 15,8 pin or 102,5 kg fit next to the RIR column on a small phone."""
from harness import *

OLD = days_ago(3)

def seed(be, unit, load, rir):
    seed_root(be, settings={'show_rir': rir})
    seed_exercise(be, 'fp', 'Face pull', 'Shoulders', unit)
    seed_template(be, 'a', 'Upper A', [item('fp', 1, 3, '15', target_at='2026-01-01', rest_s=60)], kind='Other', focus='', weekday=WEEKDAY)
    seed_session(be, OLD, {'fp_%d' % i: work_set('fp', i, 15, load) for i in (1, 2, 3)}, 'a')

with browse() as pw:
    for width in (360, 390):
        for unit, load in (('stack', 15.8), ('kg', 102.5), ('stack', 113)):
            for rir in (True, False):
                be = Backend(); seed(be, unit, load, rir)
                def sc(page, width=width, unit=unit, load=load, rir=rir):
                    start_workout(page, 'fp', 'text=Start Upper A', settle=400)
                    page.fill('#f-fp_1-load', str(load)); page.wait_for_timeout(200)  # typed: the edited dot shows
                    r = page.evaluate("""() => ['#f-fp_1-reps', '#f-fp_1-load', '#f-fp_2-load'].map((s) => { const i = document.querySelector(s); return [s, i.scrollWidth > i.clientWidth + 1]; })""")
                    check('%dpx, %s %s, RIR %s: nothing cut off' % (width, unit, load, 'on' if rir else 'off'), not any(c for _, c in r), r)
                    if rir:
                        dot = page.evaluate("""() => { const f = document.querySelector('#f-fp_1-load').parentElement; const d = getComputedStyle(f.querySelector('small'), '::after'); return d.position; }""")
                        check('%dpx, %s: the edited dot takes no width' % (width, load), dot == 'absolute', dot)
                session_ok(pw, be, sc, width=width)
done()
