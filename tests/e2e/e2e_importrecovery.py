"""YC-09 import summary and YC-10 connector recovery, against the built app and the fake backend (no live accounts).

Import: the finish of 'Only import my history' is a summary (imported / already in the log / month range) with View progress and Done; a retry
after a partial failure counts the first attempt once. Connector: a failed grants list is told apart (401 rejected sign-in, renewed once first,
then the sign-in form with nobody signed out; 403 the account's own refusal, Try again; 503 or no answer temporary), each state offers its own
step on Home and in Settings, never opens Claude's connectors page for a sign-in problem, never shows Disconnect or the plan settings, and a
recovered backend returns to the normal connected view. Failure states only show where the connector was seen working, so every scenario first loads with a good answer."""
import datetime
from harness import *

SAT = datetime.datetime(2026, 11, 7, 10, 0)
HEAD = '"title","start_time","end_time","description","exercise_title","superset_id","exercise_notes","set_index","set_type","weight_kg","reps","distance_km","duration_seconds","rpe"'
URL = 'https://claude.ai/customize/connectors'

def csv(*days):
    """A Hevy export with two sets of bench press on each (day, month) given, e.g. ('5', 'Oct')."""
    rows = [HEAD]
    for d, m in days:
        when = '"%s %s 2026, 18:00"' % (d, m)
        for k in range(2):
            rows.append(','.join(['"Push"', when, when, '""', '"Bench Press (Barbell)"', '""', '""', str(k), '"normal"', '80', '5', '""', '""', '""']))
    return '\n'.join(rows)

def dom_text(page, sel):
    """The text of an element as written in the DOM, one line per text node. inner_text would return what CSS text-transform paints
    (headings, buttons and .wz-msg are uppercase), so 'imported' would never match and a 'not in' check would pass for the wrong reason."""
    return page.eval_on_selector(sel, "e => { const o = [], w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); while (w.nextNode()) { const t = w.currentNode.nodeValue.trim(); if (t) o.push(t); } return o.join('\\n'); }")

def pick_file(page, text):
    until(lambda: page.is_visible('#wz-import')); page.click('#wz-import')
    # the group's label is translated ('Je komt van' in Dutch) and the brand is not: pick the radio by its name inside the wizard
    page.locator('#wiz').get_by_role('radio', name='Hevy', exact=True).click()
    page.set_input_files('#wz-file', files=[{'name': 'w.csv', 'mimeType': 'text/csv', 'buffer': text.encode()}])
    until(lambda: 'w.csv' in page.text_content('#wiz'))

def summary_shown(page): return page.locator('#wiz .wz-done').is_visible()

def wizard_closed(page):
    """closeWizard() hides #intro and leaves the last step's elements in #wiz, so 'closed' means not visible, not removed."""
    return page.is_hidden('#intro') and not page.locator('#wiz .wz-done').is_visible() and not page.locator('#wz-done').is_visible()

def import_history(page, text):
    pick_file(page, text); page.click('#wz-history')
    return until(lambda: summary_shown(page), 10)

def summary(page): return dom_text(page, '#wiz .wz-done')

def existing(be, *dates):
    for d in dates: seed_session(be, d, {'bench_1': work_set('bench', 1)}, None, source='import')

class GrantsBackend(Backend):
    """The usual fake, with a switch for what the list of allowed apps answers: 'ok', an HTTP status ('401', '403', '503'), 'once401' (one 401,
    then fine: a sign-in the app renews by itself) or 'abort' (no answer). A renewal of the sign-in is answered and counted; a sign-out is counted."""
    mode = 'ok'
    def handle(self, route):
        req = route.request
        hdr = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*', 'content-type': 'application/json'}
        url = req.url.split('?')[0]
        if url.endswith('/auth/v1/token') and 'refresh_token' in req.url:
            self.calls.append(('refresh',))
            return route.fulfill(status=200, headers=hdr, body=json.dumps({'access_token': jwt(ALICE), 'token_type': 'bearer', 'expires_in': 3600, 'expires_at': 4102444800, 'refresh_token': 'r',
                                                                           'user': {'id': ALICE, 'email': EMAILS[ALICE], 'aud': 'authenticated', 'role': 'authenticated'}}))
        if url.endswith('/auth/v1/logout'):
            self.calls.append(('logout',)); return route.fulfill(status=204, headers=hdr)
        if req.method == 'GET' and '/auth/v1/user/oauth/grants' in req.url and self.mode == 'once401':
            self.mode = 'ok'; self.calls.append(('grants401',))
            return route.fulfill(status=401, headers=hdr, body=json.dumps({'msg': 'fake failure', 'error_code': 'fake'}))
        if req.method == 'GET' and '/auth/v1/user/oauth/grants' in req.url and self.mode != 'ok':
            if self.mode == 'abort': return route.abort()
            return route.fulfill(status=int(self.mode), headers={'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'content-type': 'application/json'},
                                 body=json.dumps({'msg': 'fake failure', 'error_code': 'fake'}))
        return super().handle(route)

def claude_be(mode='ok'):
    be = GrantsBackend(); seed_root(be)
    be.grants = [{'client': {'id': 'c1', 'name': 'Claude', 'uri': 'https://claude.ai'}, 'scopes': ['openid'], 'granted_at': '2026-11-01'}]
    be.mode = mode
    return be

STUB = "window.turnstile = { render(b, o) { window.__o = o; setTimeout(() => o.callback('TOKEN'), 30); return 7; }, reset() { setTimeout(() => window.__o.callback('TOKEN'), 30); } };"

def stub_turnstile(page):
    """The sign-in form loads Cloudflare's Turnstile script. Answer it from here, as the other captcha tests do, so nothing leaves localhost.
    A page route wins over the session's catch-all, so this must be set before the form opens."""
    page.route('https://challenges.cloudflare.com/**', lambda r: r.fulfill(status=200, content_type='application/javascript', body=STUB))

def stub_window(page, clip='sentinel'):
    """Record window.open and put a known text on the clipboard, so a tap that must not open or copy anything can be told apart."""
    page.evaluate("window.__opened = []; window.open = (u) => { window.__opened.push(u); return null; }; 0")
    page.evaluate('t => navigator.clipboard.writeText(t)', clip)

def clip(page): return page.evaluate('navigator.clipboard.readText()')
def opened(page): return page.evaluate('window.__opened')

def reload_as(page, be, mode):
    """The backend now answers `mode`; load the app again (the answer is cached for a minute in the page) and wait for the Home button."""
    be.mode = mode; page.reload(); page.wait_for_selector('#v-home', state='visible')

def home_text(page, want, secs=8):
    return until(lambda: page.is_visible('#hm-claude') and ' '.join(dom_text(page, '#hm-claude').split()) == want, secs)

def body_says(page, text):
    """Visible page text contains `text`, ignoring the case CSS paints. inner_text skips <script>; text_content('body') would match the app's own source."""
    return text.lower() in page.inner_text('body').lower()

def open_settings_conn(page):
    page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
    open_fold(page, '#conn-list')
    page.wait_for_selector('#conn-list .foot-row, #conn-list .note', timeout=6000)

with browse() as pw:
    # ---------------- YC-09: the import summary
    be = Backend()
    def fresh(page):
        check('a file with three dates is imported', import_history(page, csv(('28', 'Sep'), ('5', 'Oct'), ('12', 'Oct'))))
        t = summary(page)
        check('summary: 3 workouts imported', '3 workouts imported' in t, t)
        check('summary: the range across two months', 'September 2026 – October 2026' in t, t)
        check('summary: no already-in-log line when nothing was there', 'already in your log' not in t, t)
        check('summary: has the status role and the heading', page.get_attribute('#wiz .wz-done', 'role') == 'status' and 'Import complete' in dom_text(page, '#h-intro'), dom_text(page, '#h-intro'))
        check('summary: View progress and Done are there', page.is_visible('#wz-view-progress') and page.is_visible('#wz-done'))
        check('summary: no plan was started', page.locator('#wz-start').count() == 0)
        check('the three sessions are stored', len(docs_under(be, 'yc/sessions/')) == 3, [d['path'] for d in be.docs])
        page.click('#wz-view-progress')
        check('View progress opens Progress and closes the wizard', until(lambda: page.is_visible('#v-progress') and wizard_closed(page)))
    session_ok(pw, be, fresh, 'import fresh', width=390, clock=SAT)

    be = Backend(); existing(be, '2026-10-05', '2026-10-08')
    def partial(page):
        check('import with two dates already logged finishes', import_history(page, csv(('5', 'Oct'), ('8', 'Oct'), ('12', 'Oct'))))
        t = summary(page)
        check('only the new date counts as imported (singular)', '1 workout imported' in t and '3 workouts' not in t, t)
        check('the two logged dates are named, and the range is the new one only', '2 workouts already in your log' in t and 'October 2026' in t and '–' not in t, t)
        check('existing sessions are left alone', len(docs_under(be, 'yc/sessions/')) == 3)
        page.click('#wz-done')
        check('Done closes the summary', until(lambda: wizard_closed(page)))
    session_ok(pw, be, partial, 'import partial', width=390, clock=SAT)

    be = Backend(); existing(be, '2026-10-05', '2026-10-12')
    def nothing_new(page):
        check('a file with only logged dates finishes', import_history(page, csv(('5', 'Oct'), ('12', 'Oct'))))
        t = summary(page)
        check('it says nothing new was imported, with no range', 'No new workouts imported' in t and 'October' not in t, t)
        check('and counts the logged ones', '2 workouts already in your log' in t, t)
        check('nothing was written twice', len(docs_under(be, 'yc/sessions/')) == 2)
    session_ok(pw, be, nothing_new, 'import nothing new', width=390, clock=SAT)

    be = Backend()
    def retry(page):
        pick_file(page, csv(('5', 'Oct'), ('8', 'Oct'), ('12', 'Oct')))
        block = {'on': True}
        page.route('**/rest/v1/**', lambda r: r.abort() if block['on'] and r.request.method != 'GET' and 'yc/sessions/2026-10-08' in (r.request.post_data or '') + r.request.url else r.fallback())
        page.click('#wz-history')
        check('a failure part way lands on the error step with Try again', until(lambda: page.get_by_role('button', name='Try again').count() == 1, 10) and not summary_shown(page), page.text_content('#wiz')[:200])
        check('the first date was saved before it stopped', until(lambda: doc(be, 'yc/sessions/2026-10-05') is not None))
        block['on'] = False
        page.get_by_role('button', name='Try again').click()
        check('Try again reaches the summary', until(lambda: summary_shown(page), 10),page.text_content('#wiz')[:200])
        t = summary(page)
        check('the summary counts all three once, the first attempt included', '3 workouts imported' in t and 'already in your log' not in t, t)
        check('three sessions, none doubled', sorted(d['path'] for d in docs_under(be, 'yc/sessions/')) == ['yc/sessions/2026-10-05', 'yc/sessions/2026-10-08', 'yc/sessions/2026-10-12'])
    session_ok(pw, be, retry, 'import retry', width=390, clock=SAT)

    be = Backend()
    def dutch(page):
        check('Dutch import finishes', import_history(page, csv(('5', 'Oct'), ('12', 'Oct'))))
        t = summary(page)
        w = dom_text(page, '#wiz')
        check('Dutch: month in Dutch and no English summary text', 'oktober 2026' in t and 'imported' not in t and 'View progress' not in w, t)
        check('Dutch: the summary and its buttons are the Dutch strings', '2 trainingen geïmporteerd' in t and 'Voortgang bekijken' in w, w)
        check('Dutch: the heading is translated', 'Import complete' not in dom_text(page, '#h-intro') and 'Import voltooid' in dom_text(page, '#h-intro'), dom_text(page, '#h-intro'))
    session_ok(pw, be, dutch, 'import nl', width=390, clock=SAT, lang='nl')

    # ---------------- YC-10: Home button
    be = claude_be()
    TOKEN = 'sb-qazvzhhoalkyyasakphs-auth-token'
    def still_signed_in(page, be): return page.evaluate('k => localStorage.getItem(k) !== null', TOKEN) and ('logout',) not in be.calls

    be = claude_be()
    def home_signin(page):
        stub_turnstile(page)
        check('connected: Home says Claude is connected', home_text(page, 'Claude is connected'))
        reload_as(page, be, '401')
        check('rejected sign-in: the button says Sign in again, not connected or Reconnect', home_text(page, 'Sign in again'), page.inner_text('#hm-claude'))
        check('the sign-in was renewed once before giving up', ('refresh',) in be.calls, be.calls)
        stub_window(page)
        page.click('#hm-claude')
        check('rejected sign-in: a tap opens the sign-in form', until(lambda: page.is_visible('#au-email')))
        check('rejected sign-in: no connectors page, no panel, nothing copied', opened(page) == [] and page.is_hidden('#hm-claude-panel') and clip(page) == 'sentinel', (opened(page), clip(page)))
        check('rejected sign-in: nobody was signed out', still_signed_in(page, be), be.calls)
        reload_as(page, be, 'ok')
        check('recovered: back to Claude is connected', home_text(page, 'Claude is connected'), page.inner_text('#hm-claude'))
    session_ok(pw, be, home_signin, 'home signin', width=390, home=True)

    be = claude_be()
    def home_renewed(page):
        home_text(page, 'Claude is connected')
        reload_as(page, be, 'once401')
        check('one 401 is renewed and asked again: still connected, no sign-in prompt', home_text(page, 'Claude is connected') and ('grants401',) in be.calls and ('refresh',) in be.calls, (be.calls, page.inner_text('#hm-claude')))
        check('and the sign-in form stays closed', page.is_hidden('#au-email') and still_signed_in(page, be))
    session_ok(pw, be, home_renewed, 'home renewed', width=390, home=True)

    be = claude_be()
    def home_denied(page):
        home_text(page, 'Claude is connected')
        reload_as(page, be, '403')
        check('denied: the button says Try Claude again, not a permissions review', home_text(page, 'Try Claude again'), page.inner_text('#hm-claude'))
        stub_window(page)
        page.click('#hm-claude')
        check('denied: it says the account was not allowed, in the account\'s words', until(lambda: body_says(page, 'Your account was not allowed to load its connections.')))
        check('denied: no connectors page, no panel, no sign-in form, nothing copied', opened(page) == [] and page.is_hidden('#hm-claude-panel') and page.is_hidden('#au-email') and clip(page) == 'sentinel', (opened(page), clip(page)))
        check('denied: nobody was signed out', still_signed_in(page, be), be.calls)
        be.mode = 'ok'
        page.click('#hm-claude'); page.wait_for_selector('#hm-claude-panel:not([hidden])')
        check('recovered: the same button opens the connected panel', 'Connected: Claude' in dom_text(page, '#hm-claude-panel'), dom_text(page, '#hm-claude-panel'))
    session_ok(pw, be, home_denied, 'home denied', width=390, home=True)

    be = claude_be()
    def home_temp(page):
        home_text(page, 'Claude is connected')
        reload_as(page, be, '503')
        check('temporary: the button says Try Claude again', home_text(page, 'Try Claude again'), page.inner_text('#hm-claude'))
        stub_window(page)
        page.click('#hm-claude')
        check('temporary: it says it could not reach the connections', until(lambda: body_says(page, 'Could not reach your connections. Try again in a moment.')))
        check('temporary: no panel, no window, nothing copied', page.is_hidden('#hm-claude-panel') and opened(page) == [] and clip(page) == 'sentinel', (opened(page), clip(page)))
        be.mode = 'ok'
        page.click('#hm-claude'); page.wait_for_selector('#hm-claude-panel:not([hidden])')
        check('after the service is back, the same button opens the connected panel', 'Connected: Claude' in dom_text(page, '#hm-claude-panel'), dom_text(page, '#hm-claude-panel'))
        be.mode = 'abort'; page.click('#hm-claude'); page.click('#hm-claude')  # close, then ask again with no answer at all
        check('no answer at all counts as temporary too', until(lambda: body_says(page, 'Could not reach your connections')) and page.is_hidden('#hm-claude-panel'))
    session_ok(pw, be, home_temp, 'home temporary', width=390, home=True)

    be = claude_be('503')
    def home_unseen(page):
        page.wait_for_timeout(800)
        check('a failure on a device that never saw the connector work shows no button', page.is_hidden('#hm-claude'))
    session_ok(pw, be, home_unseen, 'home never seen', width=390, home=True)

    # ---------------- YC-10: Settings
    def failed_settings(page, be, mode):
        page.goto(BASE); page.wait_for_selector('#tab-settings', timeout=8000); page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
        open_fold(page, '#conn-list'); page.wait_for_selector('#conn-list .foot-row', timeout=6000)
        check('seen working: the connected list has a Disconnect button', page.locator('#conn-list .foot-row button').count() == 1 and 'Claude' in dom_text(page, '#conn-list'))
        be.mode = mode; page.reload(); page.wait_for_selector('#tab-settings'); page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
        open_fold(page, '#conn-list'); page.wait_for_selector('#conn-list .note', timeout=6000)
        check(mode + ': one button only (the recovery step), no Disconnect', page.get_by_role('button', name='Disconnect Claude').count() == 0 and page.locator('#conn-list button').count() == 1, dom_text(page, '#conn-list'))
        check(mode + ': ask-after-workout and plan settings are hidden', page.is_hidden('#conn-ask-row') and page.is_hidden('#conn-plan-row'))

    be = claude_be()
    def set_signin(page):
        stub_turnstile(page)
        failed_settings(page, be, '401')
        t = dom_text(page, '#conn-list')
        check('rejected sign-in: says so and offers Sign in, not Reconnect', 'Your sign-in was not accepted.' in t and page.locator('#conn-list').get_by_role('button', name='Sign in', exact=True).count() == 1 and 'Reconnect' not in t, t)
        stub_window(page)
        page.locator('#conn-list').get_by_role('button', name='Sign in', exact=True).click()
        check('Sign in opens the sign-in form, not the connectors page, and copies nothing', until(lambda: page.is_visible('#au-email')) and opened(page) == [] and clip(page) == 'sentinel', (opened(page), clip(page)))
        check('nobody was signed out', still_signed_in(page, be), be.calls)
    session_ok(pw, be, set_signin, 'settings signin', width=390)

    be = claude_be()
    def set_denied(page):
        failed_settings(page, be, '403')
        t = dom_text(page, '#conn-list')
        check('denied: says the account was not allowed, offers Try again, not the AI app permissions', 'Your account was not allowed to load its connections.' in t and page.get_by_role('button', name='Try again').count() == 1 and 'permissions' not in t, t)
        stub_window(page)
        page.get_by_role('button', name='Try again').click(); page.wait_for_timeout(500)
        check('Try again while still denied keeps the state and opens nothing', page.get_by_role('button', name='Try again').count() == 1 and opened(page) == [] and page.is_hidden('#au-email') and clip(page) == 'sentinel', (opened(page), clip(page)))
        be.mode = 'ok'
        page.get_by_role('button', name='Try again').click()
        check('recovered: the list returns with Disconnect', until(lambda: page.get_by_role('button', name='Disconnect Claude').count() == 1), dom_text(page, '#conn-list'))
    session_ok(pw, be, set_denied, 'settings denied', width=390)

    be = claude_be()
    def set_temp(page):
        failed_settings(page, be, '503')
        check('temporary: says it is usually short, offers Try again', 'usually short' in dom_text(page, '#conn-list') and page.get_by_role('button', name='Try again').count() == 1, dom_text(page, '#conn-list'))
        stub_window(page)
        page.get_by_role('button', name='Try again').click(); page.wait_for_timeout(500)
        check('Try again while still failing keeps the state and opens nothing', page.get_by_role('button', name='Try again').count() == 1 and opened(page) == [] and page.get_by_role('button', name='Disconnect Claude').count() == 0)
        be.mode = 'ok'
        page.get_by_role('button', name='Try again').click()
        check('recovered: the list returns with Disconnect and the settings', until(lambda: page.get_by_role('button', name='Disconnect Claude').count() == 1) and page.is_visible('#conn-ask-row') and page.is_visible('#conn-plan-row'), dom_text(page, '#conn-list'))
        check('and the failure text is gone', 'usually short' not in dom_text(page, '#conn-list'))
        page.get_by_role('button', name='Disconnect Claude').click()
        check('Disconnect still revokes after recovery', until(lambda: be.grants == [] and ('revoke', 'c1') in be.calls), be.calls)
        check('and the list says nothing is connected', until(lambda: 'None connected.' in dom_text(page, '#conn-list')), dom_text(page, '#conn-list'))
    session_ok(pw, be, set_temp, 'settings temporary', width=390)

    be = claude_be()
    def set_nl(page):
        failed_settings(page, be, '401')
        t = dom_text(page, '#conn-list')
        check('Dutch: the sign-in message is translated, with one button', 'Your sign-in was not accepted' not in t and 'Sign in' not in t and 'Je inlog is niet geaccepteerd.' in t and page.locator('#conn-list button').count() == 1, t)
    session_ok(pw, be, set_nl, 'settings nl', width=390, lang='nl')

    no_outside_requests()
done()
