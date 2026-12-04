"""Progress: the summary tiles, the PR badge on a lift whose latest session beat the rest, and the estimated one-rep max."""
import subprocess, time, datetime
from playwright.sync_api import sync_playwright
from harness import *
from harness import EXTERNAL

D = lambda n: (datetime.date.today() - datetime.timedelta(days=n)).isoformat()

def seed(be):
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True}})
    for ex, nm, g, u in (('bench', 'Bench press', 'Chest', 'kg'), ('ohp', 'Overhead press', 'Shoulders', 'kg'), ('dip', 'Pull-up', 'Back', 'bw')):
        be.docs.append({'path': 'yc/exercises/' + ex, 'data': {'name': nm, 'group': g, 'category': 'strength', 'unit': u, 'better': 'higher'}})
    plan = [(1, 'bench', [(82.5, 5), (80, 6)]), (1, 'ohp', [(40, 8)]), (4, 'bench', [(80, 6), (77.5, 6)]), (4, 'dip', [(None, 10), (None, 9)]),
            (8, 'bench', [(77.5, 6)]), (8, 'ohp', [(45, 8)]), (12, 'bench', [(75, 8)])]
    byd = {}
    for d, ex, sets in plan:
        s = byd.setdefault(D(d), {})
        for i, (l, r) in enumerate(sets): s['%s_%d' % (ex, i + 1)] = {'ex': ex, 'n': i + 1, 'kind': 'work', 'reps': r, 'load': l, 'done': True, 'at': i + 1}
    for d, sets in byd.items(): be.docs.append({'path': 'yc/sessions/' + d, 'data': {'date': d, 'template': None, 'sets': sets, 'split': 'Push'}})

"""First load: d3 is not part of the first screen (it loads after the page, or when a chart is first drawn), the charts still
draw, and every local script, style, table and dictionary address carries the build string (?v=)."""
import re
SEED = seed
server = serve()
try:
    with sync_playwright() as pw:
        for lang in ('en', 'nl'):
            be = Backend(); SEED(be)
            def s1(page):
                page.goto(BASE); page.wait_for_selector('#tab-progress')
                ent = page.evaluate("""() => ({ load: performance.getEntriesByType('navigation')[0].loadEventEnd, res: performance.getEntriesByType('resource').map(r => [r.name.replace(location.origin + '/', ''), Math.round(r.startTime)]) })""")
                d3 = [r for r in ent['res'] if 'd3.min.js' in r[0]]
                check('%s: d3 does not load before the page is complete' % lang, not d3 or d3[0][1] >= ent['load'], (d3, ent['load']))
                page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
                page.wait_for_selector('#p-days svg', timeout=8000)
                check('%s: the training-days chart draws once d3 is there' % lang, page.locator('#p-days svg rect').count() > 10)
                page.wait_for_selector('#weekly svg', timeout=8000)
                check('%s: d3 is loaded now' % lang, page.evaluate("typeof d3.select") == 'function')
                res = page.evaluate("performance.getEntriesByType('resource').map(r => r.name.replace(location.origin + '/', ''))")
                local = [r for r in res if re.search(r'\.(js|css|json)(\?|$)', r) and not r.startswith('http')]
                bare = [r for r in local if '?v=' not in r]
                check('%s: every local script, style and table carries ?v=' % lang, local and not bare, bare)
                if lang == 'nl': check('nl: the dictionary is fetched with ?v=', any(re.match(r'i18n/nl\.json\?v=\d+$', r) for r in res), res)
            errs = session(pw, be, ALICE, s1, width=390, csp=True, lang=lang); check('no page errors (%s)' % lang, not errs, errs)
        check('no outside requests', not EXTERNAL, EXTERNAL)
finally:
    server.terminate()
done()
