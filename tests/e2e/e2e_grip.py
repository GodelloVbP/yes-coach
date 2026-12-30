"""The workout card after two tickets: another grip of an exercise is one tap away and keeps its own numbers, the set to do now stands in
the list too, the arrows are next to the name, and Copy workout is in the workout's … menu."""
from harness import *

def seed(be):
    seed_root(be)
    seed_exercise(be, 'bench', 'Barbell bench press', library_id='l04'); seed_exercise(be, 'pulldown', 'Lat pulldown', 'Back', library_id='l10')
    seed_exercise(be, 'curl', 'Dumbbell curl', 'Arms')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 3), item('pulldown', 2, 3), item('curl', 3, 1)], weekday=WEEKDAY)

CARD = '.ex:not(.off)'
names = lambda page: [t.strip().split('\n')[0].lower() for t in page.locator('.fchip').all_inner_texts()]
order = lambda be: (doc(be, 'yc/sessions/' + TODAY) or {}).get('order') or []
line = lambda page: ' '.join(page.locator(CARD + ' .set-cur').inner_text().split())
def grip_sheet(page):
    page.locator(CARD + ' .ex-menu-btn').click(); page.locator(CARD + ' .ex-grip').click(); page.wait_for_selector('.sheet [data-grip]')
    return page.locator('.sheet [data-grip]').evaluate_all('(l) => l.map((b) => b.dataset.grip)')

with browse() as pw:
    be = Backend(); seed(be)
    def s1(page):
        start_workout(page); page.wait_for_selector(CARD + ' .set-cur')
        rows = lambda: page.locator(CARD + ' .set-cur, ' + CARD + ' .set:not(.now)').evaluate_all("(l) => l.map((e) => [e.getBoundingClientRect().top, parseInt(e.innerText || e.querySelector('.set-n').innerText)]).sort((a, b) => a[0] - b[0]).map((x) => x[1])")
        page.fill('#f-bench_1-load', '60'); page.fill('#f-bench_1-reps', '8')
        check('the set to do now is in the list, with what is in the big blocks', line(page) == '1 60 kg × 8 Now' or line(page) == '1 60 kg 8 Now', line(page))
        check('every set is in the list, in order', rows() == [1, 2, 3], rows())
        page.locator(CARD + ' .set.now .wstep-up').click()
        check('+ in the block changes the line too', until(lambda: page.input_value('#f-bench_1-load') in line(page) and page.input_value('#f-bench_1-load') != '60'), line(page))
        log_set(page, 'bench_1', 60, 8)
        check('after a set the line moves on, and the order stays', until(lambda: line(page).startswith('2 ')) and rows() == [1, 2, 3], (line(page), rows()))
        bw = page.locator(CARD + ' .set.now .pf').evaluate_all('(l) => l.map((e) => getComputedStyle(e).borderTopWidth)')
        check('the blocks to fill in have a border', len(bw) == 2 and all(b == '2px' for b in bw), bw)
        page.locator(CARD + ' .set-cur').click(); check('a tap on the line goes to its block', page.evaluate('document.activeElement.id') == 'f-bench_2-load')
        page.locator('.fchip').nth(2).click()
        check('one set only: the block says it all', until(lambda: page.locator(CARD + ' .set.now #f-curl_1-load').count() == 1) and page.locator(CARD + ' .set-cur').is_hidden())
    session_ok(pw, be, s1, 'the list', width=378)

    be = Backend(); seed(be)
    def s2(page):
        start_workout(page)
        up, down = page.locator(CARD + ' .ex-up'), page.locator(CARD + ' .ex-down')
        boxes = [b.bounding_box() for b in (up, down)]; head = page.locator(CARD + ' .ex-name').bounding_box()
        check('both arrows stand next to the name, 44 px', all(b['width'] >= 44 and b['height'] >= 44 and b['x'] >= head['x'] + head['width'] - 1 and b['y'] < head['y'] + head['height'] for b in boxes), (boxes, head))
        check('the first cannot go up', up.is_disabled() and down.is_enabled() and down.get_attribute('aria-label') == 'Move Barbell bench press down', down.get_attribute('aria-label'))
        page.locator(CARD + ' .ex-menu-btn').click(); check('they are not in the menu as well', not re.search(r'move (up|down)', page.locator(CARD + ' .ex-menu').inner_text().lower())); page.keyboard.press('Escape')
        down.click()
        check('down moves it one place', until(lambda: order(be)[:2] == ['pulldown', 'bench']), order(be))
        check('and the arrow keeps the focus', page.evaluate("document.activeElement.classList.contains('ex-down')"))
        page.locator(CARD + ' .ex-down').click()
        check('last: down is off, the focus goes to up', until(lambda: order(be) == ['pulldown', 'curl', 'bench']) and page.locator(CARD + ' .ex-down').is_disabled() and page.evaluate("document.activeElement.classList.contains('ex-up')"), order(be))
        # another grip after a move: still right below its own exercise
        page.locator('.fchip').nth(0).click(); page.wait_for_selector(CARD + ' #f-pulldown_1-load')
        g = grip_sheet(page); check('a pulldown has all three grips', g == ['wide', 'close', 'reverse'], g)
        page.click('.sheet [data-grip=wide]')
        check('the wide one comes right below it', until(lambda: order(be) == ['pulldown', 'pulldown-wide-grip', 'curl', 'bench']), order(be))
        e = doc(be, 'yc/exercises/pulldown-wide-grip') or {}
        check('as an exercise of its own, counted the same', e.get('name') == 'Lat pulldown (wide grip)' and e.get('variant_of') == 'pulldown' and e.get('unit') == 'kg', e)
        page.locator('.fchip').nth(0).click(); page.wait_for_selector(CARD + ' #f-pulldown_1-load')
        g = grip_sheet(page); check('a grip that is there already is not offered again', g == ['close', 'reverse'], g)
        page.click('.sheet [data-grip=close]')
        e = lambda: doc(be, 'yc/exercises/close-grip-lat-pulldown') or {}
        check('the close one is the exercise from the library, in kg like its base', until(lambda: e().get('library_id') == 'l104') and e().get('name') == 'Close-grip lat pulldown' and e().get('unit') == 'kg', e())
        page.click('#toast-undo'); check('Undo takes it out of today', until(lambda: not any('close' in n for n in names(page))), names(page))
    session_ok(pw, be, s2, 'arrows and grips', width=360)

    # one you already have is used, with its log; no grips where they make no sense
    be = Backend(); seed(be); seed_exercise(be, 'cgbp', 'Close-grip bench press', 'Arms', library_id='l164')
    def s3(page):
        start_workout(page); g = grip_sheet(page); check('a bench press: wide and close', g == ['wide', 'close'], g)
        page.click('.sheet [data-grip=close]'); check('your own close-grip bench press is used', until(lambda: order(be)[:2] == ['bench', 'cgbp']) and doc(be, 'yc/exercises/close-grip-bench-press') is None, order(be))
        page.locator(CARD + ' .ex-menu-btn').click(); check('a grip version offers no other grips', page.locator(CARD + ' .ex-grip').count() == 0); page.keyboard.press('Escape')
        page.locator('.fchip').nth(3).click(); page.wait_for_selector(CARD + ' #f-curl_1-load'); page.locator(CARD + ' .ex-menu-btn').click()
        check('nor does a dumbbell curl', page.locator(CARD + ' .ex-grip').count() == 0)
    session_ok(pw, be, s3, 'grips you have', width=390)

    be = Backend(); seed(be)
    CLIP = "Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: (t) => { if (window.__no) return Promise.reject(new Error('no')); window.__t = t; return Promise.resolve(); } } });"
    def s4(page):
        start_workout(page); log_set(page, 'bench_1', 60, 8)
        check('Copy workout is not at the bottom', 'copy workout' not in page.text_content('.sess-foot').lower())
        page.click('#sb-more'); page.click('#m-copy')
        check('it copies from the … menu at the top and says so', until(lambda: 'Barbell bench press' in (page.evaluate('window.__t') or '')) and until(lambda: 'Copied' in page.inner_text('#toast-text')), page.evaluate('window.__t'))
        page.evaluate("window.__no = true; document.execCommand = () => false"); page.click('#sb-more'); page.click('#m-copy')
        check('blocked: the text is shown, to copy by hand', until(lambda: page.locator('.copy-out textarea').is_visible()) and 'Barbell bench press' in page.input_value('.copy-out textarea') and 'blocked' in page.inner_text('.copy-out'))
    session_ok(pw, be, s4, 'copy workout', width=390, init=CLIP)

    # the longest names, in the language with the longest words
    be = Backend(); seed(be); seed_exercise(be, 'inc', 'Incline dumbbell press', library_id='l03')
    seed_template(be, 'push', 'Push day', [item('inc', 1, 3), item('bench', 2, 3)], weekday=WEEKDAY)
    def s5(page):
        page.wait_for_selector('#btn-start'); page.click('#btn-start'); page.wait_for_selector(CARD + ' .ex-name'); page.wait_for_timeout(400)
        n = page.evaluate("(() => { const e = document.querySelector('.ex:not(.off) .ex-name'); e.style.overflowWrap = 'normal'; const r = [e.textContent, e.scrollWidth, e.clientWidth, document.documentElement.scrollWidth - document.documentElement.clientWidth]; e.style.overflowWrap = ''; return r; })()")
        check('German names at 360 px: no word is broken, nothing sticks out', 'Schrägbankdrücken' in n[0] and n[1] <= n[2] and n[3] <= 0, n)
    session_ok(pw, be, s5, 'long name', width=360, lang='de', init="localStorage.setItem('yc-lang-ex', '1')")
    no_outside_requests()
done()
