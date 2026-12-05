"""Fuzz test: random but replayable use of the whole app, looking for crashes rather than for a particular behaviour.

Scenarios (each gets its own browser context and its own share of one seeded random generator, so a failure replays with the same seed):
  - a signed-out visitor on the front page, and the "Build my plan first" flow
  - a realistic signed-in account at 390 px and at 1280 px, in kg
  - the same account in lb, and in German

In each: every view and its sub-screens are visited, a workout is started, then a fixed budget of random actions runs (click a visible, enabled
button, link, chip, tab or toggle; type odd values into inputs; pick select options; press Escape/Enter/Tab; go back; scroll; reload).
Actions that leave the app for good (sign out, delete account, external links) are never taken; every dialog is dismissed.
After every action the page must have: no uncaught error, no console error, no CSP violation, no horizontal overflow, no visible
'undefined' / 'NaN' / 'null' / '[object Object]' / 'Infinity', and no request to a host the app should not talk to.
Problems are collected (with the action log tail and a screenshot) and the test fails at the end listing the distinct ones.

  YC_FUZZ_SEED=123      the seed (default 20260101); the seed and the action log are printed on failure
  YC_FUZZ_ACTIONS=70    random actions per scenario
  YC_FUZZ_VERBOSE=1     print the action logs even when nothing was found
  YC_FUZZ_SHOTS=dir     where screenshots go
"""
import datetime, json, os, random, re, sys, time
from playwright.sync_api import sync_playwright
import harness
from harness import *

# Known app bugs the fuzzer finds: reported, not counted as failures. Empty this list as the bugs get fixed.
# Each entry: id, regex tested against the problem signature ("kind | scenario-free view | message").
KNOWN = [
]

SEED = int(os.environ.get('YC_FUZZ_SEED', '20260101'))
ACTIONS = int(os.environ.get('YC_FUZZ_ACTIONS', '40'))
SHOTS = os.environ.get('YC_FUZZ_SHOTS', '/tmp/claude-0/s/031213261083/scratchpad/fuzz')
MAX_SECS = float(os.environ.get('YC_FUZZ_MAX_SECS', '22'))  # a guard per scenario, so that a slow machine still finishes
os.makedirs(SHOTS, exist_ok=True)

TODAY = datetime.date.today()
def D(n): return (TODAY - datetime.timedelta(days=n)).isoformat()
WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
ALLOWED_HOSTS = ('localhost', 'fonts.googleapis.com', 'fonts.gstatic.com', 'challenges.cloudflare.com', 'qazvzhhoalkyyasakphs.supabase.co', 'www.youtube-nocookie.com')
DENY = re.compile(r"sign.?out|log.?out|abmelden|ausloggen|déconnect|desconect|cerrar sesi|disconnetti|uitloggen|"
                  r"(delete|remove|erase|wipe|löschen|entfernen|supprimer|eliminar|elimina|verwijder)\w*\s.*(account|konto|compte|cuenta|everything|all my data|alle|alles|tout|todo|tutto)|"
                  r"delete.?my|reset.?all|\bm-delete\b|signout|logout|delacc", re.I)
VALUES = ['0', '1', '5', '8', '12', '60', '100', '-5', '-0', '99999999999', '1e9', '1e500', '2.5', '2,5', '7.25', '0.0001', '', ' ', 'abc', 'Hello', '😀💪🏋️', 'x' * 400,
          '<b>bold</b> & "quotes"', "it's", '٣', '1,000.5', '12.5.3', '80 kg', '30:00']

# ---------------------------------------------------------------- the seeded account
def seed(be, unit=None):
    settings = {'show_calories': True}
    if unit: settings['weight_unit'] = unit
    days = [WD[TODAY.weekday()], WD[(TODAY.weekday() + 2) % 7], WD[(TODAY.weekday() + 4) % 7], WD[(TODAY.weekday() + 5) % 7]]
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True, 'settings': settings,
        'profile': {'experience': 'some', 'session_length': 'medium', 'days_per_week': 4, 'where': 'gym'},
        'schedule': {'enabled': True, 'mode': 'rotation', 'days': days, 'per_week': 4, 'rotation': ['push', 'pull', 'legs', 'full']}}})
    exs = [('bench', 'Bench press', 'Chest', 'kg', {'load_basis': 'per_side'}), ('ohp', 'Overhead press', 'Shoulders', 'kg', {}), ('row', 'Barbell row', 'Back', 'kg', {}),
           ('lat', 'Lat machine', 'Back', 'stack', {}), ('legpress', 'Leg press', 'Legs', 'stack', {}), ('squat', 'Squat', 'Legs', 'kg', {}),
           ('dip', 'Assisted dip', 'Chest', 'assist', {}), ('pullup', 'Pull-up', 'Back', 'bw', {}), ('run', 'Easy run', 'Cardio', 'min', {}),
           ('curl', 'Dumbbell curl', 'Arms', 'kg', {'my_note': 'Elbows in. Slow down.'})]
    for k, nm, g, u, extra in exs:
        be.docs.append({'path': 'yc/exercises/' + k, 'data': dict({'name': nm, 'group': g, 'category': 'cardio' if u == 'min' else 'strength', 'unit': u, 'better': 'lower' if u == 'assist' else 'higher'}, **extra)})
    it = lambda ex, o, n, reps='8': {'ex': ex, 'order': o, 'sets': n, 'reps': reps, 'target': '', 'target_at': D(30), 'rest_s': 90, 'note': None}
    tpls = [('push', 'Push day', 'Push', 'Chest', [it('bench', 1, 3), it('ohp', 2, 3, '10'), it('dip', 3, 2)]),
            ('pull', 'Pull day', 'Pull', 'Back', [it('row', 1, 3), it('lat', 2, 3, '12'), it('pullup', 3, 2, '6'), it('curl', 4, 2, '12')]),
            ('legs', 'Leg day', 'Legs', 'Legs', [it('squat', 1, 3, '5'), it('legpress', 2, 3, '12')]),
            ('full', 'Full body', 'Other', '', [it('bench', 1, 2), it('row', 2, 2), it('squat', 3, 2), it('run', 4, 1, '20')])]
    for i, (k, nm, kind, focus, items) in enumerate(tpls):
        be.docs.append({'path': 'yc/templates/' + k, 'data': {'name': nm, 'order': i + 1, 'kind': kind, 'focus': focus, 'weekday': days[i], 'items': items}})
    rng = random.Random(7)
    for w in range(1, 5):
        for j, (k, nm, kind, focus, items) in enumerate(tpls[:3]):
            d = D(w * 7 - j * 2 - 1)
            sets = {}
            for e in items:
                ex = e['ex']; base = {'bench': 40, 'ohp': 30, 'dip': 25, 'row': 50, 'lat': 6, 'pullup': 0, 'curl': 12, 'squat': 70, 'legpress': 9}.get(ex, 20)
                for n in range(1, e['sets'] + 1):
                    sets['%s_%d' % (ex, n)] = {'ex': ex, 'n': n, 'order': n, 'kind': 'work', 'reps': 8 + rng.randint(0, 3), 'load': base + (4 - w) * 2.5 if ex != 'pullup' else None,
                                                'done': True, 'at': n, 'unit': 'kg:total'}
            be.docs.append({'path': 'yc/sessions/' + d, 'data': {'date': d, 'template': k, 'split': kind, 'label': nm, 'finished_at': 1, 'sets': sets}})
    for n in range(0, 30, 3): be.docs.append({'path': 'yc/body/' + D(n), 'data': {'kg': round(82 - n * 0.05, 1)}})
    for n in (0, 1, 2, 5):
        be.docs.append({'path': 'yc/food/' + D(n), 'data': {'date': D(n), 'entries': {
            'a': {'name': 'Oatmeal', 'kcal': 350, 'p': 12, 'c': 60, 'f': 7, 'at': 1}, 'b': {'name': 'Chicken and rice', 'kcal': 620, 'p': 45, 'c': 70, 'f': 14, 'at': 2, 'g': 350, 'u': 'g'}}}})
    be.docs.append({'path': 'yc/notes/%s_bench' % D(8), 'data': {'text': 'Right shoulder clicked on the last rep', 'about': 'bench', 'about_label': 'Bench press', 'date': D(8), 'at': D(8) + 'T10:00:00Z', 'status': 'new'}})
    be.docs.append({'path': 'yc/notes/%s_squat' % D(3), 'data': {'text': 'Felt strong today', 'about': 'squat', 'about_label': 'Squat', 'date': D(3), 'at': D(3) + 'T10:00:00Z', 'status': 'new'}})

# ---------------------------------------------------------------- in-page helpers
JS_CANDIDATES = """() => {
  const sel = 'a[href],button,[role=button],[role=tab],[role=switch],[role=checkbox],[role=menuitem],[role=option],summary,input[type=checkbox],input[type=radio],label,[onclick],[tabindex="0"],.chip,.fchip';
  const out = []; let i = 0;
  document.querySelectorAll('[data-fz]').forEach(e => e.removeAttribute('data-fz'));
  for (const el of document.querySelectorAll(sel)) {
    if (el.disabled || el.getAttribute('aria-disabled') === 'true' || el.closest('[hidden],[inert]')) continue;
    const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none' || cs.pointerEvents === 'none') continue;
    const a = el.closest('a[href]');
    const href = a ? (a.getAttribute('href') || '') : '';
    if (href && !href.startsWith('#')) continue;      // leaves the app: never taken
    if (a && a.target === '_blank') continue;
    el.setAttribute('data-fz', String(i));
    const text = ((el.innerText || el.value || '') + ' ' + (el.getAttribute('aria-label') || '') + ' ' + (el.title || '')).replace(/\\s+/g, ' ').trim();
    out.push({i: i++, tag: el.tagName.toLowerCase(), id: el.id || '', cls: String(el.className && el.className.baseVal === undefined ? el.className : '').slice(0, 40), text: text.slice(0, 50), type: el.type || ''});
  }
  return out;
}"""
JS_INPUTS = """() => {
  const out = []; let i = 0;
  document.querySelectorAll('[data-fi]').forEach(e => e.removeAttribute('data-fi'));
  for (const el of document.querySelectorAll('input:not([type=checkbox]):not([type=radio]):not([type=button]):not([type=submit]):not([type=file]):not([type=hidden]):not([type=range]):not([type=color]),textarea,select,[contenteditable=true]')) {
    if (el.disabled || el.readOnly || el.closest('[hidden],[inert]')) continue;
    const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none' || cs.pointerEvents === 'none') continue;
    el.setAttribute('data-fi', String(i));
    out.push({i: i++, tag: el.tagName.toLowerCase(), id: el.id || '', type: el.type || ''});
  }
  return out;
}"""
JS_POINT = """([attr, i]) => {   // scroll into view and return the centre if it is not covered by something else
  const el = document.querySelector('[' + attr + '="' + i + '"]'); if (!el) return null;
  el.scrollIntoView({block: 'center', inline: 'nearest'});
  const r = el.getBoundingClientRect(); const x = Math.min(innerWidth - 1, Math.max(0, r.left + r.width / 2)), y = Math.min(innerHeight - 1, Math.max(0, r.top + r.height / 2));
  if (r.width < 2 || r.height < 2) return null;
  const hit = document.elementFromPoint(x, y); if (!hit) return null;
  if (!(el === hit || el.contains(hit) || hit.contains(el) || (el.control && el.control === hit))) return null;
  return [x, y];
}"""
JS_CHECK = """() => {
  const out = {sw: document.documentElement.scrollWidth, iw: window.innerWidth, bad: [], wide: '', view: '', url: location.href};
  const v = document.querySelector('.view:not([hidden])'); out.view = v ? v.id : 'none';
  const t = document.body.innerText || '';
  const re = /\\b(undefined|NaN|null|Infinity)\\b|\\[object Object\\]/g; let m;
  while ((m = re.exec(t)) && out.bad.length < 3) out.bad.push(t.slice(Math.max(0, m.index - 30), m.index + m[0].length + 20).replace(/\\s+/g, ' '));
  for (const el of document.querySelectorAll('input,textarea,select')) {
    if (el.type === 'password' || el.closest('[hidden]') || !el.offsetParent) continue;
    if (/\\b(undefined|NaN|Infinity)\\b|\\[object Object\\]/.test(el.value || '') && !el.dataset.fzTyped) out.bad.push('input#' + el.id + ' value ' + el.value.slice(0, 40));
  }
  if (out.sw > out.iw + 1) {
    for (const el of document.querySelectorAll('body *')) { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
      if (r.width && r.right > out.iw + 1 && cs.position !== 'fixed' && cs.visibility !== 'hidden' && el.offsetParent) { out.wide = el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + '.' + String(el.className && el.className.baseVal === undefined ? el.className : '').split(' ')[0] + ' right=' + Math.round(r.right); break; } }
  }
  return out;
}"""

class Fuzz:
    def __init__(self, page, rng, name, problems, ext):
        self.page, self.rng, self.name, self.problems, self.ext = page, rng, name, problems, ext
        self.log, self.events, self.nact, self.ext_seen = [], [], 0, len(ext)
        self.t0 = time.time()
        page.on('pageerror', lambda e: self.events.append(('pageerror', str(e)[:300])) if 'Access is denied for this document' not in str(e) else None)  # the test's own start-up scripts running in about:blank
        page.on('console', self.on_console)
        page.on('popup', lambda p: (self.log.append('  (popup closed)'), p.close()))

    def on_console(self, m):
        t = m.text
        if 'Content Security Policy' in t: self.events.append(('csp', t[:300]))
        elif m.type == 'error':
            if 'WebSocket connection' in t and 'supabase.co' in t: return  # Realtime is not part of the fake backend
            url = (m.location or {}).get('url', '') if hasattr(m, 'location') else ''
            if 'Failed to load resource' in t and not url.startswith('http://localhost'): return  # a stand-in answer or a blocked outside host: not the app's doing
            if 'Failed to load resource' in t and ('/rest/v1/' in url or '/auth/v1/' in url or '/functions/v1/' in url): return
            self.events.append(('console', t[:300]))

    def say(self, s):
        self.log.append(s)

    def problem(self, kind, view, msg):
        sig = '%s | %s | %s' % (kind, view, re.sub(r'\d+', 'N', msg)[:110])
        for p in self.problems:
            if p['sig'] == sig: p['n'] += 1; return
        shot = os.path.join(SHOTS, '%s-%d-%s.png' % (self.name, len(self.problems), kind))
        try: self.page.screenshot(path=shot)
        except Exception: shot = '(no screenshot)'
        self.problems.append({'sig': sig, 'kind': kind, 'view': view, 'msg': msg, 'scenario': self.name, 'n': 1, 'shot': shot, 'tail': self.log[-14:], 'action': self.nact})

    def inspect(self):
        """After an action: drain what the page reported and look at it."""
        try: r = self.page.evaluate(JS_CHECK)
        except Exception as e:
            if self.page.is_closed(): raise
            return  # the page is navigating
        view = r['view']
        for kind, msg in self.events: self.problem(kind, view, msg)
        self.events = []
        if r['sw'] > r['iw'] + 1:
            # a view sliding in is briefly wider: only a width that stays counts
            self.page.wait_for_timeout(600)
            try: r2 = self.page.evaluate(JS_CHECK)
            except Exception: r2 = r
            if r2['sw'] > r2['iw'] + 1: self.problem('overflow', r2['view'], 'scrollWidth %d > %d (%s)' % (r2['sw'], r2['iw'], r2['wide']))
        for b in r['bad']: self.problem('text', view, b)
        while self.ext_seen < len(self.ext):
            u = self.ext[self.ext_seen]; self.ext_seen += 1
            if not any(h in u for h in ALLOWED_HOSTS): self.problem('host', view, u[:120])
        if not r['url'].startswith(BASE.split('#')[0]):
            self.problem('left', view, 'the page left the app: ' + r['url'][:100])
            self.recover()

    def recover(self):
        self.say('  (recover: reload app)')
        try:
            self.page.goto(BASE + '#home'); self.page.wait_for_selector('#v-home, #v-train', state='visible', timeout=8000)
            if self.page.is_visible('#hm-train'): self.page.click('#hm-train', timeout=1500)
        except Exception: pass

    def prep(self):
        try: self.page.evaluate("() => { window.open = () => null; }")
        except Exception: pass

    def settle(self, ms=120):
        self.page.wait_for_timeout(ms)

    # ---- single actions
    def click_at(self, attr, i):
        pt = self.page.evaluate(JS_POINT, [attr, i])
        if not pt: return False
        self.page.mouse.click(pt[0], pt[1]); return True

    def do_click(self, want=None):
        self.prep()
        cands = self.page.evaluate(JS_CANDIDATES)
        cands = [c for c in cands if not DENY.search('%s %s %s' % (c['id'], c['cls'], c['text']))]
        if want: cands = [c for c in cands if want(c)]
        if not cands: return False
        c = self.rng.choice(cands)
        self.say('click %s%s "%s"%s' % (c['tag'], '#' + c['id'] if c['id'] else '', c['text'], ' [%s]' % c['type'] if c['type'] else ''))
        self.click_at('data-fz', c['i']); return True

    def do_fill(self):
        self.prep()
        ins = self.page.evaluate(JS_INPUTS)
        if not ins: return False
        c = self.rng.choice(ins)
        if c['tag'] == 'select':
            pt = self.page.evaluate(JS_POINT, ['data-fi', c['i']])
            if not pt: return False
            n = self.page.evaluate("i => document.querySelector('[data-fi=\"' + i + '\"]').options.length", str(c['i']))
            k = self.rng.randrange(max(1, n)); self.say('select #%s option %d/%d' % (c['id'], k, n))
            try: self.page.locator('[data-fi="%d"]' % c['i']).select_option(index=k, timeout=1000)
            except Exception: pass
            return True
        pt = self.page.evaluate(JS_POINT, ['data-fi', c['i']])
        if not pt: return False
        v = self.rng.choice(VALUES)
        self.say('type %r into %s#%s [%s]' % (v[:30] + ('…' if len(v) > 30 else ''), c['tag'], c['id'], c['type']))
        self.page.mouse.click(pt[0], pt[1])
        self.page.keyboard.press('Control+a')
        self.page.keyboard.press('Delete')
        if v:
            if len(v) > 12 or any(ord(ch) > 127 for ch in v): self.page.keyboard.insert_text(v)
            else: self.page.keyboard.type(v)
        r = self.rng.random()
        if r < .35: self.page.keyboard.press('Tab'); self.say('  press Tab')
        elif r < .5: self.page.keyboard.press('Enter'); self.say('  press Enter')
        return True

    def do_tab(self):
        tabs = [t for t in ('train', 'plan', 'progress', 'food', 'feedback', 'settings', 'exercises') if self.page.is_visible('#tab-' + t)]
        if not tabs: return False
        t = self.rng.choice(tabs); self.say('tab ' + t); self.page.click('#tab-' + t, timeout=1500); return True

    def do_key(self):
        k = self.rng.choice(['Escape', 'Escape', 'Enter', 'Tab', 'Shift+Tab', 'ArrowDown', 'Space'])
        self.say('key ' + k); self.page.keyboard.press(k); return True

    def do_back(self):
        if self.page.is_visible('#sb-back'): self.say('click #sb-back'); self.page.click('#sb-back', timeout=1500)
        else:
            self.say('history back'); self.page.go_back(timeout=3000)
            if self.page.url == 'about:blank': self.say('  (was the first entry: forward again)'); self.page.go_forward(timeout=3000)  # the start of the history is not the app's doing
        return True

    def do_scroll(self):
        y = self.rng.choice([0, 400, 1200, 5000]); self.say('scroll to %d' % y); self.page.evaluate('y => window.scrollTo(0, y)', y); return True

    def do_reload(self):
        if not settled(self.page, 6): return False
        self.say('reload'); self.page.reload(); self.page.wait_for_selector('#v-home, #v-train, #tab-train', state='attached', timeout=8000)
        return True

    def step(self, weights):
        kind = self.rng.choices(['click', 'fill', 'tab', 'key', 'back', 'scroll', 'reload'], weights)[0]
        self.nact += 1
        try:
            ok = getattr(self, 'do_' + kind)()
            if not ok: self.say('(%s: nothing to do)' % kind)
        except Exception as e:
            if self.page.is_closed(): raise
            self.say('  (action failed: %s)' % str(e).split('\n')[0][:80])  # an element that went away mid-click, a navigation: not a bug
        self.settle()
        self.inspect()

    def run(self, n, weights=(60, 22, 6, 5, 3, 3, 1)):
        for _ in range(n):
            if time.time() - self.t0 > MAX_SECS: self.say('(time guard: stopped after %d actions)' % self.nact); break
            if self.page.is_closed(): break
            self.step(weights)

    # ---- the walk through every view
    def visit_views(self):
        for t in ('train', 'plan', 'progress', 'food', 'feedback', 'settings', 'exercises'):
            if not self.page.is_visible('#tab-' + t): continue
            self.say('visit ' + t)
            try: self.page.click('#tab-' + t, timeout=1500); self.settle(250)
            except Exception: continue
            self.inspect()
            for _ in range(2):  # a few sub-screens of this view, then back
                self.nact += 1
                try:
                    self.do_click(lambda c: c['tag'] in ('button', 'a', 'summary') and not c['id'].startswith('tab-'))
                except Exception as e:
                    if self.page.is_closed(): raise
                    self.say('  (action failed: %s)' % str(e).split('\n')[0][:80])
                self.settle(); self.inspect()
                try:
                    if self.page.is_visible('#sb-back'): self.page.click('#sb-back', timeout=1500)
                    else: self.page.keyboard.press('Escape')
                    self.settle(); self.inspect()
                    if not self.page.is_visible('#tab-' + t) or self.page.get_attribute('#tab-' + t, 'aria-current') != 'page': self.page.click('#tab-' + t, timeout=1500)
                except Exception: pass

    def start_workout(self):
        try:
            self.page.click('#tab-train', timeout=1500)
            self.say('start workout')
            until(lambda: self.page.is_visible('#btn-start') or self.page.is_visible('#resume-btn') or self.page.is_visible('.set'), 5)
            for b in ('#btn-start', '#resume-btn'):
                if self.page.is_visible(b): self.page.click(b, timeout=1500); break
            until(lambda: self.page.is_visible('.set'), 5)
        except Exception as e: self.say('  (start failed: %s)' % str(e).split('\n')[0][:80])
        self.settle(); self.inspect()

def finish(fz):
    """Tick a few sets, then finish the workout through whatever the app offers (a confirm is dismissed by the harness, so click the dialog's own buttons)."""
    fz.say('tick sets and finish')
    try:
        if fz.page.is_visible('#tab-train'): fz.page.click('#tab-train', timeout=1500)
        for _ in range(5): fz.do_click(lambda c: 'set-tick' in c['cls']); fz.settle(); fz.inspect()
        if fz.rng.random() < .6: fz.do_click(lambda c: c['id'] == 'toast-undo'); fz.settle(); fz.inspect()  # Undo, when a toast offers it
        fz.do_click(lambda c: c['id'] == 'sb-more'); fz.settle(); fz.inspect()
        for _ in range(3):
            if not fz.do_click(lambda c: c['id'] in ('m-finish', 'resume-fin') or re.search(r'^(finish|done|yes|save|ja|beenden|abschließen)', c['text'], re.I)): break
            fz.settle(250); fz.inspect()
    except Exception as e:
        if fz.page.is_closed(): raise
        fz.say('  (finish failed: %s)' % str(e).split('\n')[0][:80])

def fuzz_page(page, name, problems, ext, rng, entry=None):
    page.wait_for_selector('#v-home', state='visible', timeout=10000)
    fz = Fuzz(page, rng, name, problems, ext)
    fz.prep(); fz.settle(200); fz.inspect()
    if entry: entry(fz)
    fz.visit_views()
    fz.start_workout()
    fz.run(ACTIONS // 2)
    finish(fz)
    fz.run(ACTIONS - ACTIONS // 2)
    # leave a record for the final report
    ALL_LOGS[name] = fz.log
    print('  scenario %s: %d actions in %.0fs' % (name, fz.nact, time.time() - fz.t0))
    return fz

ALL_LOGS = {}
PROBLEMS = []
STUB = "window.turnstile = { render(b, o) { window.__o = o; setTimeout(() => o.callback('TOKEN'), 30); return 7; }, reset() { setTimeout(() => window.__o.callback('TOKEN'), 30); } };"
HD = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*'}

def signed_out(pw, name, width, rng, entry):
    """A visitor with no account: auth and data requests get a plain answer, outside hosts are recorded."""
    ext = []
    ctx = harness._browser(pw).new_context(viewport={'width': width, 'height': 900})  # the CSP stays on
    ctx.add_init_script("if (!sessionStorage.getItem('li')) { localStorage.setItem('yc-lang', 'en'); sessionStorage.setItem('li', '1'); }")
    ctx.add_init_script("try { ServiceWorkerContainer.prototype.register = () => Promise.reject(new Error('no service worker in this test')); } catch (e) {}")
    def supa(route):
        r = route.request
        if r.method == 'OPTIONS': return route.fulfill(status=204, headers=HD)
        u = r.url.replace(SUPA, '')
        if u.startswith('/rest/v1/rpc/user_count'): return route.fulfill(status=200, content_type='application/json', body='1', headers=HD)
        if u.startswith('/auth/v1/'): return route.fulfill(status=400, content_type='application/json', body=json.dumps({'code': 400, 'msg': 'Invalid login credentials'}), headers=HD)
        return route.fulfill(status=200, content_type='application/json', body='[]', headers=HD)
    def other(route):
        u = route.request.url
        if u.startswith('http://localhost'): return route.continue_()
        ext.append(u)
        if 'challenges.cloudflare.com' in u: return route.fulfill(status=200, content_type='application/javascript', body=STUB)
        if 'fonts.googleapis.com' in u: return route.fulfill(status=200, content_type='text/css', body='')
        if 'fonts.gstatic.com' in u: return route.fulfill(status=200, content_type='font/woff2', body='')
        return route.abort()
    ctx.route('**/*', other)
    ctx.route(SUPA + '/**', supa)
    page = ctx.new_page(); PAGE['p'] = page
    fz = None
    try:
        page.goto(BASE); page.wait_for_selector('#v-home', state='visible', timeout=8000)
        fz = Fuzz(page, rng, name, PROBLEMS, ext)
        fz.prep(); fz.settle(300); fz.inspect()
        if entry: entry(fz)
        fz.run(ACTIONS)
        ALL_LOGS[name] = fz.log
        print('  scenario %s: %d actions in %.0fs' % (name, fz.nact, time.time() - fz.t0))
    finally:
        ctx.close()

def build_plan_first(fz):
    fz.say('open Build my plan first')
    try:
        fz.page.click('#hm-trial', timeout=3000); until(lambda: fz.page.is_visible('#wz-qh'), 5)
    except Exception as e: fz.say('  (could not open: %s)' % str(e).split('\n')[0][:80])
    fz.settle(); fz.inspect()

def entry_signedin(fz):
    # the seeded account opens on Home: go to Train like a person does
    try:
        if fz.page.is_visible('#hm-train'): fz.page.click('#hm-train', timeout=1500)
    except Exception: pass

server = serve()
t_start = time.time()
try:
    with sync_playwright() as pw:
        base_rng = random.Random(SEED)
        seeds = [base_rng.randrange(1 << 30) for _ in range(8)]
        print('fuzz seed', SEED, 'actions per scenario', ACTIONS)

        signed_out(pw, 'front-page-390', 390, random.Random(seeds[0]), None)
        signed_out(pw, 'build-plan-first-390', 390, random.Random(seeds[2]), build_plan_first)

        for idx, (name, width, unit, lang) in enumerate([('kg-390', 390, None, 'en'), ('kg-1280', 1280, None, 'en'), ('lb-390', 390, 'lb', 'en'), ('de-390-lb', 390, 'lb', 'de')]):
            be = Backend(); seed(be, unit)
            harness.EXTERNAL.clear()
            rng = random.Random(seeds[3 + idx])
            def scn(page, name=name, rng=rng):
                fuzz_page(page, name, PROBLEMS, harness.EXTERNAL, rng, entry_signedin)
            errs = session(pw, be, ALICE, scn, width=width, csp=True, lang=lang, home=True)
            for e in errs:
                if 'Access is denied for this document' in e: continue
                sig = ('csp | boot | ' if e.startswith('CSP') else 'pageerror | boot | ') + re.sub(r'\d+', 'N', e)[:110]
                if not any(p['sig'] == sig for p in PROBLEMS): PROBLEMS.append({'sig': sig, 'kind': 'boot', 'view': '?', 'msg': e[:300], 'scenario': name, 'n': 1, 'shot': '', 'tail': [], 'action': 0})
finally:
    server.terminate()

# ---------------------------------------------------------------- the report
known, new = [], []
for p in PROBLEMS:
    hit = next((k for k in KNOWN if re.search(k[1], p['sig'])), None)
    (known if hit else new).append((p, hit))
print('fuzz: %d distinct problems (%d known, %d new) in %.0fs, seed %d' % (len(PROBLEMS), len(known), len(new), time.time() - t_start, SEED))
for p, hit in known: print('KNOWN %s: [%s] %s (x%d)' % (hit[0], p['scenario'], p['sig'], p['n']))
for p, _ in new:
    print('PROBLEM [%s] after action %d (x%d): %s\n    detail: %s\n    screenshot: %s' % (p['scenario'], p['action'], p['n'], p['sig'], p['msg'][:300], p['shot']))
    for l in p['tail']: print('      ', l)
if new:
    print('replay: YC_FUZZ_SEED=%d YC_FUZZ_ACTIONS=%d python3 tests/e2e/e2e_fuzz.py' % (SEED, ACTIONS))
    for name, lg in ALL_LOGS.items(): print('ACTION LOG %s (seed %d):\n  ' % (name, SEED) + '\n  '.join(lg[-60:]))
if os.environ.get('YC_FUZZ_VERBOSE') and not new:
    for name, lg in ALL_LOGS.items(): print('ACTION LOG %s (seed %d):\n  ' % (name, SEED) + '\n  '.join(lg))
check('fuzz: no new problems (seed %d)' % SEED, not new, '%d new' % len(new))
done()
