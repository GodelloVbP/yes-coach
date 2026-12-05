"""Food names in the person's language: in German, French, Spanish and Italian the Dutch foods show and are found under their name in that
language (foods-names-<lang>.json, built from tools/food_i18n); without the file the Dutch and English names stay. Uses a small fixture, not the real files."""
import datetime, json
from playwright.sync_api import sync_playwright
from harness import *

TODAY = datetime.date.today().isoformat()
def root(be): be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True, 'settings': {'show_calories': True}}})
def entries(be): return [e for e in next((d['data'] for d in be.docs if d['path'] == 'yc/food/' + TODAY), {'entries': {}}).get('entries', {}).values() if e]

NAMES = {
    'fr': {'1392': ['Filet de poulet cuit', 'poulet, blanc de poulet'], '1634': ['Filet de poulet cru', 'poulet, blanc de poulet'], '1': ['Pommes de terre crues', 'patate'], '671': ['Patate douce crue', ''],
           '1408': ['Bœuf en dés cru', ''], '1543': ['Bœuf en dés cuit', ''], '2909': ['Porc en dés cuit', ''], '3024': ['Porc en dés cru', '']},
    'de': {'1392': ['Hähnchenbrustfilet gegart', 'Hähnchen, Hühnerbrust'], '1634': ['Hähnchenbrustfilet roh', 'Hähnchen, Hühnerbrust'], '248': ['Weißbrot (Wasser)', 'Toastbrot'], '1': ['Kartoffeln roh', ''], '671': ['Süßkartoffel roh', '']},
}
# the US foods' names in the same file: each part of the English name translated (tools/food_i18n/usda_<lang>.json, built into "useg")
USEG = {'fr': {'chicken': 'Poulet', 'broilers or fryers': 'poulets de chair', 'breast': 'blanc', 'meat only': 'viande seule', 'cooked': 'cuit', 'roasted': 'rôti'}}
def fixture(lang): return json.dumps({'v': 1, 'lang': lang, 'names': NAMES[lang], **({'useg': USEG[lang]} if lang in USEG else {})})
def root_doc(be): return next(d for d in be.docs if d['path'] == 'yc')['data']

server = serve()
try:
    with sync_playwright() as pw:
        def search(page, q):
            page.fill('#fd-name', q)
            until(lambda: page.locator('#fd-hits .fd-hit b').count() > 0 and 'Loading' not in page.inner_text('#fd-hits'))
            page.wait_for_timeout(150)
            return [page.locator('#fd-hits .fd-hit b').nth(i).inner_text() for i in range(page.locator('#fd-hits .fd-hit b').count())]

        # ---- French: "poulet" finds the chicken under its French name, raw and plain foods first, and the log keeps that name
        be = Backend(); root(be)
        def fr(page):
            asked = []
            page.route('**/foods-names-fr.json*', lambda r: (asked.append(r.request.url), r.fulfill(status=200, content_type='application/json', body=fixture('fr'))))
            page.goto(BASE); page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            n = search(page, 'poulet')
            check('French: the names file is asked for, with its build string', any('?v=' in u for u in asked), asked)
            check('French: "poulet" finds the chicken by its French name, the raw one first', n[:2] == ['Filet de poulet cru', 'Filet de poulet cuit'], n[:6])
            check('French: no beef stew for "poulet"', not any('Runder' in x for x in n[:3]), n[:6])
            n = search(page, 'poulet cuit')
            check('French: "poulet cuit" gives the cooked one first', n[:1] == ['Filet de poulet cuit'], n[:4])
            n = search(page, 'pomme de terre')
            check('French: "pomme de terre" is the potato, not the sweet potato', n[:1] == ['Pommes de terre crues'], n[:4])
            n = search(page, 'kipfilet')
            check('French: the Dutch word still finds it, shown in French', 'Filet de poulet cru' in n[:3] or 'Filet de poulet cuit' in n[:3], n[:4])
            n = search(page, 'poulet blanc rôti')
            check('French: a US food shows its name composed from the translated parts', 'Poulet, poulets de chair, blanc, viande seule, cuit, rôti' in n, n[:6])
            check('French: the app saves its language for the connector', until(lambda: (root_doc(be).get('settings') or {}).get('lang') == 'fr'), root_doc(be).get('settings'))
            search(page, 'poulet cuit'); page.locator('#fd-hits .fd-hit:not(.fd-new):not(.fd-more)').first.click(); page.wait_for_selector('#fd-form', state='visible')
            check('French: the card title is the French name', 'poulet' in page.inner_text('#fd-card-title').lower(), page.inner_text('#fd-card-title'))
            page.click('#fd-add')
            check('French: the logged entry keeps the French name', until(lambda: any('poulet' in (e.get('name') or '').lower() for e in entries(be))), [e.get('name') for e in entries(be)])
        errs = session(pw, be, ALICE, fr, width=390, lang='fr'); check('no page errors (fr)', not errs, errs)

        # ---- German: synonyms, the end of a compound, and ß typed as ss
        be = Backend(); root(be)
        def de(page):
            page.route('**/foods-names-de.json*', lambda r: r.fulfill(status=200, content_type='application/json', body=fixture('de')))
            page.goto(BASE); page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            n = search(page, 'hähnchen')
            check('German: "Hähnchen" finds the chicken breast', n[:2] == ['Hähnchenbrustfilet roh', 'Hähnchenbrustfilet gegart'], n[:6])
            n = search(page, 'hühnerbrust')
            check('German: a search word finds it too', 'Hähnchenbrustfilet roh' in n[:3], n[:6])
            n = search(page, 'weissbrot')
            check('German: "weissbrot" finds "Weißbrot"', n[:1] == ['Weißbrot (Wasser)'], n[:4])
            n = search(page, 'kartoffel')
            check('German: "Kartoffel" is the potato before the sweet potato', n[:1] == ['Kartoffeln roh'], n[:4])
        errs = session(pw, be, ALICE, de, width=390, lang='de'); check('no page errors (de)', not errs, errs)

        # ---- no names file (Dutch, English, or the file missing): nothing changes
        be = Backend(); root(be)
        def en(page):
            asked = []
            page.on('request', lambda r: asked.append(r.url) if 'foods-names' in r.url else None)
            page.goto(BASE); page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            n = search(page, 'kipfilet')
            check('English: no names file is asked for', not asked, asked)
            check('English: the Dutch names as before', any(x.lower().startswith('kipfilet') for x in n[:3]), n[:4])
        errs = session(pw, be, ALICE, en, width=390); check('no page errors (en)', not errs, errs)

        be = Backend(); root(be)
        def missing(page):
            page.route('**/foods-names-it.json*', lambda r: r.fulfill(status=404, body=''))
            page.goto(BASE); page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            n = search(page, 'kipfilet')
            check('Italian without the file: the food list still works, with the Dutch names', any(x.lower().startswith('kipfilet') for x in n[:3]), n[:4])
        errs = session(pw, be, ALICE, missing, width=390, lang='it'); check('no page errors (missing file)', not errs, errs)
finally:
    server.terminate()
done()
