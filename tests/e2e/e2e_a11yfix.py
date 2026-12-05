"""Audit leftovers: the main nav is a nav with aria-current (no half tablist), one h1 per view and a skip link, the Home strip and the days chart
are keyboard-safe, light-mode contrast, 44 px targets, first run without the bottom bar, the miss-a-day choice with its one line, whole-sentence
translations (next day, reps, suggestions), one note entry per exercise, the iPhone status bar, and Train with no plan drawing no empty week."""
import datetime, json
from playwright.sync_api import sync_playwright
from harness import *
from harness import EXTERNAL

TD = datetime.date.today()
D = lambda n: (TD - datetime.timedelta(days=n)).isoformat()
WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

def seed(be, plan=True, sessions=True, intro=True, rotation=False, tpl=None):
    be.docs.append({'path': 'yc', 'data': dict({'app': 'yes-coach', 'schema': 1}, **({'intro_seen': True} if intro else {}))})
    for ex, nm, g in (('bench', 'Bench press', 'Chest'), ('row', 'Row', 'Back')):
        be.docs.append({'path': 'yc/exercises/' + ex, 'data': {'name': nm, 'group': g, 'category': 'strength', 'unit': 'kg', 'better': 'higher'}})
    if plan:
        it = lambda ex, o, r: {'ex': ex, 'order': o, 'sets': 3, 'reps': r, 'target': '', 'target_at': D(0), 'rest_s': 90, 'note': None}
        be.docs.append({'path': 'yc/templates/a', 'data': {'name': 'Push day', 'order': 1, 'kind': 'Push', 'focus': 'Chest', 'weekday': WD[TD.weekday()], 'items': [it('bench', 1, '8 to 12'), it('row', 2, '10 per leg')]}})
        be.docs.append({'path': 'yc/templates/b', 'data': {'name': 'Pull day', 'order': 2, 'kind': 'Pull', 'focus': 'Back', 'weekday': WD[(TD.weekday() + 2) % 7], 'items': [it('row', 1, 'max')]}})
    if rotation:
        be.docs[0]['data']['schedule'] = {'enabled': True, 'mode': 'rotation', 'days': [WD[TD.weekday()], WD[(TD.weekday() + 2) % 7]], 'rotation': ['a', 'b'], 'per_week': 2}
    if sessions:
        for d in (1, 4):
            be.docs.append({'path': 'yc/sessions/' + D(d), 'data': {'date': D(d), 'template': tpl, 'split': 'Push', 'sets': {'bench_1': {'ex': 'bench', 'n': 1, 'kind': 'work', 'reps': 8, 'load': 60, 'done': True, 'at': 1}}}})

# contrast of two css colours, in the page
CR = """([a, b]) => { const c = (s) => { const x = document.createElement('i'); x.style.color = s; document.body.append(x); const m = getComputedStyle(x).color.match(/[\\d.]+/g).map(Number); x.remove(); return m; };
  const L = (m) => { const f = m.slice(0, 3).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]; };
  const x = L(c(a)), y = L(c(b)); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }"""

server = serve()
try:
    with sync_playwright() as pw:
        # ---- nav, headings, skip link, Home, charts, targets
        be = Backend(); seed(be)
        def main(page):
            page.wait_for_selector('text=Start Push day', timeout=8000)
            check('A-07: the main nav is a nav, not a tablist', page.evaluate("document.querySelector('#tabs-nav').tagName") == 'NAV' and page.locator('[role=tablist], [role=tab]').count() == 0)
            check('A-07: Train is the current page', page.get_attribute('#tab-train', 'aria-current') == 'page' and page.locator('#tabs-nav [aria-current=page]').count() == 1)
            for tab, name in (('plan', 'Plan'), ('progress', 'Progress'), ('food', 'Food'), ('settings', 'More'), ('train', 'Train')):
                page.click('#tab-' + tab); page.wait_for_timeout(250)
                hs = page.evaluate("[...document.querySelectorAll('h1')].filter((e) => e.checkVisibility()).map((e) => e.textContent.trim())")
                check('A-07: %s has one h1' % tab, len(hs) == 1 and hs[0] == name, hs)
                check('A-07: only %s is current' % tab, page.get_attribute('#tab-' + tab, 'aria-current') == 'page' and page.locator('#tabs-nav [aria-current=page]').count() == 1)
            page.click('#tab-settings'); page.click('#more-exercises'); page.wait_for_timeout(250)
            check('A-07: Exercises, reached from More, has an h1 too', page.inner_text('#page-h1') == 'Exercises' and page.evaluate("[...document.querySelectorAll('h1')].filter((e) => e.checkVisibility()).length") == 1)
            check('A-07: a skip link comes first and leads to the main content', page.evaluate("document.querySelector('a.skip-link') === document.body.querySelector('a, button, input')"))
            page.evaluate("window.scrollTo(0, 0); document.body.tabIndex = -1; document.body.focus()"); page.keyboard.press('Tab'); page.wait_for_timeout(100)
            check('A-07: the first Tab lands on it', page.evaluate("document.activeElement.id") == 'skip-link' and page.evaluate("document.activeElement.getBoundingClientRect().top >= 0"))
            page.keyboard.press('Enter'); page.wait_for_timeout(100)
            check('A-07: Enter moves focus into the content', page.evaluate("document.activeElement.id") == 'main')
            # the days chart: focusable cells are not inside an image
            page.click('#tab-progress'); page.wait_for_selector('#p-days svg', timeout=8000)
            # light colours
            page.evaluate("document.documentElement.dataset.theme = 'light'")
            check('A-05: the green badge is 4.5:1 on its tint in light mode', page.evaluate("""() => { const g = getComputedStyle(document.documentElement).getPropertyValue('--good').trim(); const x = document.createElement('i'); x.style.color = 'color-mix(in srgb, ' + g + ' 14%, #ffffff)'; document.body.append(x); const t = getComputedStyle(x).color; x.remove(); return [g, t]; }""") and page.evaluate(CR, [page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--good').trim()"), 'rgb(220, 232, 226)']) >= 4.5)
        errs = session(pw, be, ALICE, main, width=390); check('no page errors (nav)', not errs, errs)
        be = Backend(); seed(be, tpl='a')
        def chart(page):
            page.click('#tab-progress'); page.wait_for_selector('#p-days svg', timeout=8000)
            check('A-06: the days chart is a group, so its focusable days are not inside an image', page.locator('#p-days svg[role=img]').count() == 0 and page.locator('#p-days svg[role=group] [tabindex="0"]').count() >= 1)
        errs = session(pw, be, ALICE, chart, width=390); check('no page errors (chart)', not errs, errs)

        def home(page):
            page.click('#mark'); page.wait_for_selector('.hm-shots', state='visible', timeout=5000)
            page.evaluate("document.documentElement.dataset.theme = 'light'")
            check('A-04: the screenshots do not scroll sideways, so there is nothing to reach by keyboard', page.evaluate("(() => { const e = document.querySelector('.hm-shots'); return e.scrollWidth <= e.clientWidth + 1; })()"))
            col = page.evaluate("getComputedStyle(document.querySelector('.hm-h span:last-child')).color")
            check('A-04: the orange hero line meets 3:1 in light mode', page.evaluate(CR, [col, '#ffffff']) >= 3, col)
            check('A-07: Home keeps its own h1 only', page.evaluate("[...document.querySelectorAll('h1')].filter((e) => e.checkVisibility()).length") == 1 and page.evaluate("[...document.querySelectorAll('h1')].filter((e) => e.checkVisibility()).every((e) => e.classList.contains('hm-h'))") and page.is_visible('#hm-brand'))
        errs = session(pw, be, ALICE, home, width=390, home=True); check('no page errors (home)', not errs, errs)

        be = Backend(); seed(be)
        def targets(page):
            page.wait_for_selector('text=Start Push day', timeout=8000)
            page.click('text=Start Push day'); page.wait_for_selector('#sess-chips', state='attached'); page.wait_for_timeout(400)
            r = page.evaluate("(() => { const b = document.querySelector('#sb-date').getBoundingClientRect(); const i = document.querySelector('#f-bench_1-reps').getBoundingClientRect(); return [b.height, i.width, i.height]; })()")
            check('S-08: the workout date chip is 44 px high', r[0] >= 44, r)
            check('S-08: the reps number is 44 px wide', r[1] >= 44 and r[2] >= 44, r)
            # T-06: one note entry per exercise, and both notes stay reachable
            ex = page.locator('.ex').first
            check('T-06: one note button per exercise, no second link', ex.get_by_role('button', name='Note about Bench press').count() == 1 and page.locator('.ex-stick-add').count() == 0)
            check('T-06: and no pencil icon', '✎' not in page.inner_text('.ex'))
            ex.get_by_role('button', name='Note about Bench press').click()
            check('T-06: it asks which note', page.locator('.ex-note-pick').first.is_visible() and 'this workout' in page.inner_text('.ex-note-pick').lower() and 'every workout' in page.inner_text('.ex-note-pick').lower())
            ex.get_by_role('button', name='this workout only').click(); page.wait_for_timeout(200)
            check('T-06: This workout opens the note of this workout', page.evaluate("document.activeElement.id") == 'note-bench' and page.is_hidden('.ex-note-pick'))
            ex.get_by_role('button', name='Note about Bench press').first.click()
            ex.get_by_role('button', name='shown in every workout').first.click(); page.wait_for_timeout(200)
            check('T-06: Every workout opens the exercise note', page.evaluate("document.activeElement.id") == 'stick-bench' and page.is_visible('#stick-bench'))
            page.fill('#stick-bench', 'Seat on 4'); page.wait_for_timeout(900)
            check('T-06: it saves', any(d['path'] == 'yc/exercises/bench' and d['data'].get('my_note') == 'Seat on 4' for d in be.docs), [d['data'] for d in be.docs if d['path'] == 'yc/exercises/bench'])
        errs = session(pw, be, ALICE, targets, width=390); check('no page errors (targets)', not errs, errs)

        be = Backend(); seed(be)
        def settings(page):
            page.click('#tab-settings'); page.wait_for_selector('#v-settings', state='visible'); page.wait_for_timeout(500)
            page.evaluate("document.querySelectorAll('.set-body').forEach((b) => { b.hidden = false; })")
            small = page.evaluate("""[...document.querySelectorAll('#v-settings a.link, #v-settings .ed-f input, #v-settings .ed-f select, #v-settings .ysel-btn')].filter((e) => e.offsetParent !== null).map((e) => { const r = e.getBoundingClientRect(); return [e.tagName, (e.textContent || e.id).trim().slice(0, 20), Math.round(r.height)]; }).filter((x) => x[2] < 44)""")
            check('S-08: About you fields and the inline links are 44 px', not small, small)
            check('S-08: the Privacy link exists', page.locator('#v-settings a.link[href="privacy.html"]').count() >= 1)
            # status bar
            check('P-02: iPhone status bar style is set (light page: default)', page.evaluate("document.querySelector('meta[name=apple-mobile-web-app-status-bar-style]').content") == 'default')
        errs = session(pw, be, ALICE, settings, width=390); check('no page errors (settings)', not errs, errs)
        def dark(page):
            check('P-02: dark theme: the status bar is black', page.evaluate("document.querySelector('meta[name=apple-mobile-web-app-status-bar-style]').content") == 'black')
        ctxs = session  # a saved dark choice reaches the head script before the app starts
        be = Backend(); seed(be)
        errs = session(pw, be, ALICE, lambda page: (page.evaluate("localStorage.setItem('yc-theme', '\"dark\"')"), page.reload(), page.wait_for_timeout(600), dark(page)), width=390); check('no page errors (dark)', not errs, errs)

        # ---- G5: Train with no plan
        be = Backend(); seed(be, plan=False, sessions=False)
        def noplan(page):
            page.wait_for_selector('#btn-build', timeout=8000)
            check('G5: no plan: the card says so', 'no training days yet' in page.inner_text('#today-card').lower())
            check('G5: and the week and month are not drawn under it', page.is_hidden('#week') and page.is_hidden('#ahead'))
        errs = session(pw, be, ALICE, noplan, width=390); check('no page errors (no plan)', not errs, errs)

        # ---- F-05: first run. The setup questions are kept when you look at another tab and come back (phone and wide)
        for w in (390, 1100):
            be = Backend(); seed(be, plan=False, sessions=False, intro=False)
            def first(page):
                page.wait_for_selector('#wiz .wz-opt', timeout=8000)
                page.click('#wz-go'); page.wait_for_timeout(250)
                q2 = page.inner_text('#wiz')
                for tab in ('plan', 'food'):
                    page.click('#tab-' + tab); page.wait_for_timeout(300); page.click('#tab-train'); page.wait_for_selector('#wiz .wz-opt'); page.wait_for_timeout(250)
                    check('F-05: a tap on %s and back keeps the question (%d px)' % (tab, w), page.inner_text('#wiz') == q2, [q2[:60], page.inner_text('#wiz')[:60]])
            errs = session(pw, be, ALICE, first, width=w); check('no page errors (first run %d)' % w, not errs, errs)

        # ---- F-15, F-31 in English and German
        be = Backend(); seed(be)
        def plan_en(page):
            page.click('#tab-plan'); page.wait_for_selector('.pw-mode', timeout=8000); page.wait_for_timeout(300)
            check('F-15: the choice is the boxed segment', page.locator('.pw-mode.seg [role=radio]').count() == 2 and page.get_attribute('.pw-mode [aria-checked=true]', 'aria-label') is None)
            n1 = page.inner_text('.pw-mode-note')
            check('F-15: one line says what it does', 'A missed one is skipped' in n1, n1)
            page.click('.pw-mode button:has-text("Move to next day")'); page.wait_for_timeout(500)
            n2 = page.inner_text('.pw-mode-note')
            check('F-15: and it follows the choice', 'moves to your next training day' in n2 and n2 != n1, n2)
        errs = session(pw, be, ALICE, plan_en, width=390); check('no page errors (plan en)', not errs, errs)
        be = Backend(); seed(be, rotation=True, sessions=False)
        def plan_de(page):
            page.click('#tab-plan'); page.wait_for_selector('.pw-mode', timeout=8000); page.wait_for_timeout(500)
            txt = page.inner_text('#editor')
            check('F-31: de: the day header says "als Nächstes", not "next"', ('als nächstes ' + ['mo', 'di', 'mi', 'do', 'fr', 'sa', 'so'][TD.weekday()]) in txt.lower() and ' · next ' not in txt.lower(), txt[:400])
            check('F-31: de: reps ranges, per leg and max are German', '8 bis 12' in txt and '10 pro Bein' in txt and '× max' in txt and '8 to 12' not in txt and 'per leg' not in txt, txt[:600])
            page.click('#tab-settings'); page.click('#more-exercises'); page.wait_for_selector('#xr-note', timeout=8000); page.wait_for_timeout(500)
            note = page.inner_text('#xr-note')
            check('F-31: de: suggestions sentence is grammatical', 'deinem Plan' in note or 'deinen letzten 4 Wochen' in note, note)
        errs = session(pw, be, ALICE, plan_de, width=390, lang='de'); check('no page errors (plan de)', not errs, errs)

        # ---- S-10: the privacy page names things as the app does
        priv = open(REPO + '/privacy.html', encoding='utf-8').read()
        check('S-10: privacy.html: More, Delete my account', 'More, Delete my account' in priv and 'Settings, Delete my account' not in priv)
        check('S-10: privacy.html: More, Strava and More, Connected AI apps', 'under More, Strava' in priv and 'in More, Connected AI apps' in priv and 'Settings, Strava' not in priv)
        de = json.load(open(REPO + '/i18n/de.json', encoding='utf-8'))
        check('S-10: German dictionary has the new sentences', 'Mehr, Mein Konto löschen' in de.get('More, Delete my account removes your account and all your data for good, including the tickets you sent. You can download a full backup first.', ''))
finally:
    server.terminate()
check('nothing left the machine', not EXTERNAL, EXTERNAL[:3])
done()
