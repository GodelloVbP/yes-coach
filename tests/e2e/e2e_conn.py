"""Connected AI apps: the same app connected again is one row with its number of connections; Remove old keeps the newest, Disconnect removes
all of them. The row of the AI in use is marked. The plan control after a workout has equal options and both are explained. The section is
in groups, each under its own label, and a chosen AI that is not connected says so."""
from harness import *

def seed(be):
    seed_root(be)
    be.grants = [{'client': {'id': 'c%d' % i, 'name': 'Claude', 'uri': 'https://claude.ai'}, 'scopes': ['openid'], 'granted_at': '2026-11-2%d' % i} for i in range(5)] + \
                [{'client': {'id': 'x1', 'name': 'Other AI', 'uri': 'https://other.example'}, 'scopes': ['openid'], 'granted_at': '2026-11-10'}]

def open_conn(page):
    page.goto(BASE); page.wait_for_selector('#tab-settings', timeout=8000); page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
    open_fold(page, '#conn-list')
    page.wait_for_selector('#conn-list .conn-row', timeout=6000); page.wait_for_timeout(300)

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        page.set_viewport_size({'width': 390, 'height': 844}); open_conn(page)
        rows = page.locator('#conn-list .conn-row')
        check('two rows for six grants: one per app', rows.count() == 2, rows.count())
        check('the repeated app says how many connections', '5 connections' in rows.first.inner_text(), rows.first.inner_text())
        check('and offers to remove the old ones', page.get_by_role('button', name='Remove the 4 older connections of Claude and keep the newest').count() == 1)
        check('the single app has only Disconnect', rows.nth(1).locator('button').count() == 1)
        check('the Claude row is marked In use (Claude is the default AI)', 'In use' in rows.first.text_content() and 'In use' not in rows.nth(1).text_content(), [rows.nth(i).text_content() for i in (0, 1)])
        labels = [t.strip().lower() for t in page.locator('#conn .conn-sub').all_text_contents()]
        check('four groups in order: the AI, what is connected, after a workout, connecting', labels == ['your ai app', 'connected', 'after a workout', 'connect an ai'], labels)
        check('the actions sit to the right of the name, on the same line when there is room', rows.nth(1).get_by_role('button', name='Disconnect Other AI').bounding_box()['x'] > 250)
        check('nothing says the chosen AI is missing: Claude is connected', page.is_hidden('#conn-ai-state'))
        check('the equal-width choice: both options the same width', abs(page.locator('#claude-plan .seg-b').nth(0).bounding_box()['width'] - page.locator('#claude-plan .seg-b').nth(1).bounding_box()['width']) < 2)
        check('neither option wraps onto two lines', all(page.locator('#claude-plan .seg-b').nth(i).bounding_box()['height'] < 60 for i in (0, 1)))
        note = page.inner_text('#claude-plan-note')
        check('both options are explained', 'waits for your yes' in note and 'tells you what it changed' in note, note)
        page.get_by_role('button', name='Remove the 4 older connections of Claude and keep the newest').click()
        check('the 4 older ones are revoked', until(lambda: sorted(c[1] for c in be.calls if c[0] == 'revoke') == ['c0', 'c1', 'c2', 'c3']), be.calls)
        check('the newest stays', sorted(g['client']['id'] for g in be.grants) == ['c4', 'x1'], [g['client']['id'] for g in be.grants])
        check('the row now has one connection and no Remove button', until(lambda: '5 connections' not in page.inner_text('#conn-list') and page.get_by_role('button', name='Remove the 4 older connections of Claude and keep the newest').count() == 0))
        check('it says what happened', 'removed. The newest stays.' in page.inner_text('#conn-state'), page.inner_text('#conn-state'))
    session_ok(pw, be, s1, width=390)

    be = Backend(); seed(be)
    def s2(page):
        page.set_viewport_size({'width': 390, 'height': 844}); open_conn(page)
        page.get_by_role('button', name='Disconnect Claude').click()
        check('Disconnect removes all five of that app', until(lambda: sorted(g['client']['id'] for g in be.grants) == ['x1']), [g['client']['id'] for g in be.grants])
        check('and leaves the other app', until(lambda: 'Other AI' in page.inner_text('#conn-list') and 'Claude' not in page.inner_text('#conn-list')), page.inner_text('#conn-list'))
    session_ok(pw, be, s2, 'disconnect', width=390)

    # ---- ChatGPT chosen, only Claude connected: the line under the choice says so, nothing is marked In use, and the after-workout group stays
    be = Backend(); seed_root(be, settings={'ai': 'chatgpt'}); be.grants = [{'client': {'id': 'c1', 'name': 'Claude', 'uri': 'https://claude.ai'}, 'scopes': ['openid'], 'granted_at': '2026-11-20'}]
    def s4(page):
        page.set_viewport_size({'width': 390, 'height': 844}); open_conn(page)
        check('the line under the choice says ChatGPT is not connected', until(lambda: page.is_visible('#conn-ai-state') and page.inner_text('#conn-ai-state') == 'ChatGPT is not connected yet.'), page.inner_text('#conn-ai-state'))
        check('the Claude row is not In use', 'In use' not in page.text_content('#conn-list'), page.text_content('#conn-list'))
        check('the after-workout group shows with the ChatGPT wording', page.is_visible('#conn-after') and page.inner_text('#conn-ask-text') == 'Ask to send it to ChatGPT', page.inner_text('#conn-ask-text'))
        page.click('#ai-app .seg-b[data-ai="claude"]')
        check('choosing Claude: the line goes and the row is In use', until(lambda: page.is_hidden('#conn-ai-state') and 'In use' in page.text_content('#conn-list')), page.text_content('#conn-list'))
    session_ok(pw, be, s4, 'chosen not connected', width=390)

    # ---- nothing connected: no after-workout group and no missing line (the list already says None connected)
    be = Backend(); seed_root(be, settings={'ai': 'chatgpt'}); be.grants = []
    def s5(page):
        page.goto(BASE); page.wait_for_selector('#tab-settings', timeout=8000); page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
        open_fold(page, '#conn-list'); until(lambda: 'None connected' in page.inner_text('#conn-list'))
        check('none connected: the after-workout group is hidden', page.is_hidden('#conn-after'))
        check('and there is no separate missing line', page.is_hidden('#conn-ai-state'))
    session_ok(pw, be, s5, 'none connected', width=390)

    be = Backend(); seed(be)
    def s3(page):
        page.set_viewport_size({'width': 390, 'height': 844}); open_conn(page)
        low = page.inner_text('#conn-list').lower()
        check('Dutch: translated', 'verbindingen' in low and 'oude' in low, low)
    session_ok(pw, be, s3, 'nl', width=390, lang='nl')
done()
