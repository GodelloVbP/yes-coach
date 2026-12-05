"""Makes the three landing-page screenshots (shots/*.webp) from the real, built app and a made-up account.

Run it from the repo root after `python3 tools/i18n/make_dicts.py && python3 build.py`:

    YC_PORT=9911 python3 tools/shots/make_landing_shots.py                # writes shots/workout.webp, progress.webp, food.webp
    YC_PORT=9911 python3 tools/shots/make_landing_shots.py --out /tmp/x   # write somewhere else
    YC_PORT=9911 python3 tools/shots/make_landing_shots.py --dark         # the dark theme: workout-dark.webp, progress-dark.webp, food-dark.webp

Besides the WebP files it writes preview.png (the three side by side) and _<name>.png into the output folder; delete those
when writing into shots/. Needs Playwright and Pillow. The app runs in headless Chrome at 390 px wide, device scale factor 2,
light theme, with Supabase faked by tests/e2e/harness.py, so nothing leaves the machine. The date is frozen so the shots do not
change from day to day. Output is 585x1266 WebP (the size the landing page declares). If you rename or add a shot, update the
.hm-shots list in src/yes-coach.html.
"""
import sys, os, io, datetime, argparse, pathlib
HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / 'tests' / 'e2e'))
os.environ.setdefault('DSF', '2')
from playwright.sync_api import sync_playwright
from PIL import Image
from harness import serve, Backend, session, ALICE

NOW = datetime.datetime(2026, 11, 5, 18, 30)  # a Thursday evening, so Push day is today
TODAY = NOW.date()
D = lambda n: (TODAY - datetime.timedelta(days=n)).isoformat()
ISO = TODAY.isoformat()
W, H = 585, 1266
STYLE = '*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important}'

EX = {  # id: (name, group, unit)
    'bench': ('Bench press', 'Chest', 'kg'), 'ohp': ('Overhead press', 'Shoulders', 'kg'), 'tri': ('Triceps pushdown', 'Arms', 'kg'),
    'row': ('Barbell row', 'Back', 'kg'), 'pull': ('Pull-up', 'Back', 'bw'), 'squat': ('Back squat', 'Legs', 'kg'), 'rdl': ('Romanian deadlift', 'Legs', 'kg'),
}
DAYS = [  # id, name, kind, focus, weekday, exercises (id, sets, reps)
    ('legs', 'Legs day', 'Legs', 'Legs', 'Mon', [('squat', 3, 5), ('rdl', 3, 8)]),
    ('pull', 'Pull day', 'Pull', 'Back', 'Tue', [('row', 3, 8), ('pull', 3, 8)]),
    ('push', 'Push day', 'Push', 'Chest', 'Thu', [('bench', 3, 8), ('ohp', 3, 8), ('tri', 3, 10)]),
    ('upper', 'Upper day', 'Upper', 'Upper body', 'Sat', [('bench', 3, 8), ('row', 3, 8)]),
]
AGO = {'Thu': 0, 'Mon': -3, 'Tue': -2, 'Sat': 2}  # days before that week's Thursday
FOOD = [  # name, kcal, protein, carbs, fat, grams
    ('Oat porridge with banana', 340, 11, 58, 7, 350), ('Greek yoghurt with berries', 190, 17, 18, 5, 250),
    ('Chicken, rice and broccoli', 610, 48, 70, 14, 450), ('Apple', 62, 0.3, 14, 0.2, 120),
]

def seed(be):
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True,
                                           'profile': {'experience': 'some', 'session_length': 'medium', 'days_per_week': 4}, 'settings': {'show_calories': True}}})
    for k, (nm, g, u) in EX.items():
        be.docs.append({'path': 'yc/exercises/' + k, 'data': {'name': nm, 'group': g, 'category': 'strength', 'unit': u, 'better': 'higher'}})
    for i, (tid, nm, kind, focus, wd, items) in enumerate(DAYS):
        be.docs.append({'path': 'yc/templates/' + tid, 'data': {'name': nm, 'order': i + 1, 'kind': kind, 'focus': focus, 'weekday': wd, 'items': [
            {'ex': ex, 'order': j + 1, 'sets': s, 'reps': str(r), 'target': '', 'target_at': ISO, 'rest_s': 90, 'note': None} for j, (ex, s, r) in enumerate(items)]}})
    # eight weeks of history: loads creep up, with a lighter week now and then
    base = {'bench': 55, 'ohp': 32.5, 'tri': 22.5, 'row': 50, 'pull': None, 'squat': 70, 'rdl': 60}
    step = {'bench': 2.5, 'ohp': 1.25, 'tri': 1.25, 'row': 2.5, 'pull': None, 'squat': 5, 'rdl': 5}
    for wk in range(8, 0, -1):
        n = 8 - wk
        for tid, nm, kind, focus, wd, items in DAYS:
            if tid == 'upper' and wk % 2: continue
            days_ago = 7 * wk - AGO[wd]
            sets = {}
            for ex, ns, reps in items:
                load = None if base[ex] is None else base[ex] + step[ex] * (n - (1 if n in (3, 6) else 0))
                for s in range(ns):
                    r = reps if (s < ns - 1 or n % 2) else reps - 1
                    sets['%s_%d' % (ex, s + 1)] = {'ex': ex, 'n': s + 1, 'kind': 'work', 'reps': r if load is not None else 5 + n // 2, 'load': load, 'done': True, 'at': s + 1}
            be.docs.append({'path': 'yc/sessions/' + D(days_ago), 'data': {'date': D(days_ago), 'template': tid, 'sets': sets, 'split': kind}})
    t = int(NOW.timestamp() * 1000)
    ent = {'e%d' % i: {'name': n, 'kcal': k, 'p': p, 'c': c, 'f': f, 'at': t + i, 'g': g, 'u': 'g'} for i, (n, k, p, c, f, g) in enumerate(FOOD)}
    be.docs.append({'path': 'yc/food/' + ISO, 'data': {'date': ISO, 'entries': ent}})

SUFFIX = ['']
def grab(page, name, out, shots):
    page.wait_for_timeout(600)
    name = name + SUFFIX[0]
    img = Image.open(io.BytesIO(page.screenshot(type='png'))).convert('RGB').resize((W, H), Image.LANCZOS)
    img.save(out / (name + '.webp'), 'WEBP', quality=82, method=6)
    shots[name] = img

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default=str(REPO / 'shots')); ap.add_argument('--dark', action='store_true'); a = ap.parse_args()
    if a.dark: SUFFIX[0] = '-dark'
    def theme(page):  # the app's own theme setting, as Settings sets it
        if a.dark: page.evaluate("localStorage.setItem('yc-theme', 'dark'); document.documentElement.dataset.theme = 'dark'")
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    shots = {}
    srv = serve()
    try:
        with sync_playwright() as pw:
            def scenario(page):
                theme(page)
                page.add_style_tag(content=STYLE)
                page.wait_for_selector('text=Start Push day', timeout=8000)
                page.click('text=Start Push day')
                page.wait_for_selector('#f-bench_1-load', state='visible')
                for key in ('bench_1', 'bench_2'):
                    page.fill('#f-%s-load' % key, '75'); page.fill('#f-%s-reps' % key, '8')
                    page.locator('.set:has(#f-%s-load) .set-tick' % key).click()
                page.click('#rest-skip')  # the rest bar would cover the third set
                page.evaluate('window.scrollTo(0,0)')
                grab(page, 'workout', out, shots)
            def rest(page):  # a quiet account without a workout open, so no resume banner sits on top
                theme(page)
                page.add_style_tag(content=STYLE)
                page.click('#tab-progress'); page.wait_for_selector('#plist .prow', timeout=8000)
                page.click('text=3M'); page.locator('#plist .prow', has_text='Bench press').click(); page.wait_for_timeout(800)
                page.evaluate("() => { document.querySelector('#h-plist').scrollIntoView({block: 'start'}); window.scrollBy(0, -8); }")  # Your lifts under the header, the chart below
                grab(page, 'progress', out, shots)
                page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
                grab(page, 'food', out, shots)
            for sc in (scenario, rest):
                be = Backend(); seed(be)
                errs = session(pw, be, ALICE, sc, width=390, clock=NOW)
                if errs: print('page errors:', errs[:3])
    finally:
        srv.terminate()
    prev = Image.new('RGB', (W * 3 + 40, H), 'white')
    for i, k in enumerate(k + SUFFIX[0] for k in ('workout', 'progress', 'food')):
        if k in shots: prev.paste(shots[k], (i * (W + 20), 0))
    prev.save(out / ('preview%s.png' % SUFFIX[0]))
    for p in sorted(out.glob('*.webp')): print(p.name, p.stat().st_size)

if __name__ == '__main__': main()
