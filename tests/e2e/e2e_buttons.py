"""One colour language for buttons: orange with blue letters goes on, blue with white letters goes back, white with blue letters does anything
else. Checked on the screens people use (not disabled ones). The orange ones stand on a hard shadow and slide into it when pressed; a ticked
set has the shadow too. The rest bar's text sits in the middle of the bar."""
import harness
from harness import *

harness.MOTION = True  # this file is about what moves

def seed(be):
    seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], 'rotation': ['a']})
    for k, nm in (('bench', 'Bench press'), ('row', 'Row')): seed_exercise(be, k, nm)
    seed_template(be, 'a', 'Upper A', [item(k, i, 3, '10', '2026-01-01', 60) for i, k in enumerate(('bench', 'row'))], kind='Other', focus='', weekday=WEEKDAY)

AUDIT = """() => {
  const rgb = (c) => { const e = document.createElement('i'); e.style.color = c; document.body.append(e); const v = getComputedStyle(e).color; e.remove(); return v; };
  const root = getComputedStyle(document.documentElement);
  const v = (n) => rgb(root.getPropertyValue(n).trim());
  const ok = { bg: [v('--pop'), v('--paper'), v('--ink')], fg: [v('--on-pop'), v('--ink'), v('--bg')] };
  const bad = [];
  document.querySelectorAll('.skew, .pk-go').forEach((b) => {
    if (!b.getClientRects().length || b.disabled || b.hasAttribute('disabled')) return;
    if (b.closest('[hidden]')) return;
    const c = getComputedStyle(b);
    const pair = (c.backgroundColor === ok.bg[0] && c.color === ok.fg[0]) || (c.backgroundColor === ok.bg[1] && c.color === ok.fg[1]) || (b.classList.contains('back') && c.backgroundColor === ok.bg[2] && c.color === ok.fg[2]);
    if (!pair) bad.push((b.id || b.className) + ' "' + b.textContent.trim().slice(0, 24) + '" ' + c.backgroundColor + ' / ' + c.color);
  });
  return bad;
}"""

with browse() as pw:
    be = Backend(); seed(be)
    def sc(page):
        on_train(page); page.wait_for_timeout(300)
        check('Train: every button is orange, blue or white', not page.evaluate(AUDIT), page.evaluate(AUDIT))
        sh = lambda sel: page.eval_on_selector(sel, 'e => getComputedStyle(e).boxShadow')
        ink = page.evaluate("() => { const e = document.createElement('i'); e.style.color = 'var(--sh)'; document.querySelector('#btn-start').append(e); const c = getComputedStyle(e).color; e.remove(); return c; }")
        check('the orange Start stands on a hard blue shadow', sh('#btn-start') == ink + ' 4px 4px 0px 0px', sh('#btn-start'))
        white = page.locator('.skew:not(.pop):visible').first
        check('a white button has no shadow', white.evaluate('e => getComputedStyle(e).boxShadow') == 'none', white.evaluate('e => getComputedStyle(e).boxShadow'))
        box = page.locator('#btn-start').bounding_box()
        page.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); page.mouse.down(); page.wait_for_timeout(250)
        pressed = (sh('#btn-start'), page.eval_on_selector('#btn-start', 'e => getComputedStyle(e).transform'))
        page.mouse.move(5, 5); page.mouse.up(); page.wait_for_timeout(400)
        check('pressed, it slides into its shadow', pressed[0].endswith(' 0px 0px 0px 0px') and pressed[1].rstrip(')').split(',')[-1].strip() == '4', pressed)
        page.click('#btn-start'); page.wait_for_selector('#f-bench_1-load', state='visible'); page.wait_for_timeout(400)
        check('workout: every button is orange or white', not page.evaluate(AUDIT), page.evaluate(AUDIT))
        # rest bar: tick a set
        page.fill('#f-bench_1-reps', '10'); tick(page, 'bench_1'); page.wait_for_selector('#restbar', state='visible'); page.wait_for_timeout(500)
        bad = page.evaluate(AUDIT)
        if LOOK2: bad = [b for b in bad if not (b.startswith('rest-') and b.endswith('rgba(0, 0, 0, 0) / rgb(255, 255, 255)'))]  # on the dark bar: white letters, only Skip rest is orange
        check('rest bar: every button is in the colours of the bar', not bad, bad)
        g = page.evaluate("""() => { const b = document.querySelector('#restbar').getBoundingClientRect(); const bar = { top: b.top, mid: b.top + (b.height - parseFloat(getComputedStyle(document.querySelector('#restbar')).paddingBottom || 0)) / 2 };
          const c = (sel) => { const r = document.querySelector(sel).getBoundingClientRect(); return r.top + r.height / 2; }; const t = document.querySelector('#rest-t').getBoundingClientRect(), l = document.querySelector('#rest-lab').getBoundingClientRect();
          return { mid: bar.mid, t: c('#rest-t'), lab: c('#rest-lab'), btn: c('#rest-add'), block: (t.top + l.bottom) / 2, under: l.top >= t.bottom - 1 }; }""")
        check('rest bar: the time with its label under it sits in the middle', abs(g['block'] - g['mid']) <= 3, g)
        check('rest bar: the label is under the time', g['under'], g)
        check('rest bar: and the buttons', abs(g['btn'] - g['mid']) <= 3, g)
        # picker
        page.get_by_role('button', name='+ Add exercise').first.click(); page.wait_for_timeout(500)
        check('picker: Add is orange, the rest white', not page.evaluate(AUDIT), page.evaluate(AUDIT))
        page.keyboard.press('Escape')
        # finish question
        page.locator(".sess-foot .fin-row .skew:visible, #focus-finish:visible").first.click(); page.wait_for_selector('.fin-ask')
        r = page.evaluate("""() => { const q = (s) => getComputedStyle(document.querySelector(s)); const rgb = (c) => { const e = document.createElement('i'); e.style.color = c; document.body.append(e); const v = getComputedStyle(e).color; e.remove(); return v; };
          const root = getComputedStyle(document.documentElement); return { go: q('#finish-go').backgroundColor, keep: q('.fin-ask .confirm-keep').backgroundColor, pop: rgb(root.getPropertyValue('--pop').trim()), paper: rgb(root.getPropertyValue('--paper').trim()) }; }""")
        check('Finish question: Yes is orange', r['go'] == r['pop'], r)
        check('Finish question: Keep going is white', r['keep'] == r['paper'], r)
        check('Finish question: every button is orange or white', not page.evaluate(AUDIT), page.evaluate(AUDIT))
    session_ok(pw, be, sc, width=390)

    be = Backend(); seed(be)
    def sc2(page):
        on_train(page)
        for tab in ('#tab-plan', '#tab-food', '#tab-progress', '#tab-settings'):
            if page.locator(tab).count():
                page.click(tab); page.wait_for_timeout(500)
                check('%s: every button is orange, blue or white' % tab, not page.evaluate(AUDIT), page.evaluate(AUDIT))
    session_ok(pw, be, sc2, 'tabs', width=390)
done()
