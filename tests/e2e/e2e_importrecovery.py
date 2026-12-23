"""YC-09 import summary and YC-10 connector recovery, against the built app and the fake backend (no live accounts).

Import: the finish of 'Only import my history' is a summary (imported / already in the log / month range) with View progress and Done; a retry
after a partial failure counts the first attempt once. What is in the file comes in as it is: kg or lb is asked when the file does not say it, a weight
column that is not known stops the import, sets of two names that are one exercise are all kept, and names in any alphabet stay apart. Connector: a failed grants list is told apart (401 rejected sign-in, renewed once first,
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

def pick_file(page, text, app='Hevy'):
    until(lambda: page.is_visible('#wz-import')); page.click('#wz-import')
    came_from(page, app)
    page.set_input_files('#wz-file', files=[{'name': 'w.csv', 'mimeType': 'text/csv', 'buffer': text.encode()}])
    until(lambda: 'w.csv' in page.text_content('#wiz'))

def summary_shown(page): return page.locator('#wiz .wz-done').is_visible()

def wizard_closed(page):
    """closeWizard() hides #intro and leaves the last step's elements in #wiz, so 'closed' means not visible, not removed."""
    return page.is_hidden('#intro') and not page.locator('#wiz .wz-done').is_visible() and not page.locator('#wz-done').is_visible()

def import_history(page, text, app='Hevy'):
    pick_file(page, text, app); page.click('#wz-history')
    return until(lambda: summary_shown(page), 10)

STRONG = 'Date,Workout Name,Duration,Exercise Name,Set Order,Weight,Reps,Distance,Seconds,Notes,Workout Notes,RPE\n'
def strong(rows, head=STRONG):
    """A Strong export: rows are (day of October, exercise, set order, weight, reps[, seconds])."""
    return head + ''.join('2026-10-%02d 18:07:14,"Evening",1h,"%s",%s,%s,%s,0,%s,"","",\n' % (tuple(r) + (0,))[:6] for r in rows)

def sets_of(be, date):
    """{key: (reps, load, minutes, unit)} of the stored workout of that date, loads to 3 decimals."""
    return {k: (x.get('reps'), None if x.get('load') is None else round(x['load'], 3), x.get('minutes'), x.get('unit')) for k, x in ((doc(be, 'yc/sessions/' + date) or {}).get('sets') or {}).items()}
def exercises(be): return {d['path'].split('/')[-1]: d['data'] for d in docs_under(be, 'yc/exercises/')}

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
    open_more(page)
    open_fold(page, '#conn-list')
    page.wait_for_selector('#conn-list .conn-row, #conn-list .note', timeout=6000)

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

    # ---------------- kg or lb
    LIFTS = [(d, ex, i, w, 5) for d in (5, 8, 12) for ex, w in (('Bench Press (Barbell)', 185), ('Squat (Barbell)', 225)) for i in (1, 2, 3)]
    def new_lb():
        be = Backend(); seed_root(be, settings={'weight_unit': 'lb'}); doc(be, 'yc').pop('intro_seen'); return be
    be = new_lb()
    def pounds(page):
        pick_file(page, strong(LIFTS), 'Strong'); page.click('#wz-go')
        check('a file without a unit: it asks kg or lb first', until(lambda: page.is_visible('#wz-unit-lb')) and 'kg or lb?' in dom_text(page, '#wiz') and page.locator('#wiz .wz-opt').count() == 2, dom_text(page, '#wiz'))
        check('the unit of the app is marked as the usual one', page.get_attribute('#wz-unit-lb', 'aria-checked') == 'true' and 'What you use in the app' in page.text_content('#wz-unit-lb') and page.get_attribute('#wz-unit-kg', 'aria-checked') == 'false')
        check('nothing is written before the answer', not docs_under(be, 'yc/sessions/') and page.locator('#wz-start').count() == 0)
        page.click('#wz-unit-kg'); until(lambda: page.is_visible('#wz-start'))
        page.get_by_role('button', name='Change my answers', exact=True).click(); until(lambda: page.is_visible('#wz-go')); page.click('#wz-go')
        check('a wrong tap can be put right: back, and it asks again', until(lambda: page.is_visible('#wz-unit-lb')), dom_text(page, '#wiz'))
        page.click('#wz-unit-lb')
        check('then the plan', until(lambda: page.is_visible('#wz-start')), dom_text(page, '#wiz'))
        heads = page.locator('#wiz .wz-slab')
        for i in range(heads.count()): heads.nth(i).click()
        said = [l for l in page.inner_text('#wiz').split('\n') if '@' in l]
        lbs = [float(re.search(r'@ ([\d.]+) lb', l).group(1)) for l in said]
        check('the starting weights are a little below what was lifted, in lb', lbs and max(lbs) <= 225, said)
        page.click('#wz-start')
        check('the plan and the history are saved', until(lambda: len(docs_under(be, 'yc/sessions/')) == 3, 10))
        loads = {k: v[1] for k, v in sets_of(be, '2026-10-05').items()}
        check('pounds are kept as their exact kg', sorted(set(loads.values())) == [round(185 * 0.45359237, 3), round(225 * 0.45359237, 3)], loads)
    session_ok(pw, be, pounds, 'no unit, plan, lb', width=390, clock=SAT)

    be = Backend()
    def kilos(page):
        pick_file(page, strong(LIFTS[:3]), 'Strong'); page.click('#wz-history'); until(lambda: page.is_visible('#wz-unit-kg'))
        check('someone who counts in kg: kg is the usual one', page.get_attribute('#wz-unit-kg', 'aria-checked') == 'true')
        page.get_by_role('button', name='Go back', exact=True).click()
        check('Go back leads to the file', until(lambda: page.is_visible('#wz-history') and 'w.csv' in page.text_content('#wiz')))
        page.click('#wz-history'); until(lambda: page.is_visible('#wz-unit-kg')); page.click('#wz-unit-kg')
        check('the history alone comes in after the answer too', until(lambda: summary_shown(page), 10) and {v[1] for v in sets_of(be, '2026-10-05').values()} == {185}, sets_of(be, '2026-10-05'))
    session_ok(pw, be, kilos, 'no unit, history, kg', width=390, clock=SAT)

    be = new_lb()
    def said_lb(page):
        text = '"title","start_time","exercise_title","set_index","set_type","weight_lbs","reps"\n' + ''.join('"Push","%d Oct 2026, 18:00","Bench Press (Barbell)","%d","normal","%s","5"\n' % (d, i, w) for d in (5, 12) for i, w in enumerate((135, 185, 225)))
        check('a file that says lb is not asked about', import_history(page, text), dom_text(page, '#wiz'))
        check('and its pounds are exact', [v[1] for v in sets_of(be, '2026-10-05').values()] == [round(w * 0.45359237, 3) for w in (135, 185, 225)], sets_of(be, '2026-10-05'))
        page.click('#wz-view-progress')
        check('Progress says what was lifted', until(lambda: '225 lb' in page.inner_text('#v-progress')), page.inner_text('#v-progress')[:400])
    session_ok(pw, be, said_lb, 'lb in the header', width=390, clock=SAT)

    # ---------------- runs and planks have a time, not 0 reps
    be = Backend()
    def timed(page):
        check('a file with only timed work comes in, with nothing to ask', import_history(page, strong([(5, 'Plank', 1, '0.0', 0, 60), (5, 'Running', 1, '0.0', 0, 1800), (5, 'Rowing Machine', 1, '0.0', 0, 600)]), 'Strong'), dom_text(page, '#wiz'))
        got = sorted((v[0] is None, v[2]) for v in sets_of(be, '2026-10-05').values())
        check('the times are kept and no set says 0 reps', got == [(True, 1), (True, 10), (True, 30)], sets_of(be, '2026-10-05'))
    session_ok(pw, be, timed, 'timed work', width=390, clock=SAT)

    # ---------------- the distance of a run, and a weight in kg as the file has it
    be = Backend()
    def far(page):
        rows = [('Running', '', '', '5.25', 1800), ('Bench Press (Barbell)', '61.235', 5, '', '')]
        text = HEAD + '\n' + ''.join('"Day","5 Oct 2026, 18:00","5 Oct 2026, 19:00","","%s","","","0","normal","%s","%s","%s","%s",""\n' % r for r in rows)
        check('a file with a run comes in', import_history(page, text), dom_text(page, '#wiz'))
        got = doc(be, 'yc/sessions/2026-10-05')['sets'].values()
        check('the run keeps its distance and time', [(x.get('km'), x.get('minutes')) for x in got if x.get('minutes')] == [(5.25, 30)], list(got))
        check('and the weight is not rounded to half a kilo', [x['load'] for x in got if x.get('reps')] == [61.24] and not any('km' in x for x in got if x.get('reps')), list(got))
    session_ok(pw, be, far, 'distance', width=390, clock=SAT)
    be = Backend()
    def miles(page):
        text = 'Date,Exercise,Category,Weight (kgs),Reps,Distance,Distance Unit,Time,Comment\n' + ''.join('2026-10-05,%s,Cardio,,,%s,%s,0:30:00,\n' % r for r in (('Running', 3, 'miles'), ('Running', 5, '')))
        check('a FitNotes file comes in', import_history(page, text, 'FitNotes'), dom_text(page, '#wiz'))
        check('miles become km, a distance without a unit is left out', sorted(x.get('km') or 0 for x in doc(be, 'yc/sessions/2026-10-05')['sets'].values()) == [0, 4.83], doc(be, 'yc/sessions/2026-10-05')['sets'])
    session_ok(pw, be, miles, 'miles', width=390, clock=SAT)

    # ---------------- two names that are one exercise, and names in another alphabet
    be = Backend()
    def one_day(page):
        rows = [('Chest Dip', '', 12), ('Chest Dip', '', 10), ('Chest Dip (Weighted)', 20, 6), ('Chest Dip (Weighted)', 25, 4), ('Romanian Deadlift (Barbell)', 100, 8), ('Romanian Deadlift (Barbell)', 100, 8), ('Romanian Deadlift (Dumbbell)', 40, 12),
                ('Жим лёжа', 80, 5), ('Жим лёжа', 82.5, 5), ('Приседания', 120, 5), ('Приседания', 120, 5), ('Тяга', 140, 3)]
        text = '"title","start_time","exercise_title","set_index","set_type","weight_kg","reps"\n' + ''.join('"Day","5 Oct 2026, 18:00","%s","0","normal","%s","%s"\n' % r for r in rows)
        check('the file comes in', import_history(page, text), dom_text(page, '#wiz'))
        got = sets_of(be, '2026-10-05')
        check('every set of the day is there', len(got) == 12 and sorted(v[0] for v in got.values()) == sorted(r[2] for r in rows), got)
        check('the sets of one exercise are numbered on', {k: v[1] for k, v in got.items() if k.startswith('romanian-deadlift')} == {'romanian-deadlift_1': 100, 'romanian-deadlift_2': 100, 'romanian-deadlift_3': 40}, got)
        check('and each knows its number', all(k.endswith('_%d' % x['n']) for k, x in doc(be, 'yc/sessions/2026-10-05')['sets'].items()))
        names = {i: e['name'] for i, e in exercises(be).items() if i.startswith('imp-')}
        check('three names in Cyrillic are three exercises', sorted(names.values()) == ['Жим лёжа', 'Приседания', 'Тяга'], names)
        by = {names[i]: [v[1] for k, v in got.items() if k.rsplit('_', 1)[0] == i] for i in names}
        check('each with its own sets', by == {'Жим лёжа': [80, 82.5], 'Приседания': [120, 120], 'Тяга': [140]}, by)
        check('weight on a dip is kept, in kg', {v[1:] for k, v in got.items() if k.startswith('chest-dip') and v[1]} == {(20, None, 'kg:total'), (25, None, 'kg:total')}, got)
        check('while the exercise itself keeps counting reps, as half its sets had no weight', exercises(be)['chest-dip']['unit'] == 'bw', exercises(be)['chest-dip'])
        page.click('#wz-done'); until(lambda: wizard_closed(page))
        page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-new'); page.click('#xl-new')
        page.fill('#xl-f-name', 'Становая'); page.select_option('#xl-f-group', index=2); page.evaluate("document.querySelector('#xl-form').requestSubmit()")
        check('an exercise of your own in Cyrillic is not refused as one you have', until(lambda: 'Становая' in [e['name'] for e in exercises(be).values()]), page.inner_text('#xl-f-msg'))
    session_ok(pw, be, one_day, 'one day, many names', width=390, clock=SAT)

    # ---------------- the weight column under its other names
    NEW = 'Workout #;Date;Workout Name;Duration (sec);Exercise Name;Set Order;Weight (kg);Reps;RPE;Distance (meters);Seconds;Notes;Workout Notes\n'
    row = lambda d, ex, n, w, reps, secs='': '1;2026-10-%02d 18:07:14;"Evening";3600;"%s";%s;%s;%s;;;%s;"";""\n' % (d, ex, n, w, reps, secs)
    be = Backend()
    def android(page):
        text = NEW + ''.join(row(d, 'Squat (Barbell)', 1, '100.0', 10) + row(d, 'Squat (Barbell)', 'Rest Timer', '', '', '120.0') + row(d, 'Squat (Barbell)', 2, '102.5', 8) + row(d, 'Squat (Barbell)', 'Note', '', '') + row(d, 'Triceps Dip (Weighted)', 1, '20.0', 8) for d in (5, 12))
        check('Strong with Weight (kg): it comes in, and it does not ask', import_history(page, text, 'Strong'), dom_text(page, '#wiz'))
        got = sets_of(be, '2026-10-05')
        check('with its weights, and the rest timer is no set', got == {'squat_1': (10, 100, None, 'kg:total'), 'squat_2': (8, 102.5, None, 'kg:total'), 'triceps-dip_1': (8, 20, None, 'kg:total')}, got)
        page.click('#wz-view-progress')
        check('Progress shows the dip with its weight', until(lambda: re.search(r'triceps dip\s+20 kg × 8', page.inner_text('#v-progress').lower())), page.inner_text('#v-progress')[:500])
    session_ok(pw, be, android, 'Weight (kg)', width=390, clock=SAT)

    be = Backend()
    def fitnotes(page):
        text = 'Date,Exercise,Category,Weight,Weight Unit,Reps,Distance,Distance Unit,Time,Comment\n2026-10-05,Flat Barbell Bench Press,Chest,60.0,kgs,10,,,,\n2026-10-12,Flat Barbell Bench Press,Chest,135,lbs,10,,,,\n'
        check('FitNotes with a Weight Unit column comes in, and it does not ask', import_history(page, text, 'FitNotes'), dom_text(page, '#wiz'))
        got = [list(sets_of(be, d).values()) for d in ('2026-10-05', '2026-10-12')]
        check('each row in the unit it says', got == [[(10, 60, None, 'kg:total')], [(10, round(135 * 0.45359237, 3), None, 'kg:total')]], got)
    session_ok(pw, be, fitnotes, 'Weight and Weight Unit', width=390, clock=SAT)

    be = Backend()
    def stone(page):
        pick_file(page, strong(LIFTS[:3], STRONG.replace('Weight', 'Weight (st)')), 'Strong'); page.click('#wz-history')
        check('a weight column it does not know: it stops and says so', until(lambda: 'cannot find the weights in this file' in dom_text(page, '#wiz')), dom_text(page, '#wiz'))
        check('and nothing is written', not docs_under(be, 'yc/sessions/') and not docs_under(be, 'yc/exercises/'))
    session_ok(pw, be, stone, 'unknown weight column', width=390, clock=SAT)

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
        on_train(page, '#v-train'); open_more(page)
        open_fold(page, '#conn-list'); page.wait_for_selector('#conn-list .conn-row', timeout=6000)
        check('seen working: the connected list has a Disconnect button', page.locator('#conn-list .conn-row button').count() == 1 and 'Claude' in dom_text(page, '#conn-list'))
        be.mode = mode; page.reload(); page.wait_for_selector('#tab-settings'); open_more(page)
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
