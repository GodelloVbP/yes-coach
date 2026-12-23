"""Strava: connect once, then finished workouts are posted as a Weight Training activity with the sets in the description."""
import hashlib, re
from harness import *

def seed(be, finished=True, settings=None):
    now_ms = int(time.time() * 1000)
    seed_root(be, settings=settings or {})
    seed_exercise(be, 'legext', 'Leg extension', 'Legs')
    seed_exercise(be, 'squat', 'Squat', 'Legs')
    seed_template(be, 'legs', 'Legs', [item('legext', 1, 3, '10'), item('squat', 2, 3, '8')], kind='Legs', focus='', weekday=WEEKDAY)
    def done_set(ex, n, reps, load, ago, **more): return work_set(ex, n, reps, load, at=now_ms - ago, ticked_at=now_ms - ago, unit='kg:total', **more)
    sets = {'legext_%d' % i: done_set('legext', i, 10, 25, 1800000 - i * 60000, order=i) for i in (1, 2, 3)}
    sets['squat_1'] = done_set('squat', 1, 8, 65, 600000, order=10)
    sets['squat_0'] = done_set('squat', 0, 10, 20, 700000, order=9, kind='warmup')
    if finished is None: return  # no workout yet today
    seed_session(be, TODAY, sets, template='legs', split='Legs', label='Legs', started_at=now_ms - 1900000, **({'finished_at': now_ms - 500000} if finished else {}))

def strava(on=True, only='alice@example.com'): return {'strava': on, 'stravaOnly': [hashlib.sha256(('yes-coach:' + only).encode()).hexdigest()]}  # config.js: switched on, and for whom (a code, not the address)

DAY = '#today-more'  # where the buttons of today's finished workout are

def open_row(page):
    open_more(page)
    open_fold(page, '#strava-row')

with browse() as pw:
    # ---- 1. not on the list (the shipped config names only the owner), or switched off: nothing shows, and no button on a finished day
    be = Backend(); seed(be); be.strava_connected = True
    def s1(page):
        open_more(page); page.wait_for_timeout(300)
        check('not on the owner list: no Strava block', page.locator('#strava-row').is_hidden())
        page.click('#tab-train'); page.wait_for_selector('#today-card .t-head'); page.wait_for_timeout(500)
        check('and no Post to Strava button', page.locator('.st-day').count() == 0 and not be.strava_calls, be.strava_calls)
    session_ok(pw, be, s1, 'off', width=390)
    lists = re.findall(r'\w+Only: \[[^\]]*\]', (pathlib.Path(REPO) / 'config.js').read_text())
    check('config.js is public: no list of accounts in it holds an email address', len(lists) == 5 and not any('@' in x for x in lists), [x.split(':')[0] for x in lists if '@' in x])
    for label, kw in (('switched off', dict(on=False)), ('on for someone else only', dict(only='someone@else.com'))):
        be = Backend(); seed(be); be.strava_connected = True
        def s1b(page, kw=kw, label=label):
            on_train(page, '#today-card .t-head'); page.wait_for_timeout(500)
            open_more(page); page.wait_for_timeout(300)
            check(label + ': no Strava block, no button', page.locator('#strava-row').is_hidden() and page.locator('.st-day').count() == 0 and not be.strava_calls, be.strava_calls)
        session_ok(pw, be, s1b, label, width=390, config=strava(**kw))

    # ---- 2. connecting: Settings shows it, the button goes to Strava
    be = Backend(); seed(be, finished=None)
    def s2(page):
        page.route('https://www.strava.com/**', lambda r: r.fulfill(status=200, content_type='text/html', body='<title>Strava</title>')); page.wait_for_selector('#today-card .t-head', timeout=8000)
        open_row(page)
        check('Settings: not connected, with a Connect button', until(lambda: page.is_visible('#strava-connect')) and 'Not connected' in page.text_content('#strava-state') and page.locator('#strava-auto-row').is_hidden(), page.text_content('#strava-state'))
        page.click('#strava-connect')
        check('Connect goes to Strava, asking for activity:write', until(lambda: page.url.startswith('https://www.strava.com/oauth/authorize') and 'activity%3Awrite' in page.url), page.url)
    session_ok(pw, be, s2, 'connect', width=390, config=strava())

    # ---- 3. back from Strava
    be = Backend(); seed(be, finished=None); be.strava_connected = True
    def s3(page):
        page.wait_for_selector('#v-settings', state='visible', timeout=8000)
        check('back from Strava: it says connected', until(lambda: 'Connected to Strava.' in (page.text_content('#toast') or page.text_content('body'))), '')
        check('the address is cleaned up', 'strava=' not in page.url, page.url)
        open_row(page)
        check('Settings: connected, with Disconnect and the automatic switch', until(lambda: page.is_visible('#strava-off') and page.is_visible('#set-strava-auto')) and page.locator('#strava-connect').is_hidden())
        page.check('#set-strava-auto')
        check('the switch is saved', until(lambda: (doc(be, 'yc') or {}).get('settings', {}).get('strava_auto') is True), doc(be, 'yc'))
        page.click('#strava-off')
        check('Disconnect tells the function and shows Connect again', until(lambda: any(c.get('action') == 'disconnect' for c in be.strava_calls)) and until(lambda: page.is_visible('#strava-connect')))
    session_ok(pw, be, s3, 'back', width=390, config=strava(), at='?strava=ok#settings')

    # Strava brings the person back with a code: the app hands it in as the person signed in here, and only that connects
    be = Backend(); seed(be, finished=None)
    def s3b(page):
        page.wait_for_selector('#v-settings', state='visible', timeout=8000)
        check('back with a code: it is handed in, and then it says connected', until(lambda: 'Connected to Strava.' in page.text_content('#toast')) and {'action': 'finish', 'code': 'abc', 'state': 'mine'} in be.strava_calls, (page.text_content('#toast'), be.strava_calls))
        check('the code is gone from the address', not re.search('strava=|sc=|ss=', page.url), page.url)
        open_row(page)
        check('and Settings shows Disconnect', until(lambda: page.is_visible('#strava-off')) and page.locator('#strava-connect').is_hidden())
    session_ok(pw, be, s3b, 'finish', width=390, config=strava(), at='?strava=finish&sc=abc&ss=mine#settings')
    be = Backend(); seed(be, finished=None)
    def s3c(page):
        page.wait_for_selector('#v-settings', state='visible', timeout=8000)
        check("someone else's link: not connected, and it says why", until(lambda: 'Could not connect Strava (started by another account)' in page.text_content('#toast')) and not be.strava_connected, page.text_content('#toast'))
    session_ok(pw, be, s3c, 'started by another account', width=390, config=strava(), at='?strava=finish&sc=abc&ss=theirs#settings')
    # back in a browser where nobody is signed in: it asks to sign in, and finishes by itself after that
    be = Backend(); seed(be, finished=None)
    def s3d(page, log):
        check('nobody signed in: it asks for that and connects nothing yet', until(lambda: page.is_visible('#au-msg') and 'Sign in to finish connecting Strava.' in page.text_content('#au-msg')) and not be.strava_calls, (page.text_content('#au-msg'), be.strava_calls))
        page.fill('#au-email', 'a@b.nl'); page.fill('#au-pass', 'longenough'); page.click('#au-go')
        check('after signing in it is finished by itself', until(lambda: be.strava_connected and 'Connected to Strava.' in page.text_content('#toast')), be.strava_calls)
    visitor(pw, s3d, 'finish after signing in', be=be, config=strava(), at='?strava=finish&sc=abc&ss=mine#settings')

    for r, msg in (('denied', 'Strava was not connected.'), ('scope', 'Allow Yes Coach! to add activities'), ('error', 'Could not connect Strava')):
        be = Backend(); seed(be, finished=None)
        def sx(page, r=r, msg=msg):
            page.wait_for_selector('#v-settings', state='visible', timeout=8000)
            check('back from Strava, %s: %s' % (r, msg), until(lambda: msg in page.text_content('body')), '')
        session_ok(pw, be, sx, r, width=390, config=strava(), at='?strava=%s#settings' % r)

    # an error with a reason shows it, and the address is cleaned up
    for lang, msg in (('en', 'Could not connect Strava (Strava 400 client_secret invalid)'), ('nl', 'Strava koppelen lukte niet (Strava 400 client_secret invalid)')):
        be = Backend(); seed(be, finished=None)
        def sw(page, msg=msg):
            page.wait_for_selector('#v-settings', state='visible', timeout=8000)
            check('error with a reason (%s): %s' % (lang, msg), until(lambda: msg in page.text_content('body')), '')
            check('address has no strava or why left', 'why=' not in page.url and 'strava=' not in page.url, page.url)
        session_ok(pw, be, sw, 'reason ' + lang, width=390, lang=lang, config=strava(), at='?strava=error&why=Strava%20400%20client_secret%20invalid#settings')

    # ---- 4. a finished workout is posted by itself when the switch is on
    be = Backend(); seed(be, finished=None, settings={'strava_auto': True}); be.strava_connected = True
    def s4(page):
        on_train(page)
        check('nothing asked Strava anything before the workout', not be.strava_calls and page.evaluate('window.YC_STRAVA.cached()') is None, be.strava_calls)
        page.click('#btn-start'); page.wait_for_selector('#f-legext_1-load', state='visible')
        for i in (1, 2, 3):
            log_set(page, 'legext_%d' % i, 25, 10); page.wait_for_timeout(250)
        page.wait_for_timeout(900)
        page.evaluate('window.__late = 1500')
        page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go')
        check('while it is on its way, the finish page does not offer to post it again', until(lambda: page.locator('.fin button.st-day').count() == 1) and page.locator('.fin button.st-day').is_disabled())
        page.evaluate("document.querySelector('.fin button.st-day').click()")
        check('and then it is a link', until(lambda: page.locator('.fin a.st-day').count() == 1) and page.locator('.fin button.st-day').count() == 0)
        check('finishing posts it, once', until(lambda: len(be.strava_posts) == 1), be.strava_calls)
        p = be.strava_posts[0]
        check('named for the training day', p['name'] == 'Legs', p)
        check('with the start as local time', re.match(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$', p['start']) is not None, p)
        check('and a duration of at least a minute', 60 <= p['seconds'] <= 3600, p)
        check('the sets are in the description, equal sets together', 'Leg extension: 3 × 10 @ 25 kg' in p['description'] and 'Logged with Yes Coach!' in p['description'], p['description'])
        check('the day remembers it was posted', until(lambda: (doc(be, 'yc/sessions/' + TODAY) or {}).get('strava', {}).get('id') == 5001), doc(be, 'yc/sessions/' + TODAY))
    session_ok(pw, be, s4, 'automatic', width=390, config=strava(), init=LATE)

    # connected, but the switch is off; or the switch is still on from before it was disconnected: nothing is posted by itself
    for label, auto, linked in (('the switch is off', False, True), ('no longer connected', True, False)):
        be = Backend(); seed(be, finished=None, settings={'strava_auto': auto}); be.strava_connected = linked
        def s4b(page, be=be, label=label, linked=linked):
            start_workout(page, 'legext'); log_set(page, 'legext_1', 25, 10); page.wait_for_timeout(300)
            page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go')
            until(lambda: be.strava_calls); page.wait_for_timeout(500)
            check(label + ': finishing posts nothing and says nothing of Strava', not be.strava_posts and all(c['action'] == 'status' for c in be.strava_calls) and 'Strava' not in (page.text_content('#toast') or '') and page.locator('.fin button.st-day').count() == (1 if linked else 0), (be.strava_calls, page.text_content('#toast')))
        session_ok(pw, be, s4b, label, width=390, config=strava())

    # ---- 4c. it reaches Strava but the answer never reaches the phone: tapping again sends the same name of the workout, by which the function knows it
    be = Backend(); seed(be, finished=True); be.strava_connected = True
    answer, sent = be.handle, []
    def lossy(route):
        call = json.loads(route.request.post_data or '{}') if '/functions/v1/strava' in route.request.url and route.request.method == 'POST' else {}
        if call.get('action') != 'post': return answer(route)
        sent.append(call)
        if len(sent) == 1: return route.abort()
        return answer(route)
    be.handle = lossy
    def s4c(page):
        on_train(page, '#today-card .t-head'); until(lambda: page.locator(DAY + ' .st-day').count() == 1); page.click(DAY + ' .st-day')
        check('an answer that got lost: it says it could not post', until(lambda: 'Could not post to Strava' in page.text_content('#toast')), page.text_content('#toast'))
        page.click(DAY + ' button.st-day')
        check('tapping again makes it a link', until(lambda: page.locator(DAY + ' a.st-day').count() == 1))
        check('both times with the same name for the workout', len(sent) == 2 and sent[0].get('sid') == sent[1].get('sid') and (sent[0].get('sid') or '').startswith(TODAY + ' '), [c.get('sid') for c in sent])
    session_ok(pw, be, s4c, 'lost answer', width=390, config=strava())

    # ---- 4d. logged on another day than it was done (typed in later, or added by a connected AI): on Strava it stands on its own day
    wed = datetime.datetime(2026, 12, 16, 10, 0)
    be = Backend(); seed(be, finished=None); be.strava_connected = True
    def ms(d): return int(d.timestamp() * 1000)
    late, night = ms(wed - datetime.timedelta(minutes=30)), ms(datetime.datetime(2026, 12, 14, 23, 40))
    for date, at, step in (('2026-12-15', late, 60000), ('2026-12-14', night, 900000)):
        seed_session(be, date, {'legext_%d' % i: work_set('legext', i, 10, 25, at=at + i * step, ticked_at=at + i * step, unit='kg:total', order=i) for i in (1, 2, 3)}, template='legs', split='Legs', label='Legs', started_at=at, finished_at=at + 4 * step)
    def s4d(page):
        on_train(page, '#today-card'); on_week(page)
        for date in ('2026-12-15', '2026-12-14'):
            day = day_open(page, date); until(lambda: day.locator('button.st-day').count() == 1); n = len(be.strava_posts); day.locator('button.st-day').click(); until(lambda: len(be.strava_posts) > n)
        p = be.strava_posts
        check("Tuesday's workout typed in on Wednesday is posted on Tuesday, with a guess for how long it took", p[0]['start'] == '2026-12-15T12:00:00' and p[0]['seconds'] == 600, p[0])
        check('one that started on the day itself keeps its own time, also when it ran past midnight', p[1]['start'] == '2026-12-14T23:40:00' and p[1]['seconds'] == 2700, p[1])
    session_ok(pw, be, s4d, 'another day', width=390, config=strava(), clock=wed)

    # ---- 5. the switch is off: nothing is posted by itself; the button does it once
    be = Backend(); seed(be, finished=True); be.strava_connected = True
    def s5(page):
        on_train(page, '#today-card .t-head')
        check('the Today card offers Post to Strava', until(lambda: page.locator(DAY + ' .st-day').count() == 1 and 'Post to Strava' in page.text_content(DAY + ' .st-day')), page.inner_text(DAY))
        check('nothing was posted by itself', not be.strava_posts)
        page.click(DAY + ' .st-day')
        check('the button posts it', until(lambda: len(be.strava_posts) == 1))
        check('and becomes a link to the activity', until(lambda: page.locator(DAY + ' a.st-day').count() == 1) and page.get_attribute(DAY + ' a.st-day', 'href') == 'https://www.strava.com/activities/5001', page.inner_text(DAY))
        check('no second button', page.locator(DAY + ' button.st-day').count() == 0)
        on_week(page)
        day = day_open(page, TODAY)
        check('today in the week has the same link, not a second button', until(lambda: day.locator('a.st-day').count() == 1) and day.locator('button.st-day').count() == 0 and day.locator('a.st-day').get_attribute('href') == 'https://www.strava.com/activities/5001', day.inner_text())
    session_ok(pw, be, s5, 'manual', width=390, config=strava())

    # ---- 6. Strava needs connecting again / is busy
    be = Backend(); seed(be, finished=True); be.strava_connected = True; be.strava_post = 'reconnect'
    def s6(page):
        on_train(page, '#today-card .t-head')
        until(lambda: page.locator(DAY + ' .st-day').count() == 1); page.click(DAY + ' .st-day')
        check('a refused link says to connect again', until(lambda: 'connected again' in page.text_content('body')), '')
        check('and the button is back to be tried again', until(lambda: page.locator(DAY + ' button.st-day').count() == 1 and page.locator(DAY + ' button.st-day').is_enabled()))
        check('the session is not marked as posted', not (doc(be, 'yc/sessions/' + TODAY) or {}).get('strava'))
    session_ok(pw, be, s6, 'reconnect', width=390, config=strava())

    be = Backend(); seed(be, finished=True); be.strava_connected = True; be.strava_post = 'busy'
    def s7(page):
        on_train(page, '#today-card .t-head')
        until(lambda: page.locator(DAY + ' .st-day').count() == 1); page.click(DAY + ' .st-day')
        check('busy says to try again later', until(lambda: 'busy' in page.text_content('body')), '')
    session_ok(pw, be, s7, 'busy', width=390, config=strava())

    # ---- 7. not connected: no button even when set up
    be = Backend(); seed(be, finished=True)
    def s8(page):
        on_train(page, '#today-card .t-head'); page.wait_for_timeout(800)
        check('set up but not connected: no Post to Strava button', page.locator('.st-day').count() == 0)
    session_ok(pw, be, s8, 'not connected', width=390, config=strava())

    # ---- 7b. the function gives an error for a moment: that is not "Not connected", and Disconnect does not say it worked
    be = Backend(); seed(be, finished=None); be.strava_connected = True; up, down, refused = be.handle, [502], []
    def hiccup(route):
        if down == ['lost'] and '"disconnect"' in (route.request.post_data or ''): be.strava_connected = False; return route.abort()
        if down == ['lost']: return up(route)
        if down and '/functions/v1/strava' in route.request.url and route.request.method == 'POST': refused.append(route.request.post_data or ''); return route.fulfill(status=down[0], headers={'access-control-allow-origin': '*', 'content-type': 'application/json'}, body='{"error":"Not now. Try again."}')
        return up(route)
    be.handle = hiccup
    def state(page): return page.text_content('#strava-state')
    def s8b(page):
        open_row(page)
        check('no answer about the connection: it says so and offers neither button', until(lambda: 'Could not check your Strava connection' in state(page)) and page.locator('#strava-connect').is_hidden() and page.locator('#strava-off').is_hidden(), state(page))
        down.clear()
        page.click('#tab-train'); open_row(page)
        check('asked again when the page is opened again', until(lambda: 'Connected to Strava' in state(page)) and page.is_visible('#strava-off'), state(page))
        for code in (502, 401, 500):
            down[:] = [code]; refused.clear(); page.click('#strava-off'); until(lambda: any('disconnect' in x for x in refused) and page.is_enabled('#strava-off'))
            check('%d on Disconnect: not disconnected, and the button stays' % code, until(lambda: 'Not disconnected. Try again.' in state(page)) and page.is_visible('#strava-off') and page.locator('#strava-connect').is_hidden() and be.strava_connected, state(page))
        down.clear(); page.click('#strava-off')
        check('and then it works', until(lambda: 'Not connected.' in state(page)) and page.is_visible('#strava-connect') and not be.strava_connected, state(page))
        page.evaluate("window.YC_STRAVA.finish('abc', 'mine')"); until(lambda: page.evaluate('window.YC_STRAVA.cached()')); page.click('#tab-train'); open_row(page); until(lambda: page.is_visible('#strava-off'))
        down[:] = ['lost']; page.click('#strava-off')
        check('disconnected, but the answer got lost: it asks, and says how it is', until(lambda: 'Not connected.' in state(page)) and page.is_visible('#strava-connect'), state(page))
    session_ok(pw, be, s8b, 'hiccup', width=390, config=strava())

    # ---- 8. German
    be = Backend(); seed(be, finished=None); be.strava_connected = True
    def s9(page):
        on_train(page, '#today-card .t-head'); open_row(page)
        check('German: the block is translated', until(lambda: 'Mit Strava verbunden' in page.text_content('#strava-state')) and 'trennen' in page.text_content('#strava-off').lower() and 'automatisch' in page.text_content('#strava-auto-row'), page.text_content('#strava-row'))
    session_ok(pw, be, s9, 'German', width=390, config=strava(), lang='de')
done()
