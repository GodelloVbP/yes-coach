"""The finish screen: numbers, records, the share picture, its switches, sharing and saving."""
import re
from harness import *

BACK = days_ago(7)
def seed(be, prev=60):
    seed_root(be)
    seed_exercise(be, 'bench', 'Bench press')
    seed_exercise(be, 'row', 'Row', 'Back')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 2), item('row', 2, 2)], weekday=WEEKDAY)
    seed_session(be, BACK, {'bench_%d' % n: work_set('bench', n, 8, prev) for n in (1, 2)})

def open_day(page):
    start_workout(page, button='text=Start Push day')

def finish(page):
    page.wait_for_timeout(900); page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-go')

with browse() as pw:
    # ---- 1. numbers, records, the picture, saving
    be = Backend(); seed(be)
    def s1(page):
        open_day(page)
        log_set(page, 'bench_1', 65, 8); log_set(page, 'bench_2', 65, 8)
        page.locator('.fchip').nth(1).click(); page.wait_for_selector('#f-row_1-load', state='visible'); log_set(page, 'row_1', 50, 10)
        page.wait_for_timeout(500)
        finish(page)
        page.wait_for_selector('.fin', timeout=5000)
        check('the finish screen opens', page.is_visible('#fin-h') and (page.text_content('#fin-h') == 'Done!' and page.text_content('.fin-name') == 'Push day'), page.text_content('#fin-h'))
        tiles = page.locator('.fin-t').all_text_contents()
        check('working sets counted', any(t.startswith('3') and 'Working sets' in t for t in tiles), tiles)
        vol = 65 * 8 * 2 + 50 * 10
        check('volume added up', any(('%d kg' % vol).replace(',', ' ') in t.replace(' ', ' ') or str(vol) in t.replace(' ', '') for t in tiles), tiles)
        check('a PR is listed', page.locator('.fin-prs li').count() == 1 and 'Bench press' in page.locator('.fin-prs li').first.text_content(), page.locator('.fin-prs').text_content() if page.locator('.fin-prs').count() else 'none')
        check('the picture is drawn at 1080 x 1350', until(lambda: page.evaluate("(() => { const c = document.querySelector('#fin-canvas'); return !!c && c.width === 1080 && c.height === 1350; })()")))
        blank = page.evaluate("""(() => { const c = document.querySelector('#fin-canvas'); const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; const first = [d[0], d[1], d[2]]; for (let i = 0; i < d.length; i += 4 * 97) if (d[i] !== first[0] || d[i+1] !== first[1] || d[i+2] !== first[2]) n += 1; return n; })()""")
        check('the picture is not blank', blank > 200, blank)
        check('weights switch is on by default', page.is_checked('#fin-w'))
        check('no note switch without a note', not page.is_visible('#fin-n'))
        page.uncheck('#fin-w')
        check('the switch is remembered', page.evaluate("JSON.parse(localStorage.getItem('yc-share-w'))") is False)
        page.check('#fin-w')
        check('with no share support the button saves', 'Save picture' in page.text_content('#fin-share'), page.text_content('#fin-share'))
        check('the picture is ready to copy', until(lambda: page.evaluate("!!document.querySelector('#fin-canvas')"))); page.wait_for_timeout(500)
        page.click('#fin-copy')
        check('Copy picture puts a PNG on the clipboard', until(lambda: 'Picture copied.' in page.inner_text('.fin-status')) and page.evaluate("navigator.clipboard.read().then((c) => c[0].types.includes('image/png'))"), page.inner_text('.fin-status'))
        with page.expect_download(timeout=5000) as dl:
            page.click('#fin-share')
        check('a PNG named for the day is downloaded', dl.value.suggested_filename == 'yes-coach-%s.png' % TODAY, dl.value.suggested_filename)
        page.click('#fin-done')
        check('Done closes the screen', until(lambda: page.locator('.fin').count() == 0))
    session_ok(pw, be, s1, 'finish', width=390, init='delete Navigator.prototype.share; delete Navigator.prototype.canShare;')  # desktop Chrome and Edge can share, the headless shell cannot

    # ---- 2. with sharing support and a note
    be = Backend(); seed(be)
    seed_session(be, TODAY, {}, note='Felt strong today')
    def s2(page):
        page.add_init_script("""navigator.canShare = (d) => !!(d && d.files && d.files.length); navigator.share = async (d) => { window.__shared = { n: d.files[0].name, size: d.files[0].size, type: d.files[0].type }; };""")
        open_day(page)
        log_set(page, 'bench_1', 70, 8)
        page.wait_for_timeout(400)
        finish(page)
        page.wait_for_selector('.fin', timeout=5000)
        check('with support the button shares', 'Share picture' in page.text_content('#fin-share'), page.text_content('#fin-share'))
        check('the note switch shows up and is off', page.locator('#fin-n').count() == 1 and not page.is_checked('#fin-n'))
        check('the picture is ready', until(lambda: page.evaluate("!!document.querySelector('#fin-canvas')")))
        page.wait_for_timeout(500)
        page.click('#fin-share')
        check('the picture goes to the share sheet as a PNG file', until(lambda: page.evaluate("!!window.__shared")) and page.evaluate("window.__shared.type") == 'image/png' and page.evaluate("window.__shared.size") > 5000, page.evaluate("window.__shared"))
    session_ok(pw, be, s2, 'share', width=390)

    # ---- 2b. Firefox on Android: it has canShare and ClipboardItem, but takes no files and copies only text
    be = Backend(); seed(be)
    def s2b(page):
        open_day(page)
        log_set(page, 'bench_1', 70, 8)
        page.wait_for_timeout(400)
        finish(page)
        page.wait_for_selector('.fin', timeout=5000)
        check('Firefox on Android: no Copy picture, which cannot work there', page.locator('#fin-copy').count() == 0)
        check('Firefox on Android: the button says what it does, save', 'Save picture' in page.text_content('#fin-share'), page.text_content('#fin-share'))
        check('the picture is there', until(lambda: page.evaluate("!!document.querySelector('#fin-canvas')")))
        page.wait_for_timeout(500)
        with page.expect_download(timeout=5000) as dl:
            page.click('#fin-share')
        check('and it saves the PNG', dl.value.suggested_filename == 'yes-coach-%s.png' % TODAY, dl.value.suggested_filename)
    session_ok(pw, be, s2b, 'firefox android', width=390, ua='Mozilla/5.0 (Android 14; Mobile; rv:146.0) Gecko/146.0 Firefox/146.0',
               init="navigator.canShare = (d) => !(d && d.files && d.files.length); navigator.share = async () => { throw new TypeError('no files'); };")

    # ---- 3. no sets: no finish screen
    be = Backend(); seed(be)
    def s3(page):
        open_day(page)
        page.wait_for_timeout(900); page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click()
        page.wait_for_selector('#finish-delete'); page.wait_for_timeout(500)
        check('nothing logged: no finish screen, the question says nothing to save', page.locator('.fin').count() == 0 and 'Nothing to save' in page.inner_text('.fin-ask') and page.locator('#finish-go').count() == 0)
        page.click('.fin-ask .confirm-keep'); page.wait_for_timeout(300)
        check('Keep going closes it and the workout stays open', page.locator('.fin-ask').count() == 0 and page.locator('#f-bench_1-load').is_visible())
        page.locator('button.skew:visible', has_text=re.compile(r'^\s*Finish', re.I)).first.click(); page.click('#finish-delete'); page.wait_for_selector('#btn-start', timeout=8000)
        check('Delete workout leaves the empty day', page.locator('#session:visible').count() == 0)
    session_ok(pw, be, s3, 'empty', width=390)

    # ---- 4. desktop
    be = Backend(); seed(be)
    def s4(page):
        open_day(page)
        log_set(page, 'bench_1', 65, 8)
        page.wait_for_timeout(400)
        finish(page)
        page.wait_for_selector('.fin', timeout=5000)
        check('desktop: the screen and the picture', until(lambda: page.evaluate("!!document.querySelector('#fin-canvas')")))
    session_ok(pw, be, s4, 'desktop', width=1280)
    no_outside_requests()
done()
