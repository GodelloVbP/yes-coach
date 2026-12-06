"""A rolling plan runs over the whole log: the day trained longest ago is next, also after a full round, a swap or a moved day."""
from harness import *

SUN = datetime.datetime(2026, 11, 8, 10, 0)
D = SUN.date().isoformat()
ALL = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

def seed(be, history=None, weeks=None):
    seed_root(be, schedule={'enabled': True, 'mode': 'rotation', 'days': ALL, 'rotation': ['legs', 'back', 'push']})
    for ws, doc in (weeks or {}).items():
        seed_doc(be, 'yc/weeks/' + ws, dict({'week': ws, 'moves': {}, 'adds': {}, 'quiet': []}, **doc))
    seed_exercise(be, 'bench', 'Bench press')
    for i, (id, nm, k) in enumerate([('push', 'Push', 'Push'), ('back', 'Back', 'Pull'), ('legs', 'Legs', 'Legs')]):
        seed_template(be, id, nm, [item('bench', 1, 2, target_at=D)], order=i, kind=k, focus='')
    for date, tpl in (history or []):
        seed_session(be, date, {'bench_1': {'ex': 'bench', 'n': 1, 'kind': 'work', 'kg': 60, 'reps': 8, 'done': True, 'at': 1}}, template=tpl)

def nexts(page):
    """{day name: its 'next ...' label on the Plan page}"""
    page.click('#tab-plan'); page.wait_for_selector('.pw-card', timeout=8000)
    return page.evaluate("Object.fromEntries([...document.querySelectorAll('.pw-card')].map((c) => [c.querySelector('.pw-name').textContent, c.querySelector('.pw-wd').textContent]))")

with browse() as pw:
    # 1. Sunday: Legs is planned, Back is swapped in before training. Next week starts with Legs, not Back.
    be = Backend(); seed(be)
    def s1(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        check('Legs is planned today', 'LEGS' in page.inner_text('#today-card .t-head').upper())
        page.click('#btn-swap'); page.click('.swaprow[aria-label^="Train Back"]')
        check('the toast says Legs is next on Monday', until(lambda: 'Legs is next on Mon 9 Nov.' in (page.evaluate("(document.querySelector('#toast')||document.body).innerText") or '')))
        page.click("#sb-back"); page.wait_for_timeout(300)
        n = nexts(page)
        check('Legs is next on Monday', 'next Mon 9 Nov' in n['Legs'], n)
        check('Back is not tomorrow', 'next Mon' not in n['Back'] and 'next Tue' not in n['Back'], n)
        check('Push follows Legs', 'next Tue 10 Nov' in n['Push'], n)
    session_ok(pw, be, s1, 'swap', width=390, clock=SUN)

    # 2. Back was trained today instead of Legs (logged, no swap record): the same order afterwards
    be = Backend(); seed(be, [(D, 'back')])
    def s2(page):
        page.wait_for_selector('#today-card', timeout=8000)
        n = nexts(page)
        check('logged Back first: Legs is next', 'next Mon 9 Nov' in n['Legs'], n)
        check('and Push after it', 'next Tue 10 Nov' in n['Push'], n)
    session_ok(pw, be, s2, 'logged', width=390, clock=SUN)

    # 3. Nothing out of order: the list rolls on as before
    be = Backend(); seed(be, [(D, 'legs')])
    def s3(page):
        page.wait_for_selector('#today-card', timeout=8000)
        n = nexts(page)
        check('in order: Back is next', 'next Mon 9 Nov' in n['Back'], n)
        check('in order: Push after it', 'next Tue 10 Nov' in n['Push'], n)
    session_ok(pw, be, s3, 'in order', width=390, clock=SUN)

    # 4. Push done ahead of Legs and Back: the two never trained come next, in the order of the list
    be = Backend(); seed(be, [(D, 'push')])
    def s4(page):
        page.wait_for_selector('#today-card', timeout=8000)
        n = nexts(page)
        check('Push first: Legs is next, then Back', 'next Mon 9 Nov' in n['Legs'] and 'next Tue 10 Nov' in n['Back'], n)
    session_ok(pw, be, s4, 'two ahead', width=390, clock=SUN)

    # 5. A full round ends on Legs: the next round does not start with Legs again, it starts with the day trained longest ago
    be = Backend(); seed(be, [('2026-11-05', 'push'), ('2026-11-06', 'back'), ('2026-11-07', 'legs')])
    def s5(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        check('after the round, Push is today (not Legs)', 'PUSH' in page.inner_text('#today-card .t-head').upper(), page.inner_text('#today-card .t-head'))
        n = nexts(page)
        check('then Back, then Legs', 'next Mon 9 Nov' in n['Back'] and 'next Tue 10 Nov' in n['Legs'], n)
    session_ok(pw, be, s5, 'round', width=390, clock=SUN)

    # 6. Legs moved from Monday to Wednesday: Monday is free, Legs is kept off Tuesday, and Push follows Legs
    be = Backend(); seed(be, [('2026-11-06', 'legs'), ('2026-11-07', 'back')], {'2026-11-09': {'moves': {'legs@2026-11-09': '2026-11-11'}}})
    def s6(page):
        page.wait_for_selector('#today-card .t-head', timeout=8000)
        check('Push is today', 'PUSH' in page.inner_text('#today-card .t-head').upper())
        n = nexts(page)
        check('moved Legs is on Wednesday', 'next Wed 11 Nov' in n['Legs'], n)
        check('Back takes Tuesday', 'next Tue 10 Nov' in n['Back'], n)
        page.click('#tab-train'); page.wait_for_selector('#wk-rows .wk-blk', timeout=8000)
        page.click('#wk-next') if page.locator('#wk-next').count() else None
        page.wait_for_timeout(300)
        lab = page.get_attribute('.wk-blk[data-date="2026-11-09"]', 'aria-label') or ''
        check('Monday is a rest day', lab.endswith('rest'), lab)
        lab = page.get_attribute('.wk-blk[data-date="2026-11-12"]', 'aria-label') or ''
        check('Thursday after the moved Legs is Push', 'Planned: Push' in lab, lab)
    session_ok(pw, be, s6, 'moved', width=390, clock=SUN)

    # 7. Legs put on a rest day ahead (Saturday with a friend): the days after it follow on from it
    be = Backend(); seed(be, [('2026-11-06', 'legs'), ('2026-11-07', 'back')], {'2026-11-09': {'adds': {'2026-11-14': ['legs']}}})
    def s7(page):
        page.wait_for_selector('#today-card', timeout=8000)
        page.click('#tab-train'); page.wait_for_selector('#wk-rows .wk-blk', timeout=8000)
        page.click('#wk-next') if page.locator('#wk-next').count() else None
        page.wait_for_timeout(300)
        labs = page.evaluate("Object.fromEntries([...document.querySelectorAll('.wk-blk')].map((b) => [b.dataset.date, b.getAttribute('aria-label')]))")
        check('Saturday is Legs', 'Planned: Legs' in labs.get('2026-11-14', ''), labs)
        check('no Legs on Thursday or Friday', 'Legs' not in labs.get('2026-11-12', '') and 'Legs' not in labs.get('2026-11-13', ''), labs)
        check('Sunday after it is not Legs', 'Legs' not in labs.get('2026-11-15', ''), labs)
    session_ok(pw, be, s7, 'added', width=390, clock=SUN)
done()
