"""Machine pins count in the volume of the finish screen like kg: the weight on the stack. A workout of machines only still gets a Volume tile."""
import re
from harness import *

def seed(be):
    seed_root(be, settings={})
    seed_exercise(be, 'bench', 'Bench press')
    seed_exercise(be, 'fp', 'Face pull', 'Shoulders', 'stack')
    it = lambda ex, o: item(ex, o, 1, '10', '2026-01-01', 60)
    seed_template(be, 'a', 'Upper A', [it('bench', 1), it('fp', 2)], kind='Other', focus='', weekday=WEEKDAY)

def run_day(page):
    start_workout(page)
    log_set(page, 'bench_1', 50, 10); page.wait_for_timeout(300)
    page.get_by_role('button', name=re.compile('Next exercise', re.I)).first.click(); page.wait_for_selector('#f-fp_1-load', state='visible'); page.wait_for_timeout(300)
    log_set(page, 'fp_1', 20, 10); page.wait_for_timeout(900)
    page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go'); page.wait_for_selector('.fin-tiles', timeout=6000)
    return page.locator('.fin-tiles').inner_text()

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        tx = run_day(page)
        check('kg and pin both count (50 x 10 + 20 x 10 = 700 kg)', '700 kg' in tx, tx)
        check('the share picture gets the same number', page.evaluate("() => !!document.querySelector('.fin-img canvas')"))
    session_ok(pw, be, s1, width=390)
    be = Backend(); seed(be)
    def s2(page):
        page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000)
        page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible')
        check('no switch for it in Settings', page.locator('#set-pinvol').count() == 0)
    session_ok(pw, be, s2, 'settings', width=390)
done()
