"""Body weight on Progress: log today's weight (comma or dot), a second entry the same day replaces it, edit and delete a past entry, the chart and the
4-week change, the empty state, About you and protein per kg follow the latest entry, a weight changed in About you is today's entry, the text for an AI
lists recent weights, a backup carries them, and an entry made with no signal is kept and sent when the signal is back."""
import datetime, json
from playwright.sync_api import sync_playwright
from harness import *
from harness import EXTERNAL

TODAY = datetime.date.today()
D = lambda n: (TODAY - datetime.timedelta(days=n)).isoformat()

def seed(be, weights=(), profile=None):
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True, 'settings': {'show_kcal': True},
                                           'profile': profile or {'age': 35, 'height_cm': 180, 'weight_kg': 70, 'sex': 'male'}}})
    for n, kg in weights: be.docs.append({'path': 'yc/body/' + D(n), 'data': {'kg': kg}})

def doc(be, path): return next((d['data'] for d in be.docs if d['path'] == path), None)
def root(be): return doc(be, 'yc') or {}

def open_progress(page):
    page.click('#tab-progress'); page.wait_for_selector('#p-body-sec', state='visible', timeout=8000)

def log(page, value):
    page.fill('#bw-kg', value); page.click('#bw-save')

server = serve()
try:
    with sync_playwright() as pw:
        # ---- empty: one line inviting the first entry; logging, replacing, the profile follows
        be = Backend(); seed(be)
        def first(page):
            open_progress(page)
            check('empty: the card shows with no workouts logged too', vis(page, '#bw-form') and 'Nothing logged yet' in page.inner_text('#take'))
            check('empty: one line inviting the first entry', page.inner_text('#bw-note').strip() == 'Log your weight here to see how it changes.', page.inner_text('#bw-note'))
            check('empty: no chart, stats or list', not vis(page, '#bw-chart') and not vis(page, '#bw-stats') and not vis(page, '#bw-all'))
            check('the field is for today', page.inner_text('#bw-lab').lower().startswith("today's weight"), page.inner_text('#bw-lab'))
            log(page, '12')
            check('out of range: refused with the range', 'between 25 and 400 kg' in page.inner_text('#bw-msg') and doc(be, 'yc/body/' + D(0)) is None, page.inner_text('#bw-msg'))
            log(page, 'abc')
            check('not a number: refused', 'between 25 and 400 kg' in page.inner_text('#bw-msg'))
            log(page, '82,4')
            check('a comma works: saved as 82.4 kg for today', until(lambda: doc(be, 'yc/body/' + D(0)) == {'kg': 82.4}), doc(be, 'yc/body/' + D(0)))
            check('it says so', page.inner_text('#bw-msg').strip() == 'Saved for today.', page.inner_text('#bw-msg'))
            check('About you follows the latest entry', until(lambda: root(be).get('profile', {}).get('weight_kg') == 82.4), root(be).get('profile'))
            check('and the other About you fields stay', root(be)['profile'].get('age') == 35 and root(be)['profile'].get('height_cm') == 180)
            check('the stat shows the latest', until(lambda: '82.4' in page.inner_text('#bw-stats')) and 'today' in page.inner_text('#bw-stats').lower(), page.inner_text('#bw-stats'))
            check('one entry: no chart yet, and it says why', not vis(page, '#bw-chart') and 'chart needs two' in page.inner_text('#bw-note'), page.inner_text('#bw-note'))
            check('the field keeps today\'s weight', page.input_value('#bw-kg') == '82.4', page.input_value('#bw-kg'))
            log(page, '81.9')
            check('a second entry the same day replaces it', until(lambda: doc(be, 'yc/body/' + D(0)) == {'kg': 81.9}) and len([d for d in be.docs if d['path'].startswith('yc/body/')]) == 1)
            check('and About you follows', until(lambda: root(be)['profile'].get('weight_kg') == 81.9))
            page.click('#bw-all > summary')
            check('the list has one row', page.locator('#bw-list li').count() == 1 and '81.9 kg' in page.inner_text('#bw-list'), page.inner_text('#bw-list'))
            # protein per kg on Food uses it: 81.9 kg x 1.6 g, no goal
            page.click('#tab-food'); page.wait_for_selector('#fd-sug', state='attached')
            sug = lambda: page.text_content('#fd-sug') or ''
            check('the suggested protein uses the logged weight', until(lambda: '130 g protein a day' in sug()), sug())
            # About you shows it, and a weight changed there is today's entry
            page.click('#tab-settings'); page.wait_for_selector('#me-weight_kg', state='attached', timeout=6000)
            if not page.locator('#me-weight_kg').is_visible():
                page.locator('#v-settings section.fold').filter(has=page.locator('#me-fields')).locator('.set-tog').click()
            page.wait_for_selector('#me-weight_kg', state='visible')
            check('About you shows the logged weight', page.input_value('#me-weight_kg') == '81.9', page.input_value('#me-weight_kg'))
            page.fill('#me-weight_kg', '80.5')
            check('a weight changed in About you is today\'s entry', until(lambda: doc(be, 'yc/body/' + D(0)) == {'kg': 80.5}), doc(be, 'yc/body/' + D(0)))
            page.fill('#me-height_cm', '181')
            page.wait_for_timeout(900)
            check('changing another field adds no entry', len([d for d in be.docs if d['path'].startswith('yc/body/')]) == 1 and doc(be, 'yc/body/' + D(0)) == {'kg': 80.5})
        errs = session(pw, be, ALICE, first, width=390); check('no page errors (first entries)', not errs, errs)

        # ---- a history: chart, 4-week change, edit and delete a past entry, Undo
        be = Backend(); seed(be, weights=[(60, 86.0), (40, 85.0), (28, 84.0), (14, 83.2), (7, 82.6), (2, 82.0)], profile={'age': 35, 'height_cm': 180, 'weight_kg': 82, 'goal': 'lose'})
        def history(page):
            open_progress(page)
            check('the chart is drawn with d3 like the other Progress charts', until(lambda: page.locator('#bw-chart svg path').count() >= 1, 10))
            check('the period follows the Progress filter (1M: four points)', page.locator('#bw-chart svg g:not(.focus) > circle').count() == 4, page.locator('#bw-chart svg g:not(.focus) > circle').count())
            st = page.inner_text('#bw-stats')
            check('the latest value and its date', '82' in st and 'latest' in st.lower(), st)
            check('the change over 4 weeks', '−2' in st and 'past 4 weeks' in st.lower(), st)
            check('no workouts: the period shows, the body parts do not', vis(page, '#prange') and not vis(page, '#ptabs'))
            check('the chart has a text alternative', 'Body weight' in (page.get_attribute('#bw-chart svg', 'aria-label') or ''))
            page.locator('#prange .seg-b', has_text='3M').click()
            check('3M shows all six', until(lambda: page.locator('#bw-chart svg g:not(.focus) > circle').count() == 6), page.locator('#bw-chart svg g:not(.focus) > circle').count())
            page.click('#bw-all > summary')
            rows = page.locator('#bw-list li')
            check('all entries, newest first', rows.count() == 6 and rows.first.get_attribute('data-date') == D(2))
            # edit a past entry
            page.locator('#bw-list li[data-date="%s"] .bw-edit' % D(14)).click()
            check('edit: the field is for that day, with its value', 'weight on' in page.inner_text('#bw-lab').lower() and page.input_value('#bw-kg') == '83.2' and vis(page, '#bw-cancel'), page.inner_text('#bw-lab'))
            log(page, '83.5')
            check('edit: that day is changed, no new entry', until(lambda: doc(be, 'yc/body/' + D(14)) == {'kg': 83.5}) and doc(be, 'yc/body/' + D(0)) is None)
            check('edit: back to today after saving', page.inner_text('#bw-lab').lower().startswith("today's") and not vis(page, '#bw-cancel'))
            check('a past entry does not change About you (the latest is newer)', root(be)['profile'].get('weight_kg') == 82)
            # cancel an edit
            page.locator('#bw-list li[data-date="%s"] .bw-edit' % D(7)).click()
            page.click('#bw-cancel')
            check('cancel: back to today, empty field', page.inner_text('#bw-lab').lower().startswith("today's") and page.input_value('#bw-kg') == '')
            # delete the latest: About you follows the one before
            page.locator('#bw-list li[data-date="%s"] .bw-del' % D(2)).click()
            check('delete: the entry is gone', until(lambda: doc(be, 'yc/body/' + D(2)) is None) and page.locator('#bw-list li').count() == 5)
            check('delete: About you takes the latest that is left', until(lambda: root(be)['profile'].get('weight_kg') == 82.6), root(be)['profile'])
            check('delete: with Undo', vis(page, '#toast-undo') and 'removed' in page.inner_text('#toast-text'), page.inner_text('#toast-text'))
            page.click('#toast-undo')
            check('Undo puts it back', until(lambda: doc(be, 'yc/body/' + D(2)) == {'kg': 82.0}) and until(lambda: root(be)['profile'].get('weight_kg') == 82))
            # the text for an AI review
            page.click('#tab-settings'); page.wait_for_selector('#ex-out', state='attached', timeout=8000)
            until(lambda: 'Body weight' in (page.evaluate("document.querySelector('#ex-out').value") or ''), 5)
            text = page.evaluate("document.querySelector('#ex-out').value") or ''
            check('the AI text has a body weight part', '## Body weight' in text and '- Latest 82 kg on ' + D(2) in text and 'since ' + D(28) in text, text[text.find('## Body'):text.find('## Body') + 400])
            check('with recent weights (past 12 weeks)', D(60) in text and D(7) + ' 82.6' in text and '(kg)' in text)
            # the backup carries the log
            bk = page.evaluate("""() => new Promise((ok) => { const orig = URL.createObjectURL; URL.createObjectURL = (b) => { b.text().then(ok); return orig.call(URL, b); }; document.querySelector('#ex-json').click(); })""")
            data = json.loads(bk)
            check('Full backup includes the body weights', len(data.get('body', {})) == 6 and data['body'][D(2)] == {'kg': 82.0}, list(data.get('body', {}))[:3])
        errs = session(pw, be, ALICE, history, width=1000); check('no page errors (history)', not errs, errs)

        # ---- offline: the entry is kept on the phone and sent when the signal is back
        be = Backend(); seed(be)
        def offline(page):
            ctx = page.context
            open_progress(page)
            off = lambda r: r.abort('internetdisconnected')
            ctx.set_offline(True); ctx.route(SUPA + '/**', off)
            log(page, '79.3')
            check('offline: it shows at once', until(lambda: '79.3' in page.inner_text('#bw-stats')))
            check('offline: kept in the outbox', until(lambda: page.evaluate("window.YC_OUTBOX()") >= 1) and doc(be, 'yc/body/' + D(0)) is None)
            check('offline: kept on this phone', 'yc/body/' + D(0) in (page.evaluate("Object.keys(localStorage).filter((k) => k.startsWith('yc-outbox-')).map((k) => localStorage.getItem(k)).join()") or ''))
            ctx.unroute(SUPA + '/**', off); ctx.set_offline(False)
            page.evaluate("window.dispatchEvent(new Event('online'))")
            check('back online: the entry is sent', until(lambda: doc(be, 'yc/body/' + D(0)) == {'kg': 79.3}, 15))
            check('and About you with it', until(lambda: root(be).get('profile', {}).get('weight_kg') == 79.3, 10), root(be).get('profile'))
            check('the outbox is empty', until(lambda: page.evaluate("window.YC_OUTBOX()") == 0))
        errs = session(pw, be, ALICE, offline, width=390); check('no page errors (offline)', not errs, errs)

        # ---- German: the card is translated
        be = Backend(); seed(be, weights=[(30, 80.0), (1, 79.0)])
        def german(page):
            open_progress(page)
            until(lambda: page.locator('#bw-chart svg').count() >= 1, 10)
            txt = page.inner_text('#p-body-sec')
            check('de: heading and field are German', 'Körpergewicht'.upper() in txt.upper() and 'today' not in txt.lower() and 'latest' not in txt.lower(), txt)
        errs = session(pw, be, ALICE, german, width=390, lang='de'); check('no page errors (de)', not errs, errs)
    check('no requests left the machine', not EXTERNAL, EXTERNAL)
finally:
    server.terminate()
done()
