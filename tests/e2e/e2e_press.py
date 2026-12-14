"""Pressing a button gives feedback at once: a tint and a small press on the skewed buttons (Add exercise, + Set, Next exercise, Add in the
picker); the tint goes again after the press."""
from harness import *

def seed(be):
    seed_root(be)
    for k, nm in (('a', 'Bench press'), ('b', 'Row')): seed_exercise(be, k, nm)
    seed_template(be, 'a', 'Upper A', [item(k, i, 2, '10', '2026-01-01', 60) for i, k in enumerate('ab')], kind='Other', focus='', weekday=WEEKDAY)

# tx, ty are the translation in the element's own frame, before its skew. The press rule is skewX(-14deg) translate(4px, 4px), so the
# matrix's e, f hold the screen offset after the skew (4 + 4·tan(-14°) = 3.00 px in x, 4 px in y). The box-shadow is drawn in that same
# skewed frame, so the 4px slide is the one that matters; undo the skew with the inverse of the linear part to read it.
LOOK = """(el) => { const c = getComputedStyle(el); const m = c.transform.match(/matrix\\(([^)]+)\\)/); const v = m ? m[1].split(',').map(Number) : [1, 0, 0, 1, 0, 0]; const [a, b, k, d, e, f] = v; const det = a * d - b * k; return { shadow: c.boxShadow, d: d, tx: (d * e - k * f) / det, ty: (a * f - b * e) / det }; }"""

# Resolves once the element's CSS transitions have run to their end. A transition has a finite length, so this waits for the real end state
# rather than a guessed delay; it looks again because a transition that was replaced mid-way (press, then release) is cancelled and a new one starts.
# Looping animations are not transitions and are left alone. The deadline only stops a transition that keeps being restarted from hanging the test;
# the checks after it then report whatever state was reached.
SETTLE = """async (el) => { const end = performance.now() + 3000; while (performance.now() < end) { const tr = el.getAnimations().filter((a) => a instanceof CSSTransition && Number.isFinite(a.effect.getComputedTiming().endTime)); if (!tr.length) return; await Promise.allSettled(tr.map((a) => a.finished)); } }"""

def pressed(page, loc, name, pop=False):
    """pop: an orange button on a hard shadow (see e2e_buttons): at rest it stands on the 4px shadow, pressed it slides 4px into it instead of shrinking.
    Both looks are read once their transition has finished: sampled mid-way the shadow is -0.097px, not 0, and the slide 4.097px, not 4."""
    el = loc.first; el.scroll_into_view_if_needed(); b = el.bounding_box()
    page.mouse.move(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2); page.mouse.down(); page.wait_for_timeout(60)  # the press handler has run; the transition it started is under way
    el.evaluate(SETTLE)
    on = el.evaluate(LOOK)
    check('%s: tinted while pressed' % name, on['shadow'] != 'none', on)
    if pop:
        check('%s: slides into its shadow while pressed' % name, on['shadow'].endswith(' 0px 0px 0px 0px') and abs(on['tx'] - 4) < 0.5 and abs(on['ty'] - 4) < 0.5, on)
    else:
        check('%s: shrinks a little while pressed' % name, 0.9 < on['d'] < 0.99, on)
    page.mouse.move(2, 2); page.mouse.up(); page.wait_for_timeout(60)  # moved off the button: no click
    el.evaluate(SETTLE)
    off = el.evaluate(LOOK)
    if pop:
        check('%s: back to normal after' % name, off['shadow'].endswith(' 4px 4px 0px 0px') and abs(off['d'] - 1) < 0.01 and abs(off['tx']) < 0.5 and abs(off['ty']) < 0.5, off)
    else:
        check('%s: back to normal after' % name, off['shadow'] == 'none' and abs(off['d'] - 1) < 0.01, off)


def quick_tap(page, loc, name):
    """A tap that is over in a few milliseconds still shows: a ripple where the finger went (it survives a screen that is rebuilt or a button that
    hides), and the pressed look on a button that stays."""
    el = loc.first; el.scroll_into_view_if_needed(); b = el.bounding_box()
    page.mouse.move(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2); page.mouse.down(); page.mouse.up(); page.wait_for_timeout(60)
    check('%s: a quick tap shows a ripple' % name, page.locator('.press-ripple').count() >= 1)
    page.wait_for_timeout(600)
    check('%s: and it goes again' % name, page.locator('.press-ripple').count() == 0)

with browse() as pw:
    be = Backend(); seed(be)
    def sc(page):
        start_workout(page, 'a', settle=400)
        pressed(page, page.locator('.ex:visible .ex-actions .skew', has_text='+ Set'), '+ Set')
        pressed(page, page.get_by_role('button', name='+ Add exercise'), 'Add exercise')
        quick_tap(page, page.locator('.ex:visible .ex-actions .skew', has_text='+ Set'), '+ Set')
        quick_tap(page, page.get_by_role('button', name='Note about Bench press'), '✎ note icon')
        quick_tap(page, page.locator('#sb-more'), '⋯ menu'); page.keyboard.press('Escape')
        pressed(page, page.locator('.focusbar .skew.next'), 'Next exercise')
        page.get_by_role('button', name='+ Add exercise').first.click(); page.wait_for_timeout(400)
        pressed(page, page.locator('.pk-go').first, 'Add (picker)', pop=True)
    session_ok(pw, be, sc, width=390)
done()
