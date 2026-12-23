"""The calendar link as a few small steps: Add to my calendar -> when you train -> which calendar -> done. At most three buttons at a time, a
Go back on every step, a free length in minutes. The feed (token + calendar text) is only made when a calendar is chosen, follows plan
changes, and can be replaced or stopped under More. Not shown to accounts that are not on the list."""
import re
from harness import *

def seed(be):
    seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': list(WEEKDAYS), 'per_week': 3, 'rotation': ['day-a', 'day-b']})
    seed_exercise(be, 'bench', 'Bench press')
    for i, tid in enumerate(('day-a', 'day-b')):
        seed_template(be, tid, 'Day ' + 'AB'[i], [item('bench', 1, 3, '8 to 12', target_at='2026-10-01', target='60')], order=i, kind='Other', focus='heavy; slow, strict' if i == 0 else '')

ALICE_ONLY = {'calendarFeedOnly': ['alice@example.com']}

def to_cal(page):
    """The page with Add to my calendar: Plan, Training days."""
    plan_page(page, 'days')
    page.wait_for_selector('#btn-cal')
def open_panel(page, sel):
    on_train(page, '#today-card'); to_cal(page)
    page.click('#btn-cal'); page.wait_for_selector(sel, timeout=5000); page.wait_for_timeout(200)

def events(ics): return re.findall(r'^DTSTART:(\d{8})T', ics, re.M)
def buttons(page): return page.locator('#cal-panel button:visible').count()
def last(page):
    until(lambda: page.evaluate('window.__opened.length') > 0)
    return page.evaluate('window.__opened')[-1]
def capture(page):
    page.evaluate("window.__opened = []; document.addEventListener('click', (e) => { const a = e.target.closest && e.target.closest('a[target=_blank]'); if (a) { window.__opened.push(a.href); e.preventDefault(); } }, true)")

with browse() as pw:
    # 1. not on the list: only the file
    be = Backend(); seed(be)
    def s1(page):
        open_panel(page, '#cal-file')
        check('not on the list: no calendar link, the file stays', page.locator('#cal-sub').count() == 0 and page.locator('#cal-file').count() == 1)
        check('the length is a number of minutes, not a short list', page.get_attribute('#cal-len', 'type') == 'number')
    session_ok(pw, be, s1, 'hidden', width=390, config={'calendarFeedOnly': ['bob@example.com']})

    # 2. the steps
    be = Backend(); seed(be)
    def s2(page):
        open_panel(page, '#cal-sub')
        check('step 1: one button, and a small way to a file', buttons(page) == 2 and page.locator('#cal-sub').count() == 1, buttons(page))
        page.click('#cal-sub'); page.wait_for_selector('#cal-len')
        check('step 2: when do you train, with a Next and a Go back', buttons(page) == 2 and 'when do you train' in page.inner_text('#cal-panel').lower(), page.inner_text('#cal-panel')[:80])
        check('nothing is stored yet', be.feeds == [])
        page.click('#cal-panel button:has-text("Go back")')
        check('Go back returns to step 1', until(lambda: page.locator('#cal-sub').count() == 1))
        page.click('#cal-sub'); page.wait_for_selector('#cal-len')
        page.fill('#cal-len', '10'); page.click('#cal-next')
        check('a length under 15 minutes is refused', 'Length has to be 15 to 480 minutes' in page.inner_text('#cal-msg') and page.locator('#cal-apple').count() == 0, page.inner_text('#cal-msg'))
        page.fill('#cal-len', '50'); page.fill('#cal-time', '06:45'); page.click('#cal-next')
        check('step 3: which calendar, three choices and a Go back', until(lambda: page.locator('#cal-apple').count() == 1) and page.locator('#cal-google').count() == 1 and page.locator('#cal-outlook').count() == 1 and buttons(page) == 4, buttons(page))
        check('still nothing stored', be.feeds == [])
        capture(page)
        page.click('#cal-google')
        check('choosing a calendar stores the feed', until(lambda: len(be.feeds) == 1), be.feeds)
        f = be.feeds[0]
        check('with a 48 character token', re.fullmatch(r'[a-f0-9]{48}', f['token']) is not None, f['token'])
        check('the picked time and length are kept', f['prefs'] == {'time': '06:45', 'min': 50}, f['prefs'])
        ev = events(f['ics'])
        check('the calendar text has the next 8 weeks of workouts', f['ics'].startswith('BEGIN:VCALENDAR') and 20 <= len(ev) <= 26, len(ev))
        check('commas and semicolons of the person are marked as text, not as the end of a field', 'heavy\\; slow\\, strict' in f['ics'], re.findall(r'^DESCRIPTION.*$', f['ics'], re.M)[:1])
        check('named, with a refresh hint, stable event ids', 'X-WR-CALNAME:Yes Coach!' in f['ics'] and 'REFRESH-INTERVAL' in f['ics'] and all(u.startswith('yes-coach-') for u in re.findall(r'^UID:(.*)$', f['ics'], re.M)))
        u = last(page)
        check('Google gets the subscription address, outside the app', 'calendar.google.com/calendar/r?cid=' in u and 'webcal' in u and f['token'] in u, u)
        check('step 4: what happens now, and a Done', until(lambda: page.locator('#cal-done').count() == 1) and 'confirm on its website' in page.inner_text('#cal-panel') and buttons(page) == 2, buttons(page))
        page.click('#cal-other'); page.wait_for_selector('#cal-apple')
        page.evaluate('window.__opened = []')
        page.click('#cal-apple')
        u = last(page)
        check('Apple gets a webcal address', u == 'webcal://qazvzhhoalkyyasakphs.supabase.co/functions/v1/calendar/' + f['token'] + '.ics', u)
        check('and is told to tap Subscribe', until(lambda: 'Tap Subscribe' in page.inner_text('#cal-panel')))
        page.click('#cal-other'); page.wait_for_selector('#cal-outlook'); page.evaluate('window.__opened = []'); page.click('#cal-outlook')
        u = last(page)
        check('Outlook gets its add-from-web address', u.startswith('https://outlook.live.com/calendar/0/addfromweb?url=') and 'calendar%2F' + f['token'] in u, u)
        page.click('#cal-done')
        check('Done closes the panel', until(lambda: page.locator('#cal-panel').is_hidden()))

        # 3. open again: the link is on
        page.click('#btn-cal'); page.wait_for_selector('#cal-add')
        check('home with the link on: three buttons at most, none of them the link itself', buttons(page) <= 4 and page.locator('#cal-link').count() == 0, buttons(page))
        check('it says what is on', 'follow your plan' in page.inner_text('#cal-panel'))

        # 4. the plan changes: the stored text follows
        before = len(events(be.feeds[0]['ics']))
        per_week(page, 5)
        check('5 a week: more workouts in the feed', until(lambda: len(events(be.feeds[0]['ics'])) > before + 8, 12), (before, len(events(be.feeds[0]['ics']))))
        check('the same token', be.feeds[0]['token'] == f['token'])

        # 5. change the time
        to_cal(page)
        if page.locator('#cal-panel').is_hidden(): page.click('#btn-cal')
        page.wait_for_selector('#cal-when'); old = be.feeds[0]['ics']
        page.click('#cal-when'); page.wait_for_selector('#cal-len')
        check('the saved length is shown', page.input_value('#cal-len') == '50' and page.input_value('#cal-time') == '06:45')
        page.fill('#cal-time', '07:30'); page.fill('#cal-len', '120'); page.click('#cal-next')
        check('Save stores both', until(lambda: be.feeds[0]['prefs'] == {'time': '07:30', 'min': 120} and be.feeds[0]['ics'] != old), be.feeds[0]['prefs'])
        check('and says so, back on home', until(lambda: page.locator('#cal-add').count() == 1 and 'Saved' in page.inner_text('#cal-msg')))

        # 6. More: new link, stop
        page.click('#cal-more'); page.wait_for_selector('#cal-link')
        check('More: the link with Copy, New link and Stop sharing, and a Go back', buttons(page) <= 6 and 'Anyone with the link' in page.inner_text('#cal-panel'))
        check('the link points at the calendar function', page.input_value('#cal-link') == 'https://qazvzhhoalkyyasakphs.supabase.co/functions/v1/calendar/' + f['token'] + '.ics')
        page.evaluate('window.__opened = []'); page.click('#cal-open')
        check('Open link opens the https address outside the app', last(page) == page.input_value('#cal-link'))
        page.click('#cal-new'); page.click('#cal-new-yes')
        check('a new token', until(lambda: len(be.feeds) == 1 and be.feeds[0]['token'] != f['token']), be.feeds)
        check('the panel stays on the link and shows the new one', until(lambda: page.locator('#cal-link').count() == 1 and be.feeds[0]['token'] in page.input_value('#cal-link')))
        check('and says so', 'New link made' in page.inner_text('#cal-msg'))
        page.click('#cal-stop'); page.click('#cal-stop-yes')
        check('stopped: the row is deleted', until(lambda: be.feeds == []), be.feeds)
        check('and the panel offers to start again', until(lambda: page.locator('#cal-sub').count() == 1))
        check('with the message', 'Stopped' in page.inner_text('#cal-msg'))
    session_ok(pw, be, s2, 'steps', width=390, config=ALICE_ONLY)

    # 7. an existing feed is picked up on reload; Dutch
    be = Backend(); seed(be)
    be.feeds.append({'user_id': ALICE, 'token': 'ab' * 24, 'ics': 'BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n', 'prefs': {'time': '18:00', 'min': 75}})
    def s3(page):
        open_panel(page, '#cal-add')
        t = page.inner_text('#cal-panel').lower()
        check('Dutch: home is translated', 'toevoegen aan een agenda' in t or 'aan een agenda toevoegen' in t, t[:300])
        check('the stale text is rebuilt from the plan', until(lambda: len(events(be.feeds[0]['ics'])) >= 8, 12), be.feeds[0]['ics'][:80])
        page.click('#cal-add'); page.wait_for_selector('#cal-apple')
        t = page.inner_text('#cal-panel').lower()
        check('Dutch: the choices are translated', 'welke agenda' in t and 'apple agenda' in t, t[:300])
        check('Dutch: Go back says terug', 'terug' in t and '\nrug' not in t, t)
    session_ok(pw, be, s3, 'nl', width=390, lang='nl', config=ALICE_ONLY)

    # 8. the link was replaced or stopped on another device while this one stayed open: it must not write its old link back
    row = {'user_id': ALICE, 'token': 'ab' * 24, 'ics': 'old', 'prefs': {'time': '18:00', 'min': 75}}
    def change_plan(page, n): per_week(page, n); page.wait_for_timeout(3200)  # the text is stored two and a half seconds after a change
    for what in ('replaced', 'stopped'):
        be = Backend(); seed(be); be.feeds.append(dict(row))
        def s4(page):
            check('%s: the text follows the plan' % what, until(lambda: be.feeds[0]['ics'] != 'old', 12))
            be.feeds = [dict(row, token='cd' * 24, ics='new', prefs={'time': '07:00', 'min': 45})] if what == 'replaced' else []
            change_plan(page, 5)
            if what == 'stopped':
                check('stopped on another device: a change here does not share it again', be.feeds == [], be.feeds); return
            check('replaced on another device: the new link and its times stay', len(be.feeds) == 1 and be.feeds[0]['token'] == 'cd' * 24 and be.feeds[0]['prefs'] == {'time': '07:00', 'min': 45}, be.feeds)
            check('and its text follows the plan from here too', until(lambda: be.feeds[0]['ics'] != 'new', 8), be.feeds[0]['ics'][:40])
            be.feeds[0]['token'] = 'ef' * 24
            page.click('#btn-cal'); page.wait_for_selector('#cal-more'); page.click('#cal-more'); page.wait_for_selector('#cal-link')
            check('the panel reads the link again', 'ef' * 24 in page.input_value('#cal-link'), page.input_value('#cal-link'))
            be.feeds[0]['token'] = '01' * 24
            page.click('#cal-stop'); page.click('#cal-stop-yes')
            check('Stop sharing stops whatever link there is by now', until(lambda: be.feeds == []), be.feeds)
        session_ok(pw, be, s4, what + ' elsewhere', width=390, config=ALICE_ONLY)

    # 9. opened with no signal: the link is read later, not only after the app was closed
    be = Backend(); seed(be); be.feeds.append(dict(row)); be.lost = True
    def s5(page):
        plan_page(page, 'days'); page.click('#btn-cal'); page.wait_for_selector('#cal-file', timeout=15000)  # the client asks a few times before it gives up
        check('no answer: it says so, and a file is still possible', 'not available right now' in page.inner_text('#cal-panel'), page.inner_text('#cal-panel'))
        be.lost = False
        page.evaluate("window.dispatchEvent(new Event('online'))")
        check('with signal again the calendar follows the plan', until(lambda: be.feeds[0]['ics'] != 'old', 12), be.feeds[0]['ics'][:40])
        page.click('#btn-cal'); page.click('#btn-cal')
        check('and the panel has the link', until(lambda: page.locator('#cal-more').count() == 1), page.inner_text('#cal-panel'))
    class Lost(Backend):
        lost = True
        def handle(self, route):
            if self.lost and '/rest/v1/calendar_feeds' in route.request.url and route.request.method != 'OPTIONS': return route.abort('internetdisconnected')
            return Backend.handle(self, route)
    be.__class__ = Lost
    session_ok(pw, be, s5, 'no signal at first', width=390, config=ALICE_ONLY)
done()
