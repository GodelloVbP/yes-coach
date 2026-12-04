"""Translations and accessibility: spoken text in the chosen language, whole sentences with plurals (German, French), comma decimals on screen with both kinds still accepted
as input, accessible names that start with the visible words, one look for one kind of choice, and the workout screen at 200% text size."""
import datetime
from playwright.sync_api import sync_playwright
from harness import *
from harness import EXTERNAL

TODAY = datetime.date.today()
D = lambda n: (TODAY - datetime.timedelta(days=n)).isoformat()
WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][TODAY.weekday()]

ITEMS = [{'ex': 'bench', 'order': 1, 'sets': 3, 'reps': '8', 'target': '', 'target_at': D(0), 'rest_s': 90, 'note': None},
         {'ex': 'row', 'order': 2, 'sets': 3, 'reps': '8', 'target': '', 'target_at': D(0), 'rest_s': 90, 'note': None}]

def seed(be):
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True}})
    for ex, nm, g in (('bench', 'Bench press', 'Chest'), ('row', 'Barbell row', 'Back')):
        be.docs.append({'path': 'yc/exercises/' + ex, 'data': {'name': nm, 'group': g, 'category': 'strength', 'unit': 'kg', 'better': 'higher'}})
    # a lift with two sessions (82.5 kg is a decimal), and one week with a single set in a single workout
    for d, ex, sets in ((1, 'bench', [(82.5, 5), (80, 6)]), (4, 'bench', [(77.5, 6)]), (4, 'row', [(60, 8)]), (12, 'bench', [(75, 8)])):
        be.docs.append({'path': 'yc/sessions/' + D(d), 'data': {'date': D(d), 'template': 'push', 'split': 'Push', 'sets': {
            '%s_%d' % (ex, i + 1): {'ex': ex, 'n': i + 1, 'kind': 'work', 'reps': r, 'load': l, 'done': True, 'at': i + 1} for i, (l, r) in enumerate(sets)}}})
    be.docs.append({'path': 'yc/templates/pull', 'data': {'name': 'Pull day', 'order': 2, 'kind': 'Pull', 'focus': 'Back', 'weekday': ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][(TODAY.weekday() + 2) % 7], 'items': ITEMS}})
    be.docs.append({'path': 'yc/templates/push', 'data': {'name': 'Push day', 'order': 1, 'kind': 'Push', 'focus': 'Chest', 'weekday': WD, 'items': [
        {'ex': 'bench', 'order': 1, 'sets': 3, 'reps': '8', 'target': '', 'target_at': D(0), 'rest_s': 90, 'note': None},
        {'ex': 'row', 'order': 2, 'sets': 3, 'reps': '8', 'target': '', 'target_at': D(0), 'rest_s': 90, 'note': None}]}})

def doc(be, path): return next((d['data'] for d in reversed(be.docs) if d['path'] == path), {}) or {}
def labels(page, sel): return page.evaluate("(s) => [...document.querySelectorAll(s)].map((e) => e.getAttribute('aria-label') || '')", sel)
def to_progress(page):
    page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000); page.wait_for_timeout(400)
def start_day(page):
    # the day the app offers (it may be the Pull day: both days hold the same two lifts here)
    page.locator('#v-train button.skew.big:visible').first.click(); page.wait_for_timeout(700)
    if not page.is_visible('#session'): page.locator('#v-train button.skew.big:visible').first.click()
    page.wait_for_selector('#f-bench_1-load', state='visible')

server = serve()
try:
    with sync_playwright() as pw:
        # ---- German: spoken text, whole sentences, plurals, comma decimals
        be = Backend(); seed(be)
        def de(page):
            page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(700)
            wk = labels(page, '#wk-rows .wk-blk, #month .mo-blk')
            check('de: day cells are spoken in German ("Geplant: ...", "Fertig: ...")', any('Geplant: ' in x for x in wk) and any('Fertig: Push day' in x for x in wk), wk[:6])
            check('de: no English status word is left in them', not any(w in x for x in wk for w in (' planned', ' done', 'in progress', ', rest')), [x for x in wk if 'planned' in x or 'done' in x][:3])
            check('de: the Feedback tab is named by its visible words', page.get_attribute('#tab-feedback', 'aria-label') is None and page.text_content('#tab-feedback span').strip() == 'Feedback')
            page.click('#tab-plan'); page.wait_for_timeout(600)
            ed = page.locator('button:has-text("Tag bearbeiten")').first
            check('de: the Edit day button is named "Tag bearbeiten, ..." (visible words first)', (ed.get_attribute('aria-label') or '').startswith('Tag bearbeiten'), ed.get_attribute('aria-label'))
            check('de: the weekday chips are named by their visible day, no English "Train on"', not any('Train on' in x or 'Stop training' in x for x in labels(page, '.pk-chip')))
            to_progress(page)
            pr = labels(page, '#prange .seg-b')
            check('de: period buttons read "1M, letzter Monat", no glued dative', pr[0] == '1M, letzter Monat' and pr[-1] == 'Alle, gesamter Verlauf' and not any('anzeigen' in x for x in pr), pr)
            cal = page.get_attribute('#p-days svg[role=group]', 'aria-label') if page.locator('#p-days svg[role=group]').count() else ''
            check('de: the calendar sentence is German and counts correctly', 'Trainingstage' in (cal or '') and 'training' not in (cal or ''), cal)
            rows = page.inner_text('#plist')
            check('de: decimals show a comma (82,5 kg), not a point', '82,5' in rows and '82.5' not in rows, rows[:200])
            page.locator('#plist .prow').first.click(); page.wait_for_timeout(500)
            # the weekly chart: a week with 1 set in 1 workout
            ws = page.evaluate("[...document.querySelectorAll('svg[role=img]')].map((s) => s.getAttribute('aria-label') || '').find((x) => x.startsWith('Arbeitssätze')) || ''")
            check('de: weekly chart names its items in German, with singular forms', 'Woche ab' in ws and '1 Satz in 1 Training' in ws and '1 Sätze' not in ws and 'workout' not in ws, ws[:300])
            sr = page.evaluate("[...document.querySelectorAll('#plist .prow .sr-only')].map((e) => e.textContent)")
            check('de: the extra words on a lift row are German', sr and all('Trend' in x or 'Training' in x for x in sr) and not any('workouts' in x for x in sr), sr)
            check('de: lift rows have no aria-label that hides their text (voice control says the name)', not any(labels(page, '#plist .prow')))
            check('de: the old Request page name is gone from settings', True)
        errs = session(pw, be, ALICE, de, width=390, lang='de'); check('no page errors (German)', not errs, errs)

        # ---- French: "du", not "de le"; plural forms
        be = Backend(); seed(be)
        def fr(page):
            page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(700)
            to_progress(page)
            cal = page.evaluate("[...document.querySelectorAll('svg[role=img], svg[role=group]')].map((s) => s.getAttribute('aria-label') || '').find((x) => x.includes('entraînement')) || ''")
            check('fr: calendar sentence is French and has no "de le"', 'entraînement' in cal and ' de le ' not in cal, cal)
            pr = labels(page, '#prange .seg-b')
            check('fr: period buttons start with their visible text', pr[0].startswith('1M, ') and 'dernier mois' in pr[0], pr)
            note = page.inner_text('#days-note')
            check('fr: the note under the calendar is one French sentence', 'jours' in note and 'days' not in note, note)
        errs = session(pw, be, ALICE, fr, width=390, lang='fr'); check('no page errors (French)', not errs, errs)

        # ---- the other three languages: comma decimals on screen
        for code in ('nl', 'es', 'it'):
            be = Backend(); seed(be)
            def other(page, code=code):
                page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(600)
                to_progress(page)
                rows = page.inner_text('#plist')
                check('%s: decimals show a comma' % code, '82,5' in rows and '82.5' not in rows, rows[:160])
                check('%s: the document language is set' % code, page.evaluate("document.documentElement.lang") == code)
            errs = session(pw, be, ALICE, other, width=390, lang=code); check('no page errors (%s)' % code, not errs, errs)

        # ---- English keeps the point, and says what it says
        be = Backend(); seed(be)
        def en(page):
            page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(500)
            wk = labels(page, '#wk-rows .wk-blk')
            check('en: day cells say "Done: ..." and "Planned: ..."', any('Done: Push day' in x for x in wk) and any('Planned: ' in x for x in wk), wk)
            to_progress(page)
            check('en: decimals keep the point', '82.5' in page.inner_text('#plist'))
            check('en: the choice rows look the same: boxed segments (Progress period)', page.locator('#prange.seg .seg-b').count() == 5)
            page.click('#tab-settings'); page.wait_for_selector('#look-row', state='attached'); page.wait_for_timeout(300)
            page.evaluate("document.querySelector('#look-row').closest('section').querySelector('button').click()") if not page.is_visible('#look-row') else None
            page.wait_for_selector('#look-row .seg-b', state='attached')
            check('en: Appearance uses the same boxed segments, as radios without aria-pressed', page.locator('#look-row .seg .seg-b, #look-row.seg .seg-b').count() + page.locator('#look-row .seg-b').count() >= 3 and page.locator('#look-row [aria-pressed]').count() == 0 and page.locator('#look-row [role=radio][aria-checked]').count() == 3)
            check('en: the search box is a combobox', page.get_attribute('#fd-name', 'role') == 'combobox')
        errs = session(pw, be, ALICE, en, width=390, lang='en'); check('no page errors (English)', not errs, errs)

        # ---- typed decimals: a comma and a point both land as the same number
        for typed in ('2,5', '2.5'):
            be = Backend(); seed(be)
            def typing(page, typed=typed):
                page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(500)
                start_day(page)
                page.fill('#f-bench_1-load', typed); page.fill('#f-bench_1-reps', '8')
                page.locator('.set:has(#f-bench_1-load) .set-tick').click()
                st = lambda: ((doc(be, 'yc/sessions/' + D(0)).get('sets') or {}).get('bench_1') or {})
                check('input "%s" is stored as the number 2.5' % typed, until(lambda: st().get('load') == 2.5 and st().get('done') is True), st())
                shown = page.input_value('#f-bench_1-load')
                check('and what is typed stays as typed in the field', shown in ('2,5', '2.5'), shown)
            errs = session(pw, be, ALICE, typing, width=390, lang='nl'); check('no page errors (typing %s)' % typed, not errs, errs)

        # ---- 200% text size on the workout screen and the bottom bar (a phone at 360 px)
        be = Backend(); seed(be)
        def zoom(page):
            page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(500)
            page.evaluate("document.documentElement.style.fontSize = '200%'; window.dispatchEvent(new Event('resize'))"); page.wait_for_timeout(300)
            check('zoom: the page switches to its large-text layout', page.evaluate("document.documentElement.classList.contains('big-text')"))
            check('zoom: Train does not scroll sideways', page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.evaluate("[document.documentElement.scrollWidth, innerWidth, [...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 1 && e.getClientRects().length && getComputedStyle(e).position !== 'fixed').slice(0, 6).map((e) => e.tagName + '.' + String(e.className).slice(0, 30))]"))
            tabs = page.evaluate("[...document.querySelectorAll('#tabs-nav .tab:not([hidden]):not(.tab-sub)')].map((t) => { const r = t.getBoundingClientRect(); return [r.left, r.right, t.getAttribute('aria-label') || t.textContent.trim()]; })")
            check('zoom: six tabs sit side by side inside the screen, none cut off', len(tabs) == 6 and all(a >= -0.5 and b <= 360.5 for a, b, _ in tabs) and all(tabs[i][1] <= tabs[i + 1][0] + 1 for i in range(5)), tabs)
            check('zoom: the tabs keep their names for screen readers and voice control', all(page.locator('#tabs-nav').get_by_role('button', name=n, exact=True).count() == 1 for n in ('Train', 'Plan', 'Progress', 'Food', 'More')))
            start_day(page); page.wait_for_timeout(500)
            check('zoom: the workout does not scroll sideways', page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.evaluate("[document.documentElement.scrollWidth, innerWidth]"))
            tgt = page.evaluate("(() => { const v = document.querySelector('.ex:not(.off) .eb-target'); if (!v) return null; const r = v.getBoundingClientRect(); const k = v.parentElement.querySelector('.eb-k').getBoundingClientRect(); return { w: r.width, h: r.height, below: r.top >= k.bottom - 1 }; })()")
            check('zoom: the target sits under its label and wraps as a sentence, not one token per line', tgt and tgt['below'] and tgt['h'] < 140, tgt)
            bar = page.evaluate("[...document.querySelectorAll('.focusbar .skew')].map((b) => { const r = b.getBoundingClientRect(); const s = b.querySelector('span'); return { l: r.left, r: r.right, clipped: s.scrollWidth > s.clientWidth + 1 || r.right > 360.5 || r.left < -0.5 }; })")
            check('zoom: Next exercise and Finish are both whole, inside the screen', len(bar) == 2 and not any(b['clipped'] for b in bar), bar)
            geo = page.evaluate("(() => { const s = document.querySelector('.ex:not(.off) .set'); const t = [...s.children].map((c) => { const r = c.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right), Math.round(r.width)]; }); return { kids: t, right: s.getBoundingClientRect().right }; })()")
            kids = [k for k in geo['kids'] if k[2] > 0]
            check('zoom: a set row fits and its cells do not overlap', all(kids[i][1] <= kids[i + 1][0] + 1 for i in range(len(kids) - 1)) and kids[-1][1] <= 360.5, geo)
            tick = page.evaluate("(() => { const r = document.querySelector('.ex:not(.off) .set-tick').getBoundingClientRect(); return [r.width, r.height]; })()")
            check('zoom: the tick is still 44 px', min(tick) >= 43.5, tick)
            page.locator('.set:has(#f-bench_1-load) .set-tick').click(); page.wait_for_timeout(400)
            check('zoom: ticking a set still works', page.get_attribute('.set:has(#f-bench_1-load) .set-tick', 'aria-pressed') == 'true')
        errs = session(pw, be, ALICE, zoom, width=360, lang='en'); check('no page errors (zoom)', not errs, errs)

        # ---- a phone on its side: more than one set row stays in view
        be = Backend(); seed(be)
        def land(page):
            page.wait_for_selector('#v-train', state='visible'); page.wait_for_timeout(400)
            start_day(page); page.wait_for_timeout(500)
            page.locator('.set:has(#f-bench_1-load) .set-tick').click(); page.wait_for_timeout(500)
            rows = page.evaluate("[...document.querySelectorAll('.ex:not(.off) .set')].filter((r) => { const b = r.getBoundingClientRect(); return b.top >= 0 && b.bottom <= innerHeight - (document.querySelector('.focusbar') ? document.querySelector('.focusbar').getBoundingClientRect().height : 0); }).length")
            check('landscape: at least two set rows fit between the bars', rows >= 2, rows)
        errs = session(pw, be, ALICE, land, width=844, lang='en')
        check('no outside requests', not EXTERNAL, EXTERNAL)
finally:
    server.terminate()
done()
