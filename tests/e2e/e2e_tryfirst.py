"""Build my plan first: a visitor with no account answers the first-run questions and sees the plan, all in the browser (no request to
Supabase, no captcha); the answers and the plan survive a reload; Change my answers rebuilds it. After sign-up (through the email link,
in the same browser) the new account gets that plan and no first-run questions; an account that has a plan keeps its own."""
import json
import harness
from harness import *

NEW, OLD = '22222222-2222-2222-2222-222222222222', '33333333-3333-3333-3333-333333333333'
MAIL = {NEW: 'new@example.com', OLD: 'old@example.com'}
STUB = "window.turnstile = { render(b, o) { window.__o = o; setTimeout(() => o.callback('TOKEN'), 30); return 7; }, reset() { setTimeout(() => window.__o.callback('TOKEN'), 30); } };"
HD = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*'}

def user(uid): return {'id': uid, 'aud': 'authenticated', 'role': 'authenticated', 'email': MAIL[uid], 'app_metadata': {}, 'user_metadata': {}, 'created_at': '2026-01-01T00:00:00Z'}

def visitor(pw, be, uid, lang='en', size=(390, 844), text=100):
    """A signed-out browser. Every request to the Supabase host is logged; auth answers for `uid` (sign-up sends a confirmation email).
    `text` is the root text size in percent, set on <html> before the page's own scripts run (as the large-text regression below needs)."""
    ctx = harness._browser(pw).new_context(viewport={'width': size[0], 'height': size[1]}, is_mobile=size[0] < 500, has_touch=size[0] < 500)  # the CSP stays on
    ctx.add_init_script("if (!sessionStorage.getItem('li')) { localStorage.setItem('yc-lang', %s); sessionStorage.setItem('li', '1'); }" % json.dumps(lang))
    if text != 100:
        ctx.add_init_script("""(() => { const set = () => { const d = document.documentElement; if (!d) return false; d.style.setProperty('font-size', '%d%%', 'important'); return true; };
          if (!set()) { const mo = new MutationObserver(() => { if (set()) mo.disconnect(); }); mo.observe(document, { childList: true }); } })();""" % text)
    ctx.add_init_script("try { ServiceWorkerContainer.prototype.register = () => Promise.reject(new Error('no service worker in this test')); } catch (e) {}")
    log = {'supa': [], 'cf': [], 'other': [], 'errors': []}
    def supa(route):
        r = route.request
        if r.method == 'OPTIONS': return route.fulfill(status=204, headers=HD)
        u = r.url.replace(SUPA, '')
        log['supa'].append((r.method, u.split('?')[0], r.post_data or ''))
        j = lambda o, c=200: route.fulfill(status=c, content_type='application/json', body=json.dumps(o), headers=HD)
        if u.startswith('/auth/v1/'):
            body = json.loads(r.post_data) if r.post_data else {}
            tok = (body.get('gotrue_meta_security') or {}).get('captcha_token')
            if u.startswith(('/auth/v1/signup', '/auth/v1/token?grant_type=password')) and tok != 'TOKEN': return j({'code': 400, 'msg': 'captcha verification process failed'}, 400)
            if u.startswith('/auth/v1/signup'): return j(dict(user(uid), email=body.get('email')))  # no session: the confirmation email is on its way
            if u.startswith('/auth/v1/token'): return j({'access_token': jwt(uid), 'token_type': 'bearer', 'expires_in': 3600, 'refresh_token': 'r', 'user': user(uid)})
            if u.startswith('/auth/v1/user'): return j(user(uid))
            return j({})
        return be.handle(route)
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://localhost') else (log['other'].append(r.request.url), r.abort()))
    ctx.route(SUPA + '/**', supa)
    ctx.route('https://challenges.cloudflare.com/**', lambda r: (log['cf'].append(r.request.url), r.fulfill(status=200, content_type='application/javascript', body=STUB)))
    page = ctx.new_page()
    page.on('pageerror', lambda e: log['errors'].append(str(e)))
    page.on('console', lambda m: log['errors'].append('CSP: ' + m.text) if 'Content Security Policy' in m.text else None)
    PAGE['p'] = page
    return ctx, page, log

def trial(page): return page.evaluate("JSON.parse(localStorage.getItem('yc-trial') || 'null')")
def data_calls(log, since=0): return [x for x in log['supa'][since:] if 'rpc/user_count' not in x[1]]
def days(page): return page.locator('#wiz .wz-day').count()
def template_paths(be): return sorted(d['path'] for d in docs_under(be, 'yc/templates/'))

def build(page, picks):
    """The three questions, each answered with a tap on an option (its position)."""
    for i, k in enumerate(picks):
        until(lambda: page.is_visible('#wiz .wz-opt'))
        check('question %d is shown' % (i + 1), page.is_visible('#wz-qh'))
        before = page.inner_text('#wz-qh')
        page.locator('#wiz .wz-opt').nth(k).click()
        # the answer is taken when the next question (a different heading) or the plan is on screen
        until(lambda: page.is_visible('#wz-keep') or (page.is_visible('#wz-qh') and page.inner_text('#wz-qh') != before))
    return until(lambda: page.is_visible('#wz-keep'), 5)

# Geometry of the plan preview's buttons at scroll 0 and at the end of the page: whole button on screen, nothing on top of it, nothing sticking out sideways.
FIT = r"""() => {
  const vw = innerWidth, vh = innerHeight, R = (e) => e.getBoundingClientRect();
  const ids = ['#wz-keep', '#wz-change', '#wz-home'], els = ids.map((s) => document.querySelector(s));
  const hit = (e) => { const r = R(e), t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!t && (t === e || e.contains(t)); };
  const whole = (e) => { const r = R(e); return r.width > 0 && r.left >= -0.5 && r.right <= vw + 0.5 && r.top >= -0.5 && r.bottom <= vh + 0.5; };
  const out = { root: parseFloat(getComputedStyle(document.documentElement).fontSize), docOver: document.documentElement.scrollWidth > vw + 1,
    open: document.querySelectorAll('#wiz .wz-dayhead[aria-expanded="true"]').length, heads: document.querySelectorAll('#wiz .wz-dayhead').length,
    sideways: [...document.querySelectorAll('#wiz *')].filter((e) => { const r = R(e); return r.width > 0 && (r.right > vw + 1 || r.left < -1); }).length,
    clipped: [...document.querySelectorAll('#wiz *')].filter((e) => R(e).width > 0 && ['hidden', 'clip'].includes(getComputedStyle(e).overflowX) && e.scrollWidth > e.clientWidth + 1).length,
    keepFont: parseFloat(getComputedStyle(els[0]).fontSize) };
  scrollTo(0, 0); out.top = els[0] && whole(els[0]) && hit(els[0]);
  scrollTo(0, document.documentElement.scrollHeight); out.end = els.every((e) => e && whole(e) && hit(e));
  scrollTo(0, 0); return out;
}"""

with browse() as pw:
    # ---- large text on a 360 px phone, every language: the plan preview keeps the whole Create-an-account button usable at the top and the bottom,
    # with the days still collapsed, nothing clipped or sticking out sideways, and the text at the size the person chose (not shrunk)
    for text in (150, 200):
        for lang in ('en', 'nl', 'de', 'es', 'fr', 'it'):
            tag = '%d%% %s' % (text, lang)
            be = Backend()
            ctx, page, log = visitor(pw, be, NEW, lang, (360, 740), text)
            page.goto(BASE); page.wait_for_selector('#hm-trial', state='visible')
            page.click('#hm-trial')
            ok = build(page, (1, 0, 1))  # 3 days, gym, a while
            m = page.evaluate(FIT) if ok else {}
            check('large text %s: the plan preview is shown' % tag, ok)
            check('large text %s: the text size is applied (root %spx)' % (tag, 16 * text // 100), m and abs(m['root'] - 16 * text / 100) < 0.6, m.get('root'))
            check('large text %s: all days stay collapsed' % tag, m and m['heads'] == 3 and m['open'] == 0, (m.get('heads'), m.get('open')))
            check('large text %s: Create an account is whole on screen and reachable at the top' % tag, m and m['top'], m)
            check('large text %s: Create an account, Change my answers and Back are whole and reachable at the bottom' % tag, m and m['end'], m)
            check('large text %s: nothing sticks out sideways or is clipped' % tag, m and not m['docOver'] and m['sideways'] == 0 and m['clipped'] == 0, m)
            check('large text %s: the button text is not shrunk (1.25 x the chosen root size)' % tag, m and abs(m['keepFont'] - 1.25 * 16 * text / 100) < 0.6, m.get('keepFont'))
            check('large text %s: no page errors' % tag, not log['errors'], log['errors'][:3])
            ctx.close()

    # ---- a new account: try first, keep the plan through sign-up and the email link
    be = Backend()
    ctx, page, log = visitor(pw, be, NEW)
    page.goto(BASE)
    page.wait_for_selector('#hm-trial', state='visible')
    check('home: Build my plan first, next to Create an account', 'build my plan first' in page.inner_text('#hm-trial').lower() and page.is_visible('#hm-signup'))
    page.wait_for_load_state('networkidle')  # Home's own start-up requests are in before the count starts
    n0 = len(log['supa'])
    page.click('#hm-trial')
    check('the questions open, with no sign-in form', until(lambda: page.is_visible('#wz-qh')) and page.is_hidden('#au-email') and page.is_hidden('#tabs-nav'))
    check('the questions say no account is needed', 'No account needed' in page.inner_text('#wiz'))
    check('no import link and no "I will build my own"', page.locator('#wz-import').count() == 0 and 'build my own' not in page.inner_text('#wiz'))
    check('plan shown after the questions', build(page, (2, 0, 1)))  # 4 days, gym, a while
    check('the plan has the 4 days asked for', days(page) == 4, days(page))
    page.locator('#wiz .wz-dayhead').first.click()
    first = page.locator('#wiz .wz-day').first.inner_text()
    check('a day opens to its exercises with sets and reps', ' reps each' in first and 'Trains: ' in first and page.locator('#wiz .wz-day').first.locator('li').count() >= 3, first)
    txt = page.inner_text('#wiz')
    check('the plan says it is kept in this browser', 'Kept in this browser only' in txt and 'Training days:' in txt, txt[:300])
    check('one action to keep it: Create an account, and Change my answers', page.is_visible('#wz-keep') and page.is_visible('#wz-change') and page.locator('#wz-start').count() == 0 and page.locator('.wz-aibox').count() == 0)
    t = trial(page)
    check('answers and plan kept in localStorage', t and t['profile'].get('days_per_week') == 4 and t['profile'].get('where') == 'gym' and len(t['plan']['days']) == 4 and t['open'], str(t)[:300])
    names4 = [d['name'] for d in t['plan']['days']]
    check('nothing sent to Supabase while building', not log['supa'][n0:], log['supa'][n0:])
    check('no captcha loaded while building', not log['cf'], log['cf'])
    # reload: the same plan comes back, still with no request
    n1 = len(log['supa'])
    page.reload()
    check('reload: the plan is back', until(lambda: page.is_visible('#wz-keep')) and days(page) == 4)
    page.wait_for_load_state('networkidle')  # absence of requests is judged once the reloaded page has gone quiet
    check('reload: nothing sent to Supabase', not log['supa'][n1:], log['supa'][n1:])
    # change the answers: 3 days at home
    page.click('#wz-change')
    check('Change my answers: back to the questions', until(lambda: page.is_visible('#wz-qh')))
    for _ in range(2):  # Back, Back: each step shows an earlier question
        q = page.inner_text('#wz-qh')
        page.locator('#wiz .foot-row .skew').nth(1).click()
        until(lambda: page.is_visible('#wz-qh') and page.inner_text('#wz-qh') != q)
    check('Change my answers: build again', build(page, (1, 1, 1)))  # 3 days, at home, a while
    t = trial(page)
    check('changed: 3 days at home, kept', days(page) == 3 and t['profile'].get('days_per_week') == 3 and t['profile'].get('where') == 'home' and len(t['plan']['days']) == 3, str(t)[:200])
    names3 = [d['name'] for d in t['plan']['days']]
    # back home and in again later
    page.click('#wz-home')
    check('Back to the home page', until(lambda: page.is_visible('#hm-trial')) and 'see my plan' in page.inner_text('#hm-trial').lower())
    page.reload(); page.wait_for_selector('#hm-trial', state='visible')
    check('a later visit opens on Home, with See my plan', page.is_visible('#hm-signup') and 'see my plan' in page.inner_text('#hm-trial').lower())
    page.click('#hm-trial')
    check('See my plan: the kept plan, no questions', until(lambda: page.is_visible('#wz-keep')) and days(page) == 3)
    check('still nothing but the home counter sent to Supabase', not data_calls(log), data_calls(log))
    # sign up from the plan: the usual form with the human check
    check('the button says what follows: Create an account to start training', 'create an account to start training' in page.inner_text('#wz-keep').lower(), page.inner_text('#wz-keep'))
    page.click('#wz-keep')
    check('Create an account to start training opens the sign-up form', until(lambda: page.is_visible('#au-email')) and 'create your account' in page.inner_text('#au-h').lower())
    page.fill('#au-email', MAIL[NEW]); page.fill('#au-pass', 'longenough1'); page.click('#au-go')
    check('sign-up: the confirmation email is sent', until(lambda: 'confirmation link' in page.inner_text('#au-msg')))
    check('sign-up went through the captcha', log['cf'] and any(x[1] == '/auth/v1/signup' and 'TOKEN' in x[2] for x in log['supa']))
    check('sign-up sends no answers or plan', not any(x[0] != 'GET' and ('days_per_week' in x[2] or names3[0] in x[2]) for x in log['supa']))
    check('the plan is still kept after sign-up', trial(page) and len(trial(page)['plan']['days']) == 3)
    # the email link, opened later in the same browser (a new tab)
    page.close(); page = ctx.new_page(); PAGE['p'] = page
    page.on('pageerror', lambda e: log['errors'].append(str(e)))
    page.goto(BASE + '#access_token=%s&expires_in=3600&refresh_token=r&token_type=bearer&type=signup' % jwt(NEW))
    check('signed in: the kept plan is saved to the account', until(lambda: len(template_paths(be)) == 3, 10), template_paths(be))
    check('signed in: Train opens on the plan, no first-run questions', until(lambda: page.is_visible('#pickday') and page.is_hidden('#intro'), 8) and page.is_hidden('#wz-qh'))
    root = root_data(be)
    check('the account has the answers and the week', root.get('intro_seen') is True and (root.get('profile') or {}).get('days_per_week') == 3 and (root.get('profile') or {}).get('where') == 'home'
          and len((root.get('schedule') or {}).get('rotation') or []) == 3, str(root)[:400])
    saved = [doc(be, p)['name'] for p in template_paths(be)]
    check('the saved days are the ones shown before sign-up', sorted(saved) == sorted(names3), (saved, names3))
    check('yc-trial is removed', trial(page) is None)
    check('the plan starts today', 'up first today' in page.inner_text('body') or page.is_visible('#btn-start'))
    page.reload(); page.wait_for_selector('#pickday', state='visible', timeout=10000)
    page.wait_for_load_state('networkidle')
    check('reload: still no first-run questions', page.is_hidden('#intro') and page.is_visible('#pickday'))
    check('no page errors', not log['errors'], log['errors'][:3])
    check('nothing outside the site and Supabase', not log['other'], log['other'][:3])
    ctx.close()

    # ---- an account that already has a plan: signing in keeps it, the kept plan is dropped quietly
    be = Backend()
    seed_root(be, profile={'days_per_week': 1, 'where': 'gym'}, schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon'], 'rotation': ['mine'], 'per_week': 1})
    seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'mine', 'My own day', [item('bench', 1, 3, '10', '2026-01-01', 60)], kind='Other', focus='', weekday='Mon')
    before = json.dumps(sorted(be.docs, key=lambda d: d['path']), sort_keys=True)
    ctx, page, log = visitor(pw, be, OLD)
    page.goto(BASE); page.wait_for_selector('#hm-trial', state='visible')
    page.click('#hm-trial')
    check('existing: plan built before signing in', build(page, (3, 0, 2)))  # 5 days
    page.click('#wz-keep'); page.wait_for_selector('#au-email', state='visible')
    page.click('#au-back')
    check('the form\'s Back to the home page goes Home, plan kept', until(lambda: page.is_visible('#hm-trial')) and page.is_hidden('#au-email') and 'see my plan' in page.inner_text('#hm-trial').lower())
    page.click('#hm-trial'); page.wait_for_selector('#wz-keep', state='visible')
    page.click('#wz-keep'); page.wait_for_selector('#au-email', state='visible')
    page.click('#au-alt')  # Have an account? Sign in
    check('existing: the form switches to Sign in', 'sign in' in page.inner_text('#au-h').lower())
    page.fill('#au-email', MAIL[OLD]); page.fill('#au-pass', 'longenough1'); page.click('#au-go')
    check('existing: signed in, on their own plan', until(lambda: page.is_visible('#pickday') and 'my own day' in page.inner_text('#v-train').lower(), 10), page.inner_text('#v-train')[:300])
    page.wait_for_load_state('networkidle')  # any late plan write would be in flight by now; judged only once the page is quiet
    tp = template_paths(be)
    check('existing: no training day added or changed', tp == ['yc/templates/mine'] and doc(be, 'yc/templates/mine')['name'] == 'My own day', tp)
    root = root_data(be)
    check('existing: the week and answers are not overwritten', root['schedule']['rotation'] == ['mine'] and root['profile'].get('days_per_week') == 1, str(root)[:300])
    check('existing: no plan writes at all', not any(x[0] in ('POST', 'PATCH') and '/rest/v1/docs' in x[1] and 'templates' in x[2] for x in log['supa']))
    check('existing: yc-trial removed quietly', trial(page) is None and 'Plan saved' not in page.inner_text('body'))
    check('existing: no first-run questions', page.is_hidden('#intro'))
    check('existing: no page errors', not log['errors'], log['errors'][:3])
    ctx.close()

    # ---- signed in: the home page has no Build my plan first, and Train is as before
    be = Backend()
    be.docs.extend(json.loads(before))
    def signed_in(page):
        # the session has already moved to Train; goto(BASE + '#home') would be a same-hash no-op, so use the logo button that is on screen
        page.click('#mark2' if page.is_visible('#mark2') else '#mark')
        page.wait_for_selector('#v-home', state='visible')
        check('signed in: no Build my plan first on Home', page.is_hidden('#hm-trial'))
    session(pw, be, ALICE, signed_in)
done()
