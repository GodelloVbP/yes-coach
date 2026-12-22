"""New personal records hit hard: the PR tag slams in when you tick the set, the finish screen slides the records in. Nothing moves with reduced motion."""
import re
import harness
from harness import *

harness.MOTION = True  # this file is about what moves

BACK = days_ago(5)
def seed(be):
    seed_root(be)
    for ex, nm, g in (('bench', 'Bench press', 'Chest'), ('row', 'Row', 'Back')):
        seed_exercise(be, ex, nm, g)
    seed_template(be, 'push', 'Push day', [item('bench', 1, 2), item('row', 2, 2)], weekday=WEEKDAY)
    seed_session(be, BACK, {'%s_%d' % (ex, n): work_set(ex, n) for ex in ('bench', 'row') for n in (1, 2)})

def open_day(page, reduced=False):
    if reduced: page.emulate_media(reduced_motion='reduce')
    start_workout(page, button='text=Start Push day', settle=0)
    if page.is_visible('#focus-toggle'): page.click('#focus-toggle')  # all exercises, so every field is on the page
    page.wait_for_timeout(300)

def anim(page, sel): return page.evaluate("(s) => getComputedStyle(document.querySelector(s)).animationName", sel)
ROW = '.set:has(#f-bench_1-load)'

with browse() as pw:
    be = Backend(); seed(be)
    def normal(page):
        open_day(page)
        log_set(page, 'bench_1', 50, 8)
        check('no record, no tag', page.locator(ROW + ' .pr').count() == 0)
        tick(page, 'bench_1')  # untick, then tick a record
        page.fill('#f-bench_1-load', '70'); tick(page, 'bench_1')
        check('a record shows the PR tag', until(lambda: page.locator(ROW + ' .pr').count() == 1))
        check('the tag slams in', until(lambda: 'slam' in (page.get_attribute(ROW + ' .pr', 'class') or '')))
        check('the slam animation is running', anim(page, ROW + ' .pr') == 'pr-slam', anim(page, ROW + ' .pr'))
        check('the row takes the hit', 'pr-hit' in (page.get_attribute(ROW, 'class') or '') and anim(page, ROW) == 'pr-hit', anim(page, ROW))
        log_set(page, 'bench_2', 71, 8); log_set(page, 'row_1', 65, 8)
        until(lambda: page.locator('.set:has(#f-row_1-load) .pr').count() == 1)
        # a reload shows the tag without the slam, once the sets are saved (the app asks before leaving with unsent sets)
        check('the sets are saved before the reload', settled(page))
        page.reload()
        until(lambda: page.is_visible('#resume-btn') or page.is_visible('#f-bench_1-load'), 10)
        if page.is_visible('#resume-btn'): page.click('#resume-btn')
        page.wait_for_selector('#f-bench_1-load', state='attached')
        # one tag per exercise, on its best set: 71 kg on set 2 beats 70 kg on set 1
        B2 = '.set:has(#f-bench_2-load)'
        check('after a reload the tag is there, on the best set', until(lambda: page.locator(B2 + ' .pr').count() == 1) and page.locator(ROW + ' .pr').count() == 0)
        check('and it does not slam again', 'slam' not in (page.get_attribute(B2 + ' .pr', 'class') or ''))
        page.wait_for_timeout(900); page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go')
        page.wait_for_selector('.fin-prs li', state='attached')
        n = page.locator('.fin-prs li').count()
        check('the finish screen lists the records', n >= 2, n)
        check('records slide in', anim(page, '.fin-prs li') == 'pr-slide', anim(page, '.fin-prs li'))
        check('their tags slam', anim(page, '.fin-prs .pr') == 'pr-slam', anim(page, '.fin-prs .pr'))
        check('one after another', page.evaluate("[...document.querySelectorAll('.fin-prs li')].map((l) => parseFloat(getComputedStyle(l).animationDelay)).every((d, i, a) => i === 0 || d > a[i - 1])"))
        check('no horizontal overflow', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, normal, width=390)

    be = Backend(); seed(be)
    def calm(page):
        open_day(page, reduced=True)
        log_set(page, 'bench_1', 70, 8)
        check('reduced motion: the PR tag shows', until(lambda: page.locator(ROW + ' .pr').count() == 1))
        check('reduced motion: nothing animates on the row', anim(page, ROW + ' .pr') == 'none' and anim(page, ROW) == 'none', (anim(page, ROW + ' .pr'), anim(page, ROW)))
        page.wait_for_timeout(900); page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go')
        page.wait_for_selector('.fin-prs li', state='attached')
        check('reduced motion: the finish records are plain', anim(page, '.fin-prs li') == 'none' and anim(page, '.fin-prs .pr') == 'none')
    session_ok(pw, be, calm, 'reduced motion', width=390)
    no_outside_requests()
done()
