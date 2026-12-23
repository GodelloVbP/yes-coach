"""The text the app writes for an AI and the way back: the adjust request (no split rule, tags, request last, no loaded example, the fix list
capped at 3 errors first), the paste step (three steps, a tolerant reader, errors by cause with a sentence to send back, what was left out
or converted said in the preview, a plan that lost days), a connected Claude (Ask Claude first), the export (capped log, no stray comma)."""
import re
from harness import *

OLD = '2026-10-01'
EX = {'bench': ('Barbell bench press', 'Chest'), 'row': ('Seated cable row', 'Back'), 'squat': ('Squat', 'Legs'), 'curl': ('Alternating dumbbell curl', 'Arms')}
DAYS = {'day-a': ('Day A', [('bench', '60'), ('row', '50')]), 'day-b': ('Day B', [('squat', '80')]), 'day-c': ('Day C', [('curl', '10'), ('row', '50')])}
GRANT = [{'client': {'id': 'c-claude', 'name': 'Claude', 'uri': 'https://claude.ai'}, 'scopes': ['openid'], 'granted_at': now()}]
CATCH = "window.__opened = []; if (!window.__oc) { window.__oc = HTMLAnchorElement.prototype.click; HTMLAnchorElement.prototype.click = function () { if (/claude\\.ai/.test(this.href)) { window.__opened.push(this.href); return; } return window.__oc.call(this); }; } 0"

def seed(be, old_sessions=False):
    seed_root(be, profile={'experience': 'some', 'session_length': 'medium', 'days_per_week': 3, 'where': 'gym'},
              schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Wed', 'Fri'], 'per_week': 3, 'rotation': ['day-a', 'day-b', 'day-c']})
    for k, (nm, g) in EX.items(): seed_exercise(be, k, nm, g)
    for i, (tid, (nm, items)) in enumerate(DAYS.items()):
        seed_template(be, tid, nm, [item(ex, j + 1, 3, '8 to 12', target_at=OLD, rest_s=120, target=t) for j, (ex, t) in enumerate(items)], order=i, kind='Other', focus='')
    for d in list(range(2, 30, 4)) + ([200, 201, 207, 300] if old_sessions else []):
        seed_session(be, days_ago(d), {'bench_1': work_set('bench', 1, 10, 60)}, 'day-a')

def day(name, ex, target='60', kind='Other'):
    return {'name': name, 'kind': kind, 'focus': '', 'items': [{'ex': e, 'sets': 3, 'reps': '8 to 12', 'target': target, 'rest_s': 120, 'note': None} for e in ex]}
FULL = {'summary': 'Keeps the plan.', 'weekdays': ['Mon', 'Wed', 'Fri'], 'days': [day('Day A', ['l04', 'l14']), day('Day B', ['l42']), day('Day C', ['l30', 'l14'])]}

CHECK = {'planCheckOnly': ['alice@example.com']}
PC = '#pc-head'

def to_paste(page, note=''):
    plan_page(page, 'check'); page.wait_for_selector(PC, timeout=8000)
    page.click('#pc-fix'); page.wait_for_selector('#wz-adjust', timeout=5000)
    if note: page.fill('#wz-adjust', note)
    page.click('#wz-go')
    check('web: the paste step', until(lambda: page.is_visible('#wz-answer'), 5))

def request(page):
    page.locator('#wiz .ex-acts .skew').first.click(); page.wait_for_timeout(300)
    # the clipboard may hand back CRLF on Windows; the checks below match on "\n" and on line ends
    return page.evaluate('navigator.clipboard.readText()').replace('\r\n', '\n')

def again(page):
    page.get_by_role('button', name='Go back', exact=True).click(); page.wait_for_selector('#wz-go'); page.click('#wz-go'); page.wait_for_selector('#wz-answer')

def use(page, text):
    page.fill('#wz-answer', text)
    page.locator('#wiz .foot-row .skew').first.click(); page.wait_for_timeout(300)

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        on_train(page, '#today-card')
        to_paste(page, 'my knees hurt')
        steps = page.locator('#wiz .wz-steps li')
        check('the paste step: three short numbered steps', steps.count() == 3, steps.count())
        req = request(page)
        check('request: data in tags, the request after the rules and last before the shape', all(('<' + t + '>') in req for t in ('lifter', 'current_plan', 'rules', 'request')) and '<progress ' in req and '<exercise_list ' in req and req.index('</rules>') < req.index('<request>') < req.index('Answer with JSON only'))
        check('request: the request is the findings, at most 3, then "leave the others"', re.search(r'<request>\nFix what the app.*?\n- .*?Do these; leave the other findings alone\.', req, re.S) is not None and len(re.findall(r'^- ', req.split('<request>')[1].split('</request>')[0], re.M)) <= 3, req.split('<request>')[1][:600])
        check('request: the person\'s own note rides along', 'Their own note: my knees hurt' in req)
        check('request: no loaded example', '"l04"' not in req.split('Answer with JSON only')[1] and '"target": "60"' not in req and '<id from the list>' in req)
        check('request: weekdays defined, no questions, assumptions in the summary', 'weekdays: the days they can train' in req and 'Do not ask questions' in req and 'say in the summary what you assumed' in req)
        check('request: no 5 kg barbell leg rule, weight step per exercise', '5 kg for barbell leg' not in req and 'weight_step 2.5' in req, re.findall(r'.*weight_step.*', req)[:2])
        check('request: the library as short lines', any(re.match(r'^l\d+ \| [^|]+ \| [A-Za-z ]+$', l) for l in req.split('\n')))
        check('request: the split rule is not in an adjust request', 'Split for' not in req)
        # ---- the reader
        use(page, 'Sure! {here you go} Here is the plan:\n```json\n' + json.dumps(FULL) + '\n```\nAnd {helps} you.')
        check('a fenced block next to braces in the prose is read', until(lambda: page.is_visible('#wz-start'), 5))
        again(page)
        use(page, 'Text before {not json} ' + json.dumps(FULL)[:-1] + ',}')
        check('a trailing comma is forgiven', until(lambda: page.is_visible('#wz-start'), 5))
        again(page)
        use(page, json.dumps(FULL['days']))
        check('a bare array is the days', until(lambda: page.is_visible('#wz-start'), 5))
        check('no training days given: the app says so', 'gave no training days, so your current ones stay' in page.inner_text('#wiz'), page.inner_text('#wiz')[:300])
        again(page)
        use(page, json.dumps(FULL)[:200])
        err = page.inner_text('#wiz .wz-err')
        check('cut off: says so and offers a sentence to send back', 'stops in the middle' in err and 'send the whole JSON again' in page.inner_text('#wiz .wz-say') and page.locator('#wiz .wz-say button').count() == 1, err)
        page.fill('#wz-answer', json.dumps(FULL) + '\nOr this one:\n' + json.dumps(FULL))
        page.locator('#wiz .foot-row .skew').first.click(); page.wait_for_timeout(200)
        check('two plans: says so', 'more than one plan' in page.inner_text('#wiz .wz-err'), page.inner_text('#wiz .wz-err'))
        page.fill('#wz-answer', 'Which days can you train?')
        page.locator('#wiz .foot-row .skew').first.click(); page.wait_for_timeout(200)
        check('a question instead of a plan: no plan, with the sentence', 'has no plan' in page.inner_text('#wiz .wz-err') and 'Now send the plan as JSON only' in page.inner_text('#wiz .wz-say'))
        # ---- what was left out or changed
        odd = json.loads(json.dumps(FULL)); odd['weekdays'] = ['ma', 'woensdag', 'Fr']
        odd['days'][0]['items'].append({'ex': 'zzz', 'sets': 3, 'reps': '10', 'target': '', 'rest_s': 90, 'note': None})
        odd['days'][0]['items'][0]['target'] = '135 lb'
        odd['days'][1]['items'][0]['target'] = 'heavy'
        use(page, json.dumps(odd))
        check('preview', until(lambda: page.is_visible('#wz-start'), 5))
        t = page.inner_text('#wiz')
        check('left out names are listed', 'Not recognised and left out: zzz' in t, t[:400])
        check('pounds are converted with a note, words are dropped with a note', '135 lb is about 61 kg' in t and 'heavy' in t and 'not a number in kg' in t, t[:700])
        check('Dutch weekday names are read: no "chosen by the app" note', 'gave no training days' not in t and 'Training days' not in t)
        # ---- the same exercise twice on one day: heavy sets, then lighter ones
        again(page)
        check('request: each exercise once a day', 'Each exercise once per day' in req)
        two = json.loads(json.dumps(FULL)); d = two['days'][0]['items']
        d[0].update(sets=1, reps='3 to 5', target='100', note='Elbows in.'); d.append(dict(d[0], sets=3, reps='6 to 8', target='80', note=None)); d.append(dict(d[1], warmup=True))
        use(page, json.dumps(two))
        check('preview', until(lambda: page.is_visible('#wz-start'), 5))
        t = page.inner_text('#wiz')
        check('it says that the two became one exercise', 'Barbell bench press was twice in Day A. It is one exercise now, with 4 sets.' in t, t[:500])
        check('a warm-up line next to the work of the same exercise adds no sets', 'Seated cable row was twice in Day A. It is one exercise now, with 3 sets.' in t, t[:500])
        page.click('#wz-start')
        got = lambda: [(i['ex'], i['sets'], i['reps'], str(i['target']), i['note'], i.get('kind')) for i in doc(be, 'yc/templates/day-a')['items']]
        want = [('bench', 4, '3 to 5', '100', 'Elbows in. After that 3 × 6 to 8, with 80% of the weight.', None), ('row', 3, '8 to 12', '60', None, None)]
        check('saved once, with all its sets and how the lighter ones were meant', until(lambda: got() == want), got())
        plan_page(page, 'check'); page.wait_for_selector(PC, timeout=8000)
        check('and the plan check does not mind the note', 'go out of date' not in page.inner_text('#editor'), page.inner_text('#editor')[:400])
        page.click('#pc-fix'); page.wait_for_selector('#wz-adjust'); page.fill('#wz-adjust', 'my knees hurt'); page.click('#wz-go'); page.wait_for_selector('#wz-answer')
        # ---- a plan that lost most of the days
        use(page, json.dumps({'summary': 'x', 'weekdays': ['Mon'], 'days': [FULL['days'][0]]}))
        until(lambda: page.is_visible('#wz-start'), 5)
        check('a plan that lost 2 of 3 days warns', 'dropped 2 of your 3 days' in page.inner_text('#wiz'), page.inner_text('#wiz')[:300])
        check('and Ask again is the main button', page.locator('#wz-again.pop').count() == 1 and page.locator('#wz-start.pop').count() == 0)
        # ---- the pasted answer survives a reload
        again(page)
        page.fill('#wz-answer', 'half an answer')
        page.reload()
        page.wait_for_selector('#today-card', timeout=8000)
        plan_page(page, 'check'); page.wait_for_selector(PC, timeout=8000)
        page.click('#pc-fix'); page.wait_for_selector('#wz-adjust', timeout=5000)
        page.fill('#wz-adjust', 'my knees hurt'); page.click('#wz-go'); page.wait_for_selector('#wz-answer')
        check('the pasted answer is still there after a reload', page.input_value('#wz-answer') == 'half an answer', page.input_value('#wz-answer'))
    session_ok(pw, be, s1, width=390, config=CHECK)

    # ---- a connected Claude: Ask Claude first, copy and paste second
    be = Backend(); be.grants = GRANT; seed(be)
    def s2(page):
        on_train(page, '#today-card')
        plan_page(page, 'check'); page.wait_for_selector(PC, timeout=8000)
        page.click('#pc-fix'); page.wait_for_selector('#wz-adjust', timeout=5000)
        check('connected: Ask Claude is the first button', until(lambda: page.is_visible('#wz-claude'), 5) and page.locator('#wiz .foot-row button').first.get_attribute('id') == 'wz-claude')
        check('and copy and paste is still there', 'copy and paste' in page.inner_text('#wz-go').lower())
        page.fill('#wz-adjust', 'more back work')
        page.evaluate(CATCH); page.click('#wz-claude'); page.wait_for_timeout(400)
        u = page.evaluate('window.__opened[0]') or ''
        q = urllib.parse.unquote(u.split('q=', 1)[1]) if 'q=' in u else ''
        check('it opens Claude with a short connector request', u.startswith('https://claude.ai/new?q=') and all(x in q for x in ('get_plan', 'get_sessions', 'save_training_day', 'set_schedule', 'more back work', 'Fix what the app')) and len(q) < 2500, q[:400])
        check('it waits for a yes by default', 'Do not change my plan yet' in q and 'When I say yes' in q, q[-500:])
    session_ok(pw, be, s2, 'connected', width=390, config=CHECK)

    # ---- the export: log capped, heading without a stray comma, the connector line only when connected
    be = Backend(); be.grants = GRANT; seed(be, old_sessions=True)
    def s3(page):
        on_train(page, '#today-card')
        page.wait_for_timeout(600)
        page.click('#tab-settings'); page.wait_for_selector('#ex-out', state='attached', timeout=8000)
        # the export text is built shortly after Settings opens, once the data has settled
        until(lambda: page.evaluate("!!document.querySelector('#ex-out').value"), 5)
        text = page.evaluate("document.querySelector('#ex-out').value || ''")
        check('export: no "(, " heading', '(, ' not in text and ' ()' not in text)
        check('export: older sessions are one line per week', 'Earlier training, one line per week' in text and '- Week of ' in text, text[-600:])
        old = days_ago(200)
        check('export: the last 12 weeks in full, the old ones not', 'last 12 weeks' in text and ('### ' + old) not in text)
        check('export: a connected person gets the connector line', 'read my plan with get_plan' in text)
    session_ok(pw, be, s3, 'export', width=390)
done()
