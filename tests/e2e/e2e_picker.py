"""The exercise picker in a workout: the list ends above the bottom bar, so the last results are reachable, on a tall and a short phone."""
from harness import *

def seed(be):
    seed_root(be)
    for k, nm in (('a', 'Bench press'), ('b', 'Row'), ('c', 'Squat'), ('d', 'Curl')): seed_exercise(be, k, nm)
    seed_template(be, 'a', 'Upper A', [item(k, i, 3, '10', '2026-01-01', 60) for i, k in enumerate('abcd')], kind='Other', focus='', weekday=WEEKDAY)

GEOM = """() => { const l = document.querySelector('.pk-list'); const r = l.getBoundingClientRect(); const fb = document.querySelector('.focusbar'); const bar = fb && fb.getClientRects().length ? fb.getBoundingClientRect().top : innerHeight;
  const items = [...l.querySelectorAll('.pk-item')].filter((e) => e.offsetParent); const last = items[items.length - 1]; const lb = last ? last.getBoundingClientRect().bottom : 0;
  return { top: Math.round(r.top), bottom: Math.round(r.bottom), h: Math.round(r.height), bar: Math.round(bar), lastBottom: Math.round(lb), atEnd: l.scrollTop + l.clientHeight >= l.scrollHeight - 2 }; }"""

with browse() as pw:
    for w, h in ((390, 844), (360, 640)):
        be = Backend(); seed(be)
        def sc(page, w=w, h=h):
            page.set_viewport_size({'width': w, 'height': h})
            start_workout(page, 'a', 'text=Start Upper A', 500)
            page.get_by_role('button', name='+ Add exercise').first.click(); page.wait_for_timeout(500)
            g = page.evaluate(GEOM)
            check('%dx%d: the list ends above the bar' % (w, h), g['bottom'] <= g['bar'] + 1, g)
            check('%dx%d: the list has room (at least 200px)' % (w, h), g['h'] >= 200, g)
            page.fill('.pk-search', 'raise'); page.wait_for_timeout(400)
            page.evaluate("() => { const l = document.querySelector('.pk-list'); l.scrollTop = l.scrollHeight; }"); page.wait_for_timeout(200)
            g = page.evaluate(GEOM)
            check('%dx%d: scrolled to its end, the last result is above the bar' % (w, h), g['atEnd'] and g['lastBottom'] <= g['bar'] + 1, g)
            page.keyboard.press('Escape')
        errs = session(pw, be, ALICE, sc, width=w); check('no page errors %dx%d' % (w, h), not errs, errs)
done()
