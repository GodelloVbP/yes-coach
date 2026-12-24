"""A personal record gets a block: in the workout under the exercise and on the finish screen. It says what was beaten, by how much and when,
in one short line, with no praise line under it."""
import re
from harness import *

BACK = days_ago(7)
MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
BACK_TXT = '%d %s' % (int(BACK[8:10]), MON[int(BACK[5:7]) - 1])

def seed(be, prev=60):
    seed_root(be)
    seed_exercise(be, 'bench', 'Bench press')
    seed_exercise(be, 'pull', 'Pull-up', 'Back', 'bw')
    seed_exercise(be, 'row', 'Row', 'Back')
    it = lambda ex, o: item(ex, o, 2, target_at='2026-01-01')
    seed_template(be, 'push', 'Push day', [it('bench', 1), it('pull', 2), it('row', 3)], focus='', weekday=WEEKDAY)
    sets = {}
    for n in (1, 2): sets['bench_%d' % n] = work_set('bench', n, 8, prev)
    for n in (1, 2): sets['pull_%d' % n] = {'ex': 'pull', 'n': n, 'kind': 'work', 'reps': 5, 'done': True, 'at': 10 + n}
    for n in (1, 2): sets['row_%d' % n] = work_set('row', n, 8, 50, at=20 + n)
    seed_session(be, BACK, sets)

def log(page, key, load, reps):
    if load is not None: page.fill('#f-%s-load' % key, str(load))
    page.fill('#f-%s-reps' % key, str(reps))
    page.locator('.set:has(#f-%s-reps) .set-tick' % key).click(); page.wait_for_timeout(250)

def block(page, name):
    return page.locator('.ex', has=page.locator('.ex-name', has_text=name)).locator('.ex-pr')

with browse() as pw:
    # ---- 1. a solid step in the workout: bench 60 -> 62.5 (4%)
    be = Backend(); seed(be)
    def s1(page):
        start_workout(page)
        check('no block before a record', block(page, 'Bench').is_hidden())
        log(page, 'bench_1', 60, 8)
        check('the same weight is not a record: no block', block(page, 'Bench').is_hidden())
        log(page, 'bench_2', 62.5, 8)
        b = block(page, 'Bench')
        check('a record: the block shows', until(lambda: b.is_visible()))
        tx = b.inner_text()
        check('it says New personal record, with the set', 'New personal record' in tx and '62.5 kg × 8' in tx, tx)
        check('what was beaten, by how much, and when', ('2.5 kg more than your best (60 kg × 8, %s).' % BACK_TXT) in tx, tx)
        check('no praise line', 'Stronger than' not in tx and 'step' not in tx, tx)
    session_ok(pw, be, s1, 'solid', width=390)

    # ---- 2. a big step and a small one say the same kind of line
    for load in (70, 60.5):
        be = Backend(); seed(be)
        def s2(page, load=load):
            start_workout(page); log(page, 'bench_1', load, 8)
            b = block(page, 'Bench'); until(lambda: b.is_visible())
            line = '%s kg more than your best (60 kg × 8, %s).' % (('10', '0.5')[load != 70], BACK_TXT)
            check('%s kg: %s' % (load, line[:20]), line in b.inner_text() and len(b.locator('p').all()) == 1, b.inner_text())
        session_ok(pw, be, s2, '%s' % load, width=390)

    # ---- 3. bodyweight reps, and the finish screen with two records
    be = Backend(); seed(be)
    def s3(page):
        start_workout(page); log(page, 'bench_1', 65, 8)
        page.get_by_role('button', name=re.compile('Next exercise', re.I)).first.click(); page.wait_for_selector('#f-pull_1-reps', state='visible'); page.wait_for_timeout(300)
        log(page, 'pull_1', None, 8)
        b = block(page, 'Pull'); until(lambda: b.is_visible())
        check('reps: 3 more than 5', ('3 reps more than your best (5 reps, %s).' % BACK_TXT) in b.inner_text(), b.inner_text())
        page.wait_for_timeout(900); page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go')
        page.wait_for_selector('.fin-prs li', timeout=6000)
        fin = page.locator('.fin').inner_text()
        check('the finish screen: two blocks', page.locator('.fin-prs li').count() == 2, fin)
        check('and a line for the session', '2 lifts beat their previous best today.' in fin and 'A strong session' not in fin, fin)
        check('each block says what it beat', ('5 kg more than your best (60 kg × 8, %s).' % BACK_TXT) in fin and ('3 reps more than your best (5 reps, %s).' % BACK_TXT) in fin, fin)
    session_ok(pw, be, s3, 'finish', width=390)

    # ---- 3b. the same weight in the other unit is the same weight: 225 lb logged, 102.06 kg on screen now, and the other way round
    LB = 0.45359237
    def same_weight(page):
        start_workout(page); log(page, 'bench_1', '102.06', 8)
        check('102.06 kg after 225 lb is no record', block(page, 'Bench').is_hidden() and page.locator('.set .pr').count() == 0, page.locator('.ex:not(.off)').first.inner_text())
        check('and it is stored as the same weight', until(lambda: stored_set(be, 'bench_1').get('load') == 225 * LB), stored_set(be, 'bench_1'))
        log(page, 'bench_2', '102.5', 8)
        check('0.44 kg more is one', until(lambda: '0.44 kg more than your best (102.06 kg × 8' in block(page, 'Bench').inner_text()), block(page, 'Bench').inner_text())
    be = Backend(); seed(be, prev=225 * LB); session_ok(pw, be, same_weight, 'the same weight, kg', width=390)
    def last_in_lb(page):
        start_workout(page)
        page.locator('.set:has(#f-bench_1-load) .set-last').click()
        check('Use last time shows 100 kg as 220.5 lb', until(lambda: page.input_value('#f-bench_1-load') == '220.5'), page.input_value('#f-bench_1-load'))
        page.locator('.set:has(#f-bench_1-reps) .set-tick').click()
        check('and stores the 100 kg of last time', until(lambda: stored_set(be, 'bench_1').get('load') == 100), stored_set(be, 'bench_1'))
        check('so it is no record', block(page, 'Bench').is_hidden())
    be = Backend(); seed(be, prev=100); root_data(be)['settings'] = {'weight_unit': 'lb'}; session_ok(pw, be, last_in_lb, 'the same weight, lb', width=390)
    # a log from before now has both numbers in it: Progress does not call the second one a record either
    be = Backend(); seed(be, prev=225 * LB); seed_session(be, days_ago(2), {'bench_1': work_set('bench', 1, 8, 102.06)})
    def progress_too(page):
        page.click('#tab-progress'); page.wait_for_selector('#plist .prow')
        row = page.locator('#plist .prow', has_text='Bench')
        check('Progress: no PR badge for the same weight', row.locator('.p-pr').count() == 0 and 'Same' in row.inner_text(), row.inner_text())
    session_ok(pw, be, progress_too, 'the same weight, Progress', width=390)

    # ---- 4. Dutch
    be = Backend(); seed(be)
    def s4(page):
        start_workout(page); log(page, 'bench_1', 62.5, 8)
        b = block(page, 'Bench'); until(lambda: b.is_visible()); tx = b.inner_text()
        check('Dutch: translated', 'more than your best' not in tx and 'meer dan je beste' in tx, tx)
    session_ok(pw, be, s4, 'nl', width=390, lang='nl')
done()
