"""The food search: your own meals and foods first, one calm line per result, no synonym noise, Show more; your portion sizes in the amount card."""
import re, unicodedata
from harness import *

NEVO = json.load(open(REPO + '/foods-nevo.json'))['foods']
def row(name): return next(r for r in NEVO if r[1] == name)
def fold(t): return unicodedata.normalize('NFD', str(t)).encode('ascii', 'ignore').decode().lower()
def words(t): return [w for w in re.split(r'[^a-z0-9]+', fold(t)) if w]
GOUDA = 'Kaas Goudse 48+ jong'; MUSTARD = 'Mosterd'
BREAD = 'Tarwebrood bruin'
def item(name, g):
    r = row(name); k = g / 100
    return {'src': 'nevo', 'ref': str(r[0]), 'name': name, 'g': g, 'u': 'g', 'kcal': int(r[5] * k + 0.5), 'p': round(r[6] * k, 1), 'c': round(r[7] * k, 1), 'f': round(r[8] * k, 1)}
# a food whose only match for some word is a synonym: the word is in no food's name, English name or other synonyms' names
name_words = set()
for r in NEVO: name_words.update(words(r[1])); name_words.update(words(r[2] or ''))
for r in json.load(open(REPO + '/foods-usda.json'))['foods']: name_words.update(words(r[1]))
SYN = None
for r in NEVO:
    own = set(words(r[1]) + words(r[2] or ''))
    for w in words(r[3] or ''):
        if len(w) >= 7 and w not in own and not any(nw.startswith(w) for nw in name_words):
            SYN = (w, r[1]); break
    if SYN: break

def seed(be, show_cal=False):
    seed_root(be, settings={'show_calories': show_cal})
    seed_doc(be, 'yc/meals/kaas-toast', {'name': 'Kaas toast', 'items': [item(BREAD, 70), item(GOUDA, 20)], 'n': 1, 'last': 5, 'kcal': 270, 'p': 12.5, 'c': 30, 'f': 9})
    seed_doc(be, 'yc/meals/gone-meal', {'gone': True, 'name': 'Kaas ghost'})
    r = row(GOUDA)
    seed_doc(be, 'yc/myfoods/nevo-%s' % r[0], {'food': 'nevo:%s' % r[0], 'name': GOUDA, 'aka': {'kaas': 1}, 'n': 4, 'last': 9, 'portions': {'plak': 22, 'dikke plak': 35}})
    seed_doc(be, 'yc/myfoods/gone', {'gone': True})
    seed_doc(be, 'yc/myfoods/broken', {'food': 5, 'name': 7})

# The app paints the hit list in one synchronous step (replaceChildren) after a 120 ms debounce, and shows "Loading foods…" first when the tables are not in yet.
# Counting those repaints says exactly when the list answers the query just typed; a stale list from the previous query has an older count.
# Focusing the empty box paints the "recents" list (your most used foods) at once, which is not an answer to the query. Playwright's fill() focuses the box first when it
# is not focused, so that paint landed after the count was read and passed for the result of the query (g2search.log: "mosterd" showed Kaas Goudse).
# So the focus, the count and the typing happen in one synchronous step in the page: the recents paint from the focus is counted before the baseline, a recents
# paint that is still waiting for the tables sees a non-empty box and skips, and only the 120 ms debounce and the app's own search render can raise the count.
TYPE = """([q]) => {
    const b = document.querySelector('#fd-hits'), el = document.querySelector('#fd-name');
    if (!window.__hitPaints) { const p = window.__hitPaints = { n: 0 }; p.obs = new MutationObserver((recs) => { p.n += recs.length; }); p.obs.observe(b, { childList: true }); }
    if (document.activeElement !== el) el.focus();
    window.__hitPaints.n += window.__hitPaints.obs.takeRecords().length; // the focus paint is delivered to the observer only after this step, so take it now
    const n = window.__hitPaints.n;
    el.value = q; el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: q }));
    return n;
}"""
PAINTED = "(n) => window.__hitPaints.n > n && !document.querySelector('#fd-hits').hidden && ![...document.querySelectorAll('#fd-hits .fd-state')].some((e) => e.textContent.startsWith('Loading foods'))"
def type_query(page, q, want='.fd-hit'):
    """Type q and wait until the hit list has been repainted for it and holds at least one element matching want."""
    n0 = page.evaluate(TYPE, [q])
    return until(lambda: page.evaluate(PAINTED, n0) and page.locator('#fd-hits ' + want).count() > 0)

with browse() as pw:
    be = Backend(); seed(be)
    def phone(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
        def search(q): type_query(page, q)
        def names(): return [page.locator('#fd-hits .fd-hit b').nth(i).inner_text() for i in range(page.locator('#fd-hits .fd-hit b').count())]

        # ---- calm rows, and no synonym noise
        search('mosterd')
        n = names()
        check('mustard: real matches only, no vegetable or soup', 'Mosterd' in n and not any(x.startswith(('Amsoi', 'Soep')) for x in n), n)
        dbrows = page.locator('#fd-hits .fd-hit:not(.fd-new):not(.fd-more)')
        check('at most five results from the tables', dbrows.count() <= 5, dbrows.count())
        first = page.locator('#fd-hits .fd-hit').first
        line = first.locator('.fd-mini').inner_text()
        check('one line: a portion, its amount and protein', re.search(r'\d+(\.\d+)? g · P \d', line) is not None, line)
        check('the data source credit is still shown', 'NEVO' in page.inner_text('#fd-hits .fd-credit'))
        check('no per-100 g numbers, no group tag, no calories', 'per 100' not in page.inner_text('#fd-hits') and page.locator('#fd-hits .fd-bub').count() == 0 and 'kcal' not in page.inner_text('#fd-hits'))
        # English and loose words find the Dutch food people mean
        for q, pre in (('wholegrain bread', 'Tarwebrood volkoren'), ('cheese', 'Kaas Goudse'), ('cherry tomatoes', 'Tomaat kers'), ('brood wit', 'Tarwe')):
            search(q); n = names()
            check('"%s" finds %s first' % (q, pre), n[0].startswith(pre), n)
        # a word that is only a synonym still finds its food when nothing else matches
        if SYN:
            search(SYN[0])
            check('a synonym still finds its food when the names hardly match (%s)' % SYN[0], SYN[1] in names(), names())
        else: check('a synonym-only word exists in the data', False)

        # ---- your own first
        search('kaas')
        n = names()
        check('your meal and your food come before the tables', n[0] == 'Kaas toast' and n[1] == GOUDA, n[:4])
        check('the meal is tagged, the food is tagged Yours', page.locator('#fd-hits .fd-hit').nth(0).locator('.fd-bub').inner_text() == 'Your meal' and page.locator('#fd-hits .fd-hit').nth(1).locator('.fd-bub').inner_text() == 'Yours')
        check('removed and broken ones are not offered', 'Kaas ghost' not in n)
        check('your food shows your own portion first', page.locator('#fd-hits .fd-hit').nth(1).locator('.fd-mini').inner_text().startswith('plak · 22 g'), page.locator('#fd-hits .fd-hit').nth(1).locator('.fd-mini').inner_text())
        check('it is not listed a second time from the tables', n.count(GOUDA) == 1, n)
        # ---- show more
        n_before = len(names())
        check('a long list shows a Show more', vis(page, '#fd-hits .fd-more'))
        page.click('#fd-hits .fd-more')
        check('Show more adds the rest and goes away', len(names()) > n_before and page.locator('#fd-hits .fd-more').count() == 0, (n_before, len(names())))
        # ---- enter never logs a meal
        type_query(page, 'kaas')
        rows_before = len(food_entries(be))
        page.press('#fd-name', 'Enter')
        check('enter opens your food, it does not log the meal', until(lambda: vis(page, '#fd-form')) and len(food_entries(be)) == rows_before and 'kaas goudse' in page.inner_text('#fd-card-title').lower(), (len(food_entries(be)), rows_before))
        chips = [page.locator('#fd-amount .fd-chip').nth(i).inner_text() for i in range(page.locator('#fd-amount .fd-chip').count())]
        check('your portion sizes are the first chips', chips[:2] == ['plak · 22 g', 'dikke plak · 35 g'] and page.locator('#fd-amount .fd-chip.mine').count() == 2, chips[:4])
        check('and the amount starts at your first portion', page.input_value('#fd-g') == '22')
        page.click('#fd-amount .fd-chip:has-text("dikke plak")')
        check('a chip sets the amount', page.input_value('#fd-g') == '35')
        page.click('#fd-add')
        ok = until(lambda: any(e.get('name') == GOUDA and e.get('g') == 35 for e in food_entries(be)))
        check('added at your portion size, with its table numbers', ok and next(e for e in food_entries(be) if e.get('name') == GOUDA)['src'] == 'nevo', food_entries(be))

        # ---- tapping your meal logs it
        type_query(page, 'kaas t', '.fd-meal')
        page.click('#fd-hits .fd-meal')
        logged = until(lambda: any(e.get('name') == 'Kaas toast' and len(e.get('items', [])) == 2 for e in food_entries(be)))
        # The Undo toast hides itself after 8 s, and check() takes a coverage snapshot before it returns, which under load can outlast that (the known flake).
        # So wait for the toast, with its Undo button showing, before any check runs.
        toast = until(lambda: 'Added Kaas toast' in page.inner_text('#toast-text') and vis(page, '#toast-undo'))
        check('a tap on your meal logs it, closes the list and clears the box', logged and page.input_value('#fd-name') == '' and not vis(page, '#fd-hits'))
        check('with an Undo toast', toast)

        # ---- the amount card still works for plain foods, drinks and US foods (the portions code moved)
        search('mosterd'); page.locator('#fd-hits .fd-hit').first.click()
        check('a plain food opens its card with portions', until(lambda: vis(page, '#fd-form')) and page.locator('#fd-amount .fd-chip').count() >= 1 and page.locator('#fd-amount .fd-chip.mine').count() == 0)
        page.click('#fd-add')
        check('and adds', until(lambda: any(e.get('name') == MUSTARD for e in food_entries(be))))
        search('melk'); drink = page.locator('#fd-hits .fd-hit:not(.fd-new):not(.fd-more)')
        picked = None
        for i in range(drink.count()):
            if re.search(r'· ?\d+ ml', drink.nth(i).locator('.fd-mini').inner_text()): picked = i; break
        check('a drink shows its amount in ml', picked is not None, [drink.nth(i).locator('.fd-mini').inner_text() for i in range(drink.count())])
        if picked is not None:
            drink.nth(picked).click(); page.wait_for_selector('#fd-form', state='visible')
            chips = [page.locator('#fd-amount .fd-chip').nth(i).inner_text() for i in range(page.locator('#fd-amount .fd-chip').count())]
            check('a drink has ml sizes', any(' ml' in c for c in chips), chips)
            page.click('#fd-cancel')
        search('chicken breast')
        us = [i for i in range(page.locator('#fd-hits .fd-hit:not(.fd-new):not(.fd-more)').count())]
        if us:
            page.locator('#fd-hits .fd-hit:not(.fd-new):not(.fd-more)').first.click(); page.wait_for_selector('#fd-form', state='visible')
            chips = [page.locator('#fd-amount .fd-chip').nth(i).inner_text() for i in range(page.locator('#fd-amount .fd-chip').count())]
            check('a food with sizes has small, medium and large, or household portions', len(chips) >= 1, chips)
            page.click('#fd-cancel')
        check('no horizontal overflow on a phone', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, phone, width=390)

    # ---- calories shown
    be = Backend(); seed(be, True)
    def shown(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
        type_query(page, 'mosterd')
        check('with calories on, a result shows them on its one line', 'kcal' in page.locator('#fd-hits .fd-hit').first.locator('.fd-mini').inner_text())
    session_ok(pw, be, shown, 'calories shown', width=390)
    # ---- foods that come out the same are one result
    be = Backend(); seed(be)
    def alike(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
        def hits(q):
            type_query(page, q, '.fd-hit:not(.fd-new)')
            return [(page.locator('#fd-hits .fd-hit').nth(i).get_attribute('class'), page.locator('#fd-hits .fd-hit').nth(i).inner_text().replace('\n', ' ')) for i in range(page.locator('#fd-hits .fd-hit').count())]
        r = hits('appel')
        check('apples that come out the same are one result with a count under it', r[0][1].startswith('Appel z schil gem') and 'fd-alike' in r[1][0] and re.fullmatch(r'\+\d+ almost the same', r[1][1]), r[:3])
        n = int(re.search(r'\d+', r[1][1]).group())
        before = page.locator('#fd-hits .fd-hit').count()
        page.locator('#fd-hits .fd-alike').first.click()
        r2 = [t for c, t in [(page.locator('#fd-hits .fd-hit').nth(i).get_attribute('class'), page.locator('#fd-hits .fd-hit').nth(i).inner_text()) for i in range(page.locator('#fd-hits .fd-hit').count())]]
        check('tapping it lists the others in its place', page.locator('#fd-hits .fd-hit').count() == before - 1 + n and all(t.startswith('Appel') for t in r2[1:1 + n]), r2[:n + 2])
        page.locator('#fd-hits .fd-hit').nth(1).click(); page.wait_for_selector('#fd-form', state='visible')
        check('one of them can be picked like any food', page.inner_text('#fd-card-title').lower().startswith('appel'), page.inner_text('#fd-card-title'))
        page.click('#fd-add'); until(lambda: food_entries(be))
        e = food_entries(be)
        check('and is logged', len(e) == 1 and e[0]['name'].startswith('Appel'), e)
        # not the same: raw and fried eggs differ in protein and stay apart; different cheeses are not squashed together
        r = hits('ei')
        check('eggs that differ stay as separate results', sum(1 for c, t in r if t.startswith('Ei kippen- gebakken')) == 1 and sum(1 for c, t in r if t.startswith('Ei kippen- rauw gem')) == 1, r)
        r = hits('kaas')
        check('different cheeses stay as separate results', [t for c, t in r][:5] and sum(1 for c, t in r if t.startswith('Kaas ')) >= 4, r)
    session_ok(pw, be, alike, 'alike', width=390)
    be = Backend(); seed(be)
    def alike_nl(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
        type_query(page, 'appel', '.fd-alike')
        check('the count is translated', re.fullmatch(r'\+\d+ bijna hetzelfde', page.locator('#fd-hits .fd-alike').first.inner_text().strip()), page.locator('#fd-hits .fd-alike').first.inner_text())
    session_ok(pw, be, alike_nl, 'alike nl', width=390, lang='nl')
    no_outside_requests()
done()
