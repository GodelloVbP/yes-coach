"""Train fixes from the audit: warm-ups out of the counts and a short rest, the swap list for "other" days, the spacing note,
plurals and the finish screen, unticking stops the rest, +/- by the weight step, -15 s, Repeat this workout, Next: line."""
import datetime, re
from playwright.sync_api import sync_playwright
from harness import *
from harness import EXTERNAL

class Flaky(Backend):
    """A backend whose session writes can be switched off, like a phone that lost signal."""
    down = False
    def handle(self, route):
        path = route.request.url.split('?')[0]
        if self.down and (path.endswith('/rest/v1/rpc/yc_update') or (path.endswith('/rest/v1/docs') and route.request.method in ('POST', 'PATCH'))): return route.abort('internetdisconnected')
        return Backend.handle(self, route)

TODAY = datetime.date.today()
ISO = TODAY.isoformat()
BACK = (TODAY - datetime.timedelta(days=7)).isoformat()  # the same weekday last week: always the week before, whatever today is
WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][TODAY.weekday()]
# the week tests run on a fixed Wednesday
WED = datetime.date(2026, 12, 2)
CLOCK = '2026-12-02T10:00:00'
def wk(i): return (WED - datetime.timedelta(days=2) + datetime.timedelta(days=i)).isoformat()   # Mon = 0

def secs(t):
    m, s = t.strip().lstrip('+').split(':')
    return int(m) * 60 + int(s)

def seed(be, load=60, extra_items=()):
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True}})
    be.docs.append({'path': 'yc/exercises/bench', 'data': {'name': 'Bench press', 'group': 'Chest', 'category': 'strength', 'unit': 'kg', 'better': 'higher'}})
    it = {'ex': 'bench', 'order': 1, 'sets': 3, 'reps': '8', 'target': '', 'target_at': ISO, 'rest_s': 90, 'note': None}
    be.docs.append({'path': 'yc/templates/push', 'data': {'name': 'Push day', 'order': 1, 'kind': 'Push', 'focus': 'Chest', 'weekday': WD, 'items': [it] + list(extra_items)}})
    be.docs.append({'path': 'yc/sessions/' + BACK, 'data': {'date': BACK, 'template': 'push', 'sets': {
        'bench_%d' % n: {'ex': 'bench', 'n': n, 'kind': 'work', 'reps': 8, 'load': load, 'done': True, 'at': n} for n in (1, 2, 3)}}})

def stored_doc(be):
    return next((d['data'] for d in be.docs if d['path'] == 'yc/sessions/' + ISO), {})

def tick(page, key): page.locator('.set:has(#f-%s-load) .set-tick' % key).click()

server = serve()
try:
    with sync_playwright() as pw:
        # ---- 1. the workout: warm-ups, rest, unticking, +/-, -15 s, finish screen
        be = Backend(); seed(be)
        def s1(page):
            page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000); page.click('#btn-start')
            page.wait_for_selector('#f-bench_1-load', state='visible'); page.wait_for_timeout(400)
            check('before anything: 0/3', page.inner_text('#sb-count').strip() == '0/3', page.inner_text('#sb-count'))
            # the stepper: 44 px targets, one step each way
            up, dn = page.locator('.ex:not(.off) .wstep-up'), page.locator('.ex:not(.off) .wstep-dn')
            b = up.bounding_box(); b2 = dn.bounding_box()
            check('+ and − are at least 44 px', b['height'] >= 43.5 and b['width'] >= 43.5 and b2['height'] >= 43.5 and b2['width'] >= 43.5, (b, b2))
            v0 = float(page.input_value('#f-bench_1-load'))
            up.click(); v1 = float(page.input_value('#f-bench_1-load'))
            check('+ moves the weight up by a step', v1 > v0 and abs((v1 - v0) - float(re.search(r'[\d.]+', up.inner_text()).group())) < 0.01, (v0, v1, up.inner_text()))
            dn.click(); dn.click(); v2 = float(page.input_value('#f-bench_1-load'))
            check('− twice goes one step below the start', abs((v0 - v2) - (v1 - v0)) < 0.01, (v0, v1, v2))
            up.click()
            check('the typed-in value is kept as a draft, so it shows as edited', page.locator('#f-bench_1-load').evaluate('e => !e.parentElement.classList.contains("sug")'))
            # warm-up: not counted, short rest
            page.click('.ex:not(.off) .ex-warm'); page.wait_for_timeout(400)
            nrows = page.locator('.ex:not(.off) .set:not(.set-head)').count()
            check('warm-up rows were added', nrows > 3, nrows)
            check('the header still counts working sets only', page.inner_text('#sb-count').strip() == '0/3', page.inner_text('#sb-count'))
            page.locator('.ex:not(.off) .set:not(.set-head) .set-tick').first.click()
            page.wait_for_selector('#restbar', state='visible'); page.wait_for_timeout(300)
            check('a warm-up set is not counted when ticked', page.inner_text('#sb-count').strip() == '0/3', page.inner_text('#sb-count'))
            check('and the chip says 0/3 too', '0/3' in page.locator('.fchip').first.inner_text() if page.locator('.fchip').count() else True)
            check('the rest after a warm-up is short', secs(page.inner_text('#rest-t')) <= 45, page.inner_text('#rest-t'))
            page.click('#rest-skip'); page.wait_for_timeout(200)
            # a working set: full rest, and -15 s
            page.locator('.ex:not(.off) .set:not(.set-head)').nth(nrows - 3).locator('.set-tick').click()
            page.wait_for_selector('#restbar', state='visible'); page.wait_for_timeout(300)
            check('a working set counts: 1/3', page.inner_text('#sb-count').strip() == '1/3', page.inner_text('#sb-count'))
            r0 = secs(page.inner_text('#rest-t'))
            check('and starts the full rest', 80 <= r0 <= 90, r0)
            page.click('#rest-sub'); page.wait_for_timeout(300)
            r1 = secs(page.inner_text('#rest-t'))
            check('−15 s takes 15 seconds off', 12 <= r0 - r1 <= 18, (r0, r1))
            page.click('#rest-add'); page.wait_for_timeout(300)
            check('+15 s puts them back', abs(secs(page.inner_text('#rest-t')) - r0) <= 3, page.inner_text('#rest-t'))
            # unticking the set that started the rest stops it
            page.locator('.ex:not(.off) .set:not(.set-head)').nth(nrows - 3).locator('.set-tick').click(); page.wait_for_timeout(300)
            check('unticking that set stops the rest', page.is_hidden('#restbar'))
            check('and the count goes back to 0/3', page.inner_text('#sb-count').strip() == '0/3', page.inner_text('#sb-count'))
            # one working set, then finish: "1 of 3 sets"
            page.locator('.ex:not(.off) .set:not(.set-head)').nth(nrows - 3).locator('.set-tick').click(); page.wait_for_timeout(300)
            page.click('#rest-skip')
            page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go')
            page.wait_for_selector('.fin', timeout=8000)
            check('most sets undone: the title says how many', page.inner_text('#fin-h').strip().lower() == '1 of 3 sets', page.inner_text('#fin-h'))
            tiles = page.inner_text('.fin-tiles').lower()
            check('the finish screen counts the exercises and says working set (singular)', 'exercise' in tiles and 'working set' in tiles and 'working sets' not in tiles, tiles)
            check('nothing says "not saved" when it is saved', page.locator('.fin-unsaved:visible').count() == 0)
            page.click('#fin-done'); page.wait_for_selector('#today-card .t-head.done')
            check('the card says "1 set logged."', '1 set logged.' in page.inner_text('#today-card').lower(), page.inner_text('#today-card'))
            check('and not "1 sets"', '1 sets' not in page.inner_text('#today-card').lower())
        errs = session(pw, be, ALICE, s1, width=390); check('no page errors (workout)', not errs, errs)

        # ---- 2. the finish screen offline says the set is not saved yet
        be = Flaky(); seed(be)
        def s2(page):
            page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000); page.click('#btn-start')
            page.wait_for_selector('#f-bench_1-load', state='visible'); page.wait_for_timeout(300)
            be.down = True
            tick(page, 'bench_1'); page.wait_for_timeout(500)
            page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go')
            page.wait_for_selector('.fin', timeout=8000)
            check('offline: the finish screen says it is not saved yet', until(lambda: page.locator('.fin-unsaved:visible').count() == 1, 12), page.inner_text('.fin'))
            be.down = False
        errs = session(pw, be, ALICE, s2, width=390); check('no page errors (offline finish)', not errs, errs)

        # ---- 3. a started workout with nothing ticked: Nothing to save (Delete or Keep going)
        be = Backend(); seed(be)
        def s3(page):
            page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000); page.click('#btn-start')
            page.wait_for_selector('#f-bench_1-load', state='visible'); page.wait_for_timeout(300)
            page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.wait_for_selector('.fin-ask')
            check('nothing ticked: Nothing to save, with Delete workout and Keep going', 'nothing to save' in page.inner_text('.fin-ask').lower() and page.locator('#finish-delete').count() == 1 and 'keep going' in page.inner_text('.fin-ask').lower(), page.inner_text('.fin-ask'))
        errs = session(pw, be, ALICE, s3, width=390); check('no page errors (nothing to save)', not errs, errs)

        # ---- 4. the week: "other" days in the swap list, the spacing note, Next: line
        be = Backend()
        be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True}})
        be.docs.append({'path': 'yc/exercises/bench', 'data': {'name': 'Bench press', 'group': 'Chest', 'category': 'strength', 'unit': 'kg', 'better': 'higher'}})
        mk = lambda name, kind, wd, o: {'name': name, 'order': o, 'kind': kind, 'focus': '', 'weekday': wd, 'items': [{'ex': 'bench', 'order': 1, 'sets': 3, 'reps': '8', 'target': '', 'target_at': '2026-11-01', 'rest_s': 90, 'note': None}]}
        for i, (nm, kd, w) in enumerate([('Push A', 'Push', 'Mon'), ('Pull A', 'Pull', 'Tue'), ('Legs day', 'Legs', 'Wed'), ('Push B', 'Push', 'Thu'), ('Pull B', 'Pull', 'Fri'), ('Upper day', 'Other', 'Sat')]):
            be.docs.append({'path': 'yc/templates/' + nm.split()[0].lower() + nm.split()[1].lower(), 'data': mk(nm, kd, w, i + 1)})
        be.docs.append({'path': 'yc/sessions/2026-11-28', 'data': {'date': '2026-11-28', 'template': 'upperday', 'sets': {'bench_1': {'ex': 'bench', 'n': 1, 'order': 1, 'kind': 'work', 'reps': 8, 'load': 60, 'done': True, 'at': 1}, 'bench_2': {'ex': 'bench', 'n': 2, 'order': 1, 'kind': 'work', 'reps': 8, 'load': 60, 'done': True, 'at': 2}}}})
        def s4(page):
            page.wait_for_selector('#wk-rows .wk-blk', timeout=8000)
            page.wait_for_timeout(400)
            warns = page.locator('#wk-warns .wk-warn')
            txt = ' | '.join(warns.all_inner_texts())
            check('only the pair still ahead is mentioned (Thu and Fri), not Mon and Tue', warns.count() == 1 and 'Thu' in txt and 'Fri' in txt and 'Mon' not in txt, txt)
            check('it says where to change it', 'Plan' in txt and 'Move a day below' in txt, txt)
            c = page.evaluate("(() => { const w = getComputedStyle(document.querySelector('#wk-warns .wk-warn')).color; const e = document.createElement('i'); e.style.color = getComputedStyle(document.documentElement).getPropertyValue('--warn'); document.body.append(e); const r = getComputedStyle(e).color; e.remove(); return [w, r]; })()")
            check('and it is not the error red', c[0] != c[1], c)
            # the swap list
            page.click('#btn-swap'); page.wait_for_selector('.swaprow')
            rows = {r.locator('.day-name').text_content(): r.text_content() for r in page.locator('.swaprow:has(.day-name)').all() if r.locator('.day-name').count()}
            up = rows.get('Upper day', '')
            check('a day of kind "other" shows when it was last trained', '4d' in up and 'New' not in up and 'not trained yet' not in up, up)
            check('one that was never trained still says New', 'New' in rows.get('Push A', ''), rows.get('Push A'))
            # repeat a past workout from the day sheet
            page.click('#btn-swap')
            page.click('#wk-rows .wk-blk[data-date="2026-11-28"]') if page.locator('#wk-rows .wk-blk[data-date="2026-11-28"]').count() else None
        errs = session(pw, be, ALICE, s4, width=390, clock=CLOCK); check('no page errors (week)', not errs, errs)

        # ---- 5. rest day card says what is next
        be = Backend()
        be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True}})
        be.docs.append({'path': 'yc/exercises/bench', 'data': {'name': 'Bench press', 'group': 'Chest', 'category': 'strength', 'unit': 'kg', 'better': 'higher'}})
        be.docs.append({'path': 'yc/templates/pull', 'data': {'name': 'Pull day', 'order': 1, 'kind': 'Pull', 'focus': 'Back', 'weekday': 'Thu', 'items': [{'ex': 'bench', 'order': 1, 'sets': 3, 'reps': '8', 'target': '', 'target_at': '2026-11-01', 'rest_s': 90, 'note': None}]}})
        def s5(page):
            page.wait_for_selector('#today-card .t-head', timeout=8000)
            card = page.inner_text('#today-card')
            check('a rest day says what is next', 'rest day' in card.lower() and 'next: pull day, thu' in card.lower(), card)
        errs = session(pw, be, ALICE, s5, width=390, clock=CLOCK); check('no page errors (rest day)', not errs, errs)

        # ---- 6. Repeat this workout, from the day sheet of a past day
        be = Backend(); seed(be)
        be.docs = [d for d in be.docs if d['path'] != 'yc/sessions/' + BACK]
        be.docs.append({'path': 'yc/sessions/2026-11-30', 'data': {'date': '2026-11-30', 'template': 'push', 'sets': {'bench_%d' % n: {'ex': 'bench', 'n': n, 'order': 1, 'kind': 'work', 'reps': 8, 'load': 60, 'done': True, 'at': n} for n in (1, 2, 3)}}})
        def s6(page):
            page.wait_for_selector('#btn-start', timeout=8000)
            page.click('#wk-rows .wk-blk[data-date="2026-11-30"]'); page.wait_for_selector('#wk-sheet .wk-repeat', timeout=8000)
            page.click('#wk-sheet .wk-repeat')
            page.wait_for_selector('#f-bench_1-load', state='visible', timeout=8000)
            check('a new workout starts today with the same exercises', page.locator('.ex:not(.off)').count() == 1 and 'bench press' in page.inner_text('#session').lower() and page.locator('.set:not(.set-head)').count() == 3, page.locator('.set:not(.set-head)').count())
            check('named like the day it repeats', 'push day' in page.inner_text('#sb-day').lower(), page.inner_text('#sb-day'))
        errs = session(pw, be, ALICE, s6, width=390, clock=CLOCK); check('no page errors (repeat)', not errs, errs)

        # ---- 7. French: the "last done" line is a sentence the dictionary knows; German rest bar keeps its label at 360 px
        be = Backend(); seed(be)
        def s7(page):
            page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000); page.wait_for_timeout(500)
            note = page.inner_text('#today-card .note')
            check('French: no English "last" in the Today card', not re.search(r'\blast\b', note, re.I) and 'Dernière fois' in note, repr(note) + ' || ' + page.inner_text('#today-card')[:300])
        errs = session(pw, be, ALICE, s7, width=360, lang='fr'); check('no page errors (fr)', not errs, errs)
        be = Backend(); seed(be)
        def s8(page):
            page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000); page.click('#btn-start')
            page.wait_for_selector('#f-bench_1-load', state='visible'); page.wait_for_timeout(400)
            tick(page, 'bench_1'); page.wait_for_selector('#restbar', state='visible'); page.wait_for_timeout(400)
            m = page.evaluate("(() => { const l = document.querySelector('#rest-lab').getBoundingClientRect(); const a = document.querySelector('.rest-acts').getBoundingClientRect(); return { lab: l.width, over: document.documentElement.scrollWidth - innerWidth, acts: a.right, w: innerWidth }; })()")
            check('German at 360 px: the rest label has room and the page does not scroll sideways', m['lab'] >= 60 and m['over'] <= 0 and m['acts'] <= m['w'], m)
            # the +/- buttons fit in German at 360 px
            r = page.evaluate("(() => { const b = [...document.querySelectorAll('.wstep .skew')].map((x) => x.getBoundingClientRect()); return { right: Math.max(...b.map((x) => x.right)), w: innerWidth, h: Math.min(...b.map((x) => x.height)) }; })()")
            check('German at 360 px: +/- fit and stay 44 px high', r['right'] <= r['w'] and r['h'] >= 43.5, r)
        errs = session(pw, be, ALICE, s8, width=360, lang='de'); check('no page errors (de)', not errs, errs)
finally:
    server.terminate()
    pass
done()
