"""Opening the app with no signal: the service worker answers from its copy of the last visit only when the network fails, the app reaches Train with the
person's last rows (also when the saved token has run out), and a new release is picked up on the next online load, with the old files dropped."""
import time, re, shutil, tempfile, datetime, pathlib
from playwright.sync_api import sync_playwright
from harness import *

TODAY = datetime.date.today()
T = TODAY.isoformat()

def seed(be):
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True, 'settings': {}}})
    be.docs.append({'path': 'yc/exercises/bench', 'data': {'name': 'Bench press', 'group': 'Chest', 'category': 'strength', 'unit': 'kg', 'better': 'higher'}})
    be.docs.append({'path': 'yc/templates/push', 'data': {'name': 'Push day', 'order': 1, 'kind': 'Push', 'focus': 'Chest', 'weekday': TODAY.strftime('%a'), 'items': [{'ex': 'bench', 'order': 1, 'sets': 3, 'reps': '8', 'target': '', 'target_at': T, 'rest_s': 90, 'note': None}]}})

# a copy of the site that this test may change: a new release is a new index.html with new ?v= addresses
SITE = pathlib.Path(tempfile.mkdtemp(prefix='yc-site-'))
for p in pathlib.Path(REPO).iterdir():
    if p.name.startswith('.') or p.name in ('tests', 'audit', 'shots', 'tools', 'supabase', 'src', 'node_modules'): continue
    if p.is_dir(): shutil.copytree(p, SITE / p.name)
    elif p.suffix in ('.html', '.js', '.json', '.png', '.webmanifest', '.css'): shutil.copy(p, SITE / p.name)
def release(n):
    """Publish release number n: every ?v= build string and the build meta change, like a deploy."""
    h = (SITE / 'index.html').read_text()
    h = re.sub(r'\?v=\d{8,}', '?v=2099010100%02d' % n, h)
    h = re.sub(r'(name="yc-build" content=")[^"]*', r'\g<1>release-%d' % n, h)
    (SITE / 'index.html').write_text(h)
release(1)
server = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT), '--directory', str(SITE)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(0.8)

def keys(page, name='yc-app'): return page.evaluate("async (n) => (await (await caches.open(n)).keys()).map((r) => r.url)", name)
def entries(page):
    return page.evaluate("""async () => { const c = await caches.open('yc-app'); const o = {}; for (const r of await c.keys()) o[r.url] = (await (await c.match(r)).arrayBuffer()).byteLength; return o; }""")
def build(page): return page.evaluate("document.querySelector('meta[name=yc-build]').content")
def versions(urls): return sorted({m.group(1) for u in urls for m in [re.search(r'\?v=(\d{8,})', u)] if m})
try:
    with sync_playwright() as pw:
        be = Backend(); seed(be)
        def s(page):
            ctx = page.context
            def train_ok(label):
                ok = until(lambda: page.is_visible('#btn-start, #btn-continue, #f-bench_1-load'), 12)
                check(label + ': Train shows today\'s workout', ok and ('push day' in page.inner_text('body').lower() or 'bench press' in page.inner_text('body').lower()))
                check(label + ': not the sign-in page', not page.is_visible('#auth') and 'signed-out' not in (page.get_attribute('body', 'class') or ''))
            # ---- 1. online: the worker takes over and stores the page and its files
            page.goto(BASE); page.wait_for_selector('#btn-start, #btn-continue, #f-bench_1-load', timeout=10000)
            check('a worker is registered', until(lambda: page.evaluate("navigator.serviceWorker.getRegistration().then((r) => !!(r && r.active))"), 10))
            check('the first visit stores the page and its files (no second visit needed)', until(lambda: any(u.endswith('/index.html') for u in keys(page)) and any('web.js' in u for u in keys(page)), 10), keys(page))
            page.reload(); page.wait_for_selector('#btn-start, #btn-continue, #f-bench_1-load', timeout=10000)
            check('the worker controls the page after a reload', until(lambda: page.evaluate("!!navigator.serviceWorker.controller")))
            check('rows of the person are kept on the device', until(lambda: any('docs-' in u for u in keys(page, 'yc-data')), 10))
            ks = keys(page)
            check('nothing from Supabase or other origins was stored', all(u.startswith('http://localhost') for u in ks) and not any('supabase.co' in u for u in ks), ks)
            sizes = entries(page); total = sum(sizes.values())
            print('cache yc-app: %d files, %.0f KB' % (len(sizes), total / 1000))
            check('the stored page is this release', build(page) == 'release-1' and versions(ks) == ['209901010001'], versions(ks))
            # ---- 2. the same load again does not store files again
            page.reload(); page.wait_for_selector('#btn-start, #btn-continue, #f-bench_1-load', timeout=10000); page.wait_for_timeout(500)
            check('a second online load adds no files', set(entries(page)) == set(sizes))
            # ---- 3. offline start
            ctx.set_offline(True)
            off = lambda r: r.abort('internetdisconnected')
            ctx.route(SUPA + '/**', off)
            page.goto(BASE)
            train_ok('offline')
            check('offline: the page that opened is the stored release', build(page) == 'release-1')
            check('offline: the app says nothing about it before anything is saved', not page.is_visible('#savebar'))
            # a set logged offline is kept on the phone, says so, and is sent when the signal is back
            page.click('#btn-start'); page.wait_for_selector('#f-bench_1-load', state='visible')
            page.fill('#f-bench_1-load', '60'); page.fill('#f-bench_1-reps', '8')
            page.locator('.set:has(#f-bench_1-load) .set-tick').click()
            check('offline: the set is kept and the bar says so', until(lambda: 'No connection' in (page.text_content('#save-text') or ''), 45), page.text_content('#save-text'))
            check('offline: the set waits in the queue', 'bench_1' in page.evaluate("localStorage.getItem('yc-queue') || ''"))
            ctx.unroute(SUPA + '/**', off); ctx.set_offline(False)
            page.evaluate("window.dispatchEvent(new Event('online'))")
            check('back online: the set is sent', until(lambda: any(d['path'] == 'yc/sessions/' + T and 'bench_1' in json.dumps(d['data']) for d in be.docs), 15))
            check('and the bar is gone', until(lambda: not page.is_visible('#savebar')))
            # a change that is not a set (here a setting; the plan, the week, notes and food go the same way) made offline is kept, survives a reload, and is sent later
            ctx.set_offline(True); ctx.route(SUPA + '/**', off)
            root = lambda: next(d['data'] for d in be.docs if d['path'] == 'yc')
            page.evaluate("document.getElementById('tab-settings').click()"); page.wait_for_selector('#set-cal', state='attached'); page.wait_for_timeout(300)
            was = page.is_checked('#set-cal')
            t0 = time.time(); page.evaluate("document.getElementById('set-cal').click()")
            check('offline: a setting change is kept on the phone', until(lambda: 'show_calories' in (page.evaluate("Object.keys(localStorage).filter((k) => k.startsWith('yc-outbox-')).map((k) => localStorage.getItem(k)).join('')") or ''), 10))
            check('offline: that takes no half minute of retries', time.time() - t0 < 8, time.time() - t0)
            check('offline: nothing says it was not saved', 'not saved' not in page.inner_text('body').lower())
            page.goto(BASE); train_ok('offline, after the change')
            page.evaluate("document.getElementById('tab-settings').click()"); page.wait_for_selector('#set-cal', state='attached')
            check('offline, after a reload: the change still shows', until(lambda: page.is_checked('#set-cal') == (not was), 15))
            check('the server does not have it yet', bool((root().get('settings') or {}).get('show_calories')) == was)
            ctx.unroute(SUPA + '/**', off); ctx.set_offline(False)
            page.evaluate("window.dispatchEvent(new Event('online'))")
            check('back online: the change is sent', until(lambda: bool((root().get('settings') or {}).get('show_calories')) == (not was), 30), root().get('settings'))
            check('and nothing waits any more', until(lambda: not page.evaluate("Object.keys(localStorage).some((k) => k.startsWith('yc-outbox-'))"), 10))
            check('and it still shows after the resync', page.is_checked('#set-cal') == (not was))
            # files that load only when needed are stored while there is signal: the charts
            check('the chart library is stored ahead, for offline', until(lambda: any('d3.min.js' in u for u in keys(page)), 20), [u for u in keys(page) if 'vendor' in u])
            ctx.set_offline(True); ctx.route(SUPA + '/**', off)
            # ---- 4. offline, the saved token has run out and cannot be renewed
            ctx.add_init_script("(() => { if (navigator.onLine) return; const k = 'sb-qazvzhhoalkyyasakphs-auth-token'; const s = JSON.parse(localStorage.getItem(k)); s.expires_at = 1; localStorage.setItem(k, JSON.stringify(s)); })()")
            page.goto(BASE)
            train_ok('offline with an old token')
            # ---- 5. back online: the next load is the new release, the stored one is only for no signal
            ctx.unroute(SUPA + '/**', off); ctx.set_offline(False)
            release(2)
            page.goto(BASE); page.wait_for_selector('#btn-start, #btn-continue, #f-bench_1-load', timeout=10000)
            check('online again: the new release, not the stored one', until(lambda: build(page) == 'release-2'), build(page))
            check('the new release is stored, the previous one kept', until(lambda: versions(keys(page)) == ['209901010001', '209901010002']), versions(keys(page)))
            release(3)
            page.goto(BASE); page.wait_for_selector('#btn-start, #btn-continue, #f-bench_1-load', timeout=10000)
            check('the third release is picked up', until(lambda: build(page) == 'release-3'), build(page))
            check('only the last two releases stay stored', until(lambda: versions(keys(page)) == ['209901010002', '209901010003']), versions(keys(page)))
            ctx.set_offline(True); ctx.route(SUPA + '/**', off)
            page.goto(BASE); train_ok('offline after an update')
            check('offline after an update: the newest release opens', build(page) == 'release-3')
            ctx.unroute(SUPA + '/**', off); ctx.set_offline(False)
        errs = session(pw, be, ALICE, s, width=390, home=True, sw=True)
        check('no page errors', not errs, errs)
finally:
    server.terminate(); shutil.rmtree(SITE, ignore_errors=True)
done()
