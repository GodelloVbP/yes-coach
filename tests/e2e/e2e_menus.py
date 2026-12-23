"""The menus of December 2026: Back never throws you out of the app from inside it, a reload and a tab bring you back where you were, More is a
list of pages, the exercise menu is in groups, and the old menus come back with the switch under More, Appearance or with newMenu: false."""
import re, harness
from harness import *

HERE = "() => ({ view: ['home','train','plan','exercises','progress','food','feedback','settings','news'].find((v) => !document.querySelector('#v-' + v).hidden), session: !document.querySelector('#session').hidden && !document.querySelector('#v-train').hidden, hash: location.hash, n: history.state && history.state.yc })"
VAL = "(id) => document.querySelector('#more-' + id + ' .more-val').textContent"

OUTSIDE = BASE.replace('index.html', 'privacy.html')  # a page that is not the app, to see when Back leaves it

def full():
    be = Backend(); seed_root(be); seed_push_day(be)
    for d in range(3, 60, 3): seed_session(be, days_ago(d), {'bench_%d' % n: work_set('bench', n, load=60 + (60 - d) // 6) for n in (1, 2, 3)})
    for d in range(0, 12): seed_food(be, days_ago(d), {'e%d' % i: {'name': 'Oats %d' % i, 'p': 12, 'c': 50, 'f': 6, 'at': i} for i in range(6)})
    return be

def here(page): return page.evaluate(HERE)

def is_at(page, view, n=None, session_open=None):
    def ok():
        h = here(page)
        return h['view'] == view and (n is None or h['n'] == n) and (session_open is None or h['session'] == session_open)
    return until(ok)

def fresh(page, sel='#btn-start'):
    """The app opened from its own address, as from the home screen; one tap, because browsers only keep steps after a touch."""
    page.goto(OUTSIDE); page.goto(BASE); page.wait_for_selector(sel, timeout=8000)

def back(page): page.evaluate('history.back()')

if __name__ == '__main__' and not OLD_MENUS:
  with browse() as pw:
    # ---- Back: from every page to the page above it, then Train, then out
    def s1(page):
        fresh(page)
        check('Train is the first step', is_at(page, 'train', 1), here(page))
        for tab in ('plan', 'progress', 'food', 'settings'):
            page.click('#tab-' + tab); check(tab + ' is one step up', is_at(page, tab, 2), here(page))
            check(tab + ' has its own address', here(page)['hash'] == '#' + tab, here(page))
            back(page); check('Back from %s goes to Train' % tab, is_at(page, 'train', 1), here(page))
        page.click('#tab-plan'); page.click('#tab-food'); page.click('#tab-progress')
        check('tabs do not pile up', is_at(page, 'progress', 2), here(page))
        back(page); check('one Back after three tabs is Train', is_at(page, 'train', 1), here(page))
        page.evaluate('history.back()'); page.wait_for_timeout(400)
        check('Back on Train leaves the app', page.url == OUTSIDE, page.url)
    session_ok(pw, full(), s1, 'back from tabs')

    # ---- a workout: Back closes what is open on top, then leaves the workout running
    def s2(page):
        fresh(page); page.click('#btn-start'); page.wait_for_selector('#f-bench_1-load', state='visible')
        check('a workout is a step', is_at(page, 'train', 2, True), here(page))
        log_set(page, 'bench_1', 60, 8)
        page.click('#sb-more'); check('the workout menu is a step', until(lambda: here(page)['n'] == 3), here(page))
        back(page); check('Back closes the workout menu', until(lambda: page.is_hidden('#sb-menu')) and here(page)['session'])
        page.locator('.ex:not(.off) .ex-menu-btn').first.click(); check('the exercise menu opens', page.locator('.ex-menu:not([hidden])').count() == 1)
        back(page); check('Back closes the exercise menu', until(lambda: page.locator('.ex-menu:not([hidden])').count() == 0) and here(page)['session'])
        page.click('#sb-more'); page.click('#m-delete'); page.wait_for_selector('#delete-day-go')
        back(page); check('Back answers Keep to a question', until(lambda: page.locator('#delete-day-go').count() == 0) and here(page)['session'])
        check('and the history is back at the workout', until(lambda: here(page)['n'] == 2), here(page))
        back(page); check('Back leaves the workout for Train', is_at(page, 'train', 1, False), here(page))
        check('the workout is still open', page.is_visible(RESUME) and ('1 of' in page.inner_text('#today-card') if LOOK2 else '1/' in page.inner_text('#resume-text')), page.inner_text('#pickday'))
        page.click(RESUME); check('Resume brings it back', is_at(page, 'train', 2, True))
        page.reload(); page.wait_for_selector('#f-bench_1-load', state='visible')
        check('a reload stays in the workout', here(page)['session'])
        page.click('#sb-back'); check('the arrow does what Back does', is_at(page, 'train', 1, False), here(page))
        page.click(RESUME); is_at(page, 'train', 2, True)
        page.click('#sb-more'); page.click('#m-finish')
        for _ in range(3):
            if page.locator('.fin').count(): break
            if page.locator('.ydlg .confirm button').count(): page.locator('.ydlg .confirm button').first.click()
            page.wait_for_timeout(300)
        page.wait_for_selector('.fin')
        back(page); check('Back closes the finish screen', until(lambda: page.locator('.fin').count() == 0) and here(page)['view'] == 'train', here(page))
        check('the page can scroll again', page.evaluate("!document.body.classList.contains('fin-open')"))
    session_ok(pw, full(), s2, 'back in a workout')

    # ---- pages below a tab
    def s3(page):
        up = (lambda n: is_at(page, 'plan', n + 1)) if LOOK2 else (lambda n: is_at(page, 'plan', n))  # the new look has the page Workouts between the two
        fresh(page); plan_workout(page, 'Push day')
        check('Edit day is a step below Plan', up(3), here(page))
        check('its name is in the top bar', page.inner_text('#menu-cur').lower() == ('push day' if LOOK2 else 'edit day') and page.is_visible('#nav-back'), page.inner_text('#menu-cur'))
        check('and not a second time on the page', page.locator('#editor .bar h2').count() == 0)
        page.fill('#ed-name', 'Push A'); back(page)
        check('Back from Edit day goes to Plan', until(lambda: page.locator('#ed-name').count() == 0) and up(2), here(page))
        check('what you typed is saved', until(lambda: 'push a' in page.inner_text('#editor').lower()))
        plan_workout(page, 'Push A')
        page.reload(); check('a reload stays on Edit day', until(lambda: page.locator('#ed-name').count() == 1))
        page.click('#nav-back'); check('the arrow goes to Plan', until(lambda: page.locator('#ed-name').count() == 0) and is_at(page, 'plan', 2), here(page))
        page.click('#tab-settings')
        for row, view in (('exercises', 'exercises'), ('feedback', 'feedback'), ('news', 'news')):
            page.click('#more-' + row); check(row + ' opens below More', is_at(page, view, 3), here(page))
            check(row + ' has the arrow', page.is_visible('#nav-back'))
            check('More stays marked in the bar', page.evaluate("document.querySelector('#tab-settings').classList.contains('in-more')"))
            back(page); check('Back from %s goes to More' % row, is_at(page, 'settings', 2) and page.is_visible('#more-list'), here(page))
        page.click('#more-look'); check('Appearance opens as a page', page.is_visible('#look-row') and page.is_hidden('#more-list'))
        check('it has an address', until(lambda: here(page)['hash'] == '#settings/look'), here(page))
        page.locator('#look-row [role=radio]', has_text='Dark').click()
        page.reload(); check('a reload stays on Appearance', until(lambda: page.is_visible('#look-row')))
        page.click('#nav-back'); check('the row says Dark', until(lambda: page.is_visible('#more-list')) and page.evaluate(VAL, 'look') == 'Dark', page.evaluate(VAL, 'look'))
        page.click('#more-logging'); page.locator('#wunit-row [role=radio]', has_text='lb').click(); back(page)
        check('the row says lb', until(lambda: page.evaluate(VAL, 'logging') == 'lb'), page.evaluate(VAL, 'logging'))
        page.click('#more-backup'); check('Export and backup is one page', page.is_visible('#ex-copy') and page.is_visible('#ex-json') and page.is_hidden('#wunit-row'))
        page.click('#tab-settings'); check('tapping More goes to its list', until(lambda: page.is_visible('#more-list')) and is_at(page, 'settings', 2), here(page))
        rows = page.evaluate("[...document.querySelectorAll('#more-list .more-row')].filter((b) => b.getClientRects().length).map((b) => b.id)")
        check('at most fourteen rows', 10 <= len(rows) <= (14 if LOOK2 else 13), rows)  # twelve, and Tutorial; in the new look Training days and Privacy too
        check('rows are 44 px or taller', page.evaluate("[...document.querySelectorAll('#more-list .more-row')].filter((b) => b.getClientRects().length).every((b) => b.getBoundingClientRect().height >= 44)"))
        page.click('#more-account'); page.click('#acct-del'); page.click('#acct-backup')
        check('Go to Full backup opens that page', until(lambda: page.is_visible('#ex-json')) and here(page)['view'] == 'settings')
    session_ok(pw, full(), s3, 'pages below a tab')

    # ---- where you were
    def s4(page):
        fresh(page)
        if LOOK2: page.set_viewport_size({'width': 390, 'height': 440})  # the page is shorter in the new look
        page.click('#tab-progress'); page.wait_for_timeout(500); y = min(700, page.evaluate('document.documentElement.scrollHeight - innerHeight')); page.evaluate('(y) => window.scrollTo(0, y)', y); page.wait_for_timeout(200)
        page.click('#tab-food'); page.wait_for_timeout(200); check('another tab starts at its top', page.evaluate('scrollY') == 0)
        page.click('#tab-progress'); check('Progress is where you left it', y > 100 and until(lambda: abs(page.evaluate('scrollY') - y) < 3), page.evaluate('scrollY'))
        page.click('#tab-progress'); check('tapping it again goes to the top', until(lambda: page.evaluate('scrollY') == 0), page.evaluate('scrollY'))
        page.click('#tab-settings'); page.click('#more-exercises'); page.wait_for_selector('#xl-list .xl-row'); page.evaluate('window.scrollTo(0, 600)'); page.wait_for_timeout(150)
        back(page); page.wait_for_timeout(300); check('More is at its top after Back', page.evaluate('scrollY') == 0)
        page.click('#tab-progress'); is_at(page, 'progress', 2)
        page.reload(); check('a reload stays on Progress', until(lambda: here(page)['view'] == 'progress' and page.is_visible('#ptabs')), here(page))
        back(page); check('and Back still goes to Train', is_at(page, 'train', 1), here(page))
        page.evaluate('history.forward()'); check('Forward goes to Progress again', is_at(page, 'progress', 2), here(page))
    session_ok(pw, full(), s4, 'where you were')

    # ---- food: the card, the calories switch, and a jump to About you that comes back to Food
    def s5(page):
        fresh(page); page.click('#tab-food'); page.wait_for_selector('#fd-body:not([hidden])')
        food_page(page, 'targets'); check('Show calories is on the page', until(lambda: page.is_visible('#set-cal')) and not page.is_checked('#set-cal'))
        page.click('#set-cal'); check('and works there', until(lambda: page.is_visible('#fd-t-kcal')) and until(lambda: (root_data(be).get('settings') or {}).get('show_calories') is True), root_data(be).get('settings'))
        page.locator('#fd-sug button').first.click(); check('Add your details opens About you', until(lambda: page.is_visible('#me-fields')))
        back(page); check('Back returns to Food, not to More', is_at(page, 'food', 3 if LOOK2 else 2), here(page))
    be = full(); session_ok(pw, be, s5, 'food')

    # ---- the plan builder: Back goes one question back
    def s6(page):
        fresh(page); page.click('#tab-plan'); (page.click('#pl-ai'), page.click('#wz-new')) if LOOK2 else (page.locator('#editor button', has_text='Ask your AI').click(), page.locator('#editor button', has_text='Build a new plan').click())
        page.wait_for_selector('#wz-qh'); q1 = page.inner_text('#wz-qh'); page.locator('.wz-opt').first.click()
        check('the second question', until(lambda: page.inner_text('#wz-qh') != q1))
        back(page); check('Back goes to the first question', until(lambda: page.inner_text('#wz-qh') == q1), page.inner_text('#wz-qh'))
        back(page); check('Back again closes the builder', until(lambda: page.is_hidden('#intro')) and here(page)['view'] == 'train', here(page))
    session_ok(pw, full(), s6, 'plan builder')

    # ---- the exercise menu: groups, values, arrow keys
    def s7(page):
        start_workout(page); card = page.locator('.ex:not(.off)').first; card.locator('.ex-menu-btn').click()
        groups = page.evaluate("[...document.querySelectorAll('.ex:not(.off) .ex-menu')][0].querySelectorAll('.mi-grp').length")
        items = card.locator('.ex-menu [role=menuitem]:visible').all_inner_texts()
        check('three groups', groups == 3, groups); check('at most eight items, Remove last', len(items) <= 8 and 'remove' in items[-1].lower(), items)
        check('the step and the measure are named', any('weight step' in i.lower() and 'kg' in i.lower() for i in items) and any('measure' in i.lower() for i in items), items)
        check('it is announced as a menu', card.locator('.ex-menu-btn').get_attribute('aria-haspopup') == 'menu' and card.locator('.ex-menu').get_attribute('role') == 'menu')
        page.keyboard.press('End'); check('End goes to Remove', 'remove' in page.evaluate('document.activeElement.textContent').lower())
        page.keyboard.press('ArrowDown'); check('arrow down goes round to the first', page.evaluate("document.activeElement === [...document.querySelectorAll('.ex:not(.off) .ex-menu [role=menuitem]')].find((b) => !b.disabled && b.getClientRects().length)"))
        page.keyboard.press('Escape'); check('Escape closes and returns to the button', page.locator('.ex-menu:not([hidden])').count() == 0 and page.evaluate("document.activeElement.classList.contains('ex-menu-btn')"))
        card.locator('.ex-menu-btn').click(); card.locator('.ex-sug-undo').click(); card.locator('.ex-menu-btn').click()
        check('Suggestion says Off', 'off' in card.locator('.ex-sug-undo').inner_text().lower(), card.locator('.ex-sug-undo').inner_text()); page.keyboard.press('Escape')
        card.locator('.ex-menu-btn').click(); card.locator('.ex-measure').click(); check('Measure offers minutes', until(lambda: 'minutes' in card.locator('.ex-measure-box').inner_text().lower()), card.locator('.ex-measure-box').inner_text())
        card.locator('.ex-measure-box .confirm-keep').click(); check('Keep closes it', until(lambda: card.locator('.ex-measure-box').is_hidden()))
        card.locator('.ex-menu-btn').click(); card.locator('.ex-measure').click(); card.locator('.ex-measure-box button', has_text='Minutes').click()
        check('Minutes switches the exercise', until(lambda: (doc(be7, 'yc/exercises/bench') or {}).get('unit') == 'min'), doc(be7, 'yc/exercises/bench'))
    be7 = full(); session_ok(pw, be7, s7, 'exercise menu')

    # ---- the way back to the old menus, on this device and for everyone
    TABS = "[...document.querySelectorAll('.mainnav .tab:not([hidden]):not(.tab-sub)')].filter((t) => t.getClientRects().length).length"
    def s8(page):
        fresh(page); page.wait_for_selector('#tab-feedback:not([hidden])', state='attached'); check('five tabs', until(lambda: page.evaluate(TABS) == 5), page.evaluate(TABS))
        page.click('#tab-settings'); page.click('#more-look'); page.locator('#menu-row [role=radio]', has_text='Old').click()
        page.wait_for_selector('#v-settings .set-tog', state='visible', timeout=8000); page.wait_for_selector('#tab-feedback:not([hidden])')
        check('Old brings the six tabs and the folds back', page.evaluate(TABS) == 6 and page.locator('#more-list').count() == 0, page.evaluate(TABS))
        page.locator('#look .set-tog').click(); check('the choice is still there', until(lambda: page.is_visible('#menu-row')))
        page.locator('#menu-row [role=radio]', has_text='New').click(); page.wait_for_selector('#more-list', state='visible', timeout=8000)
        check('New goes forward again', until(lambda: page.evaluate(TABS) == 5), page.evaluate(TABS))
    session_ok(pw, full(), s8, 'the switch')
    def new_menu(page, v):
        page.route('**/config.js*', lambda r: r.fulfill(content_type='text/javascript', body=re.sub(r"newMenu: ('try'|true|false)", 'newMenu: ' + v, (pathlib.Path(REPO) / 'config.js').read_text())))
    def off(page):
        new_menu(page, 'false')
        page.goto(OUTSIDE); page.goto(BASE); page.wait_for_selector('#btn-start', timeout=8000); page.wait_for_selector('#tab-feedback:not([hidden])')
        check('newMenu: false gives everyone the old menus', page.evaluate(TABS) == 6 and not page.evaluate("document.documentElement.classList.contains('menu2')"))
        page.click('#tab-settings'); page.wait_for_selector('#v-settings .set-tog', state='visible'); page.locator('#look .set-tog').click()
        check('and hides the choice', page.is_hidden('#menu-pick')); check('the old menus leave the address alone', here(page)['hash'] == '' and here(page)['n'] is None, here(page))
    session_ok(pw, full(), off, 'config off')

    # ---- newMenu: 'try': the old app for everyone, and the new one on a device that taps the line under Appearance five times
    IS = "['menu2', 'look2'].map((c) => document.documentElement.classList.contains(c))"
    def appearance(page):
        page.click('#tab-settings'); page.wait_for_selector('#look .set-tog', state='visible'); page.locator('#look .set-tog').click(); page.wait_for_selector('#look-note', state='visible')
    def trial(page):
        new_menu(page, "'try'"); fresh(page); check('try: a device that chose nothing has the old menus and look', page.evaluate(IS) == [False, False] and page.evaluate(TABS) == 6, page.evaluate(IS))
        page.click('#tab-settings'); page.click('#more-news'); page.wait_for_selector('#v-news', state='visible'); news = page.evaluate("document.querySelector('#v-news').textContent"); check("What's new does not mention the new ones", 'ChatGPT or Claude' in news and 'has a new design' not in news and 'simpler menus' not in news)
        check('no button for it either', page.is_hidden('#try-new')); appearance(page); check('and there is no choice to see', page.is_hidden('#menu-pick') and page.is_hidden('#look2-pick'))
        for _ in range(4): page.click('#look-note')
        page.wait_for_timeout(1300); page.click('#look-note'); page.wait_for_timeout(500); check('four taps and a late one do nothing', page.evaluate(IS) == [False, False] and page.evaluate("localStorage.getItem('yc-menu')") is None)
        page.wait_for_timeout(1300)
        for _ in range(5): page.click('#look-note')
        page.wait_for_function("() => document.documentElement.classList.contains('look2')", timeout=8000); page.wait_for_selector('#look2-row', state='visible', timeout=8000)
        check('five taps in a row turn both on', page.evaluate(IS) == [True, True] and page.evaluate(TABS) == 5, page.evaluate(IS)); check('on the page with the two choices', page.is_visible('#menu-row') and page.is_visible('#look2-row'))
        page.reload(); page.wait_for_selector('#look2-row', state='visible', timeout=8000); check('a reload keeps them', page.evaluate(IS) == [True, True])
        page.locator('#look2-row [role=radio]', has_text='Old').click(); page.wait_for_function("() => !document.documentElement.classList.contains('look2')", timeout=8000); page.wait_for_selector('#menu-row', state='visible', timeout=8000); check('the look can go alone', page.evaluate(IS) == [True, False])
        page.locator('#menu-row [role=radio]', has_text='Old').click(); page.wait_for_function("() => !document.documentElement.classList.contains('menu2')", timeout=8000)
        appearance(page); check('Old goes back, and the choice stays on this device', page.evaluate(TABS) == 6 and page.is_visible('#menu-row'))
        page.locator('#menu-row [role=radio]', has_text='New').click(); page.wait_for_selector('#more-list', state='visible', timeout=8000); check('and New comes back', page.evaluate(IS)[0])
        page.click('#more-news'); page.wait_for_selector('#v-news', state='visible'); check("there What's new does tell about them", 'simpler menus' in page.evaluate("document.querySelector('#v-news').textContent"))
    def launch(page):
        new_menu(page, 'true'); fresh(page); check('true: new for a device that chose nothing', page.evaluate(IS) == [True, True])
        page.click('#tab-settings'); page.click('#more-look'); check('with the way back', until(lambda: page.is_visible('#menu-row') and page.is_visible('#look2-row')))
    harness.DEFAULT_MENUS = True
    # the owner has a button for it on top of More; nobody else sees it
    def owner(page):
        new_menu(page, "'try'"); fresh(page); page.click('#tab-settings'); check('the owner has a button for the new ones on top of More', until(lambda: page.is_visible('#try-new-go')))
        page.click('#try-new-go'); page.wait_for_function("() => document.documentElement.classList.contains('look2')", timeout=8000); page.wait_for_selector('#look2-row', state='visible', timeout=8000)
        check('one tap turns both on, and the button is gone', page.evaluate(IS) == [True, True] and page.is_hidden('#try-new'), page.evaluate(IS))
    # two quick taps zoom in only where the device asked for it: read from every element on the page, because a scrolling list does not take the rule over
    ZOOM = "() => [document.documentElement, ...document.querySelectorAll('body, body *')].filter((e) => ['auto', 'pinch-zoom'].includes(getComputedStyle(e).touchAction)).length"
    def tapzoom(page):
        new_menu(page, 'true'); fresh(page); check('two quick taps do not zoom in, anywhere on the page', page.evaluate(ZOOM) == 0, page.evaluate(ZOOM))
        page.click('#tab-settings'); page.click('#more-access'); check('the choice is under Accessibility, off', page.is_visible('#set-tapzoom') and not page.is_checked('#set-tapzoom'))
        page.check('#set-tapzoom'); check('on: they zoom in', page.evaluate(ZOOM) > 100, page.evaluate(ZOOM))
        page.reload(); page.wait_for_selector('#set-tapzoom', state='visible', timeout=8000); check('and it stays on after a reload', page.is_checked('#set-tapzoom') and page.evaluate(ZOOM) > 100)
        page.uncheck('#set-tapzoom'); check('off again', page.evaluate(ZOOM) == 0, page.evaluate(ZOOM))
    session_ok(pw, full(), trial, 'try'); session_ok(pw, full(), launch, 'new for everyone'); session_ok(pw, full(), tapzoom, 'double tap')
    be = full(); be.admins = [OWNER]; session_ok(pw, be, owner, 'owner', uid=OWNER)
    harness.DEFAULT_MENUS = False

    # ---- the phone's text at 200%: rows, pages and the exercise menu stay on the screen
    def big(page):
        fresh(page); page.evaluate("document.documentElement.style.fontSize = '200%'; window.dispatchEvent(new Event('resize'))"); page.wait_for_timeout(300)
        wide = lambda: page.evaluate("document.documentElement.scrollWidth - innerWidth")
        open_more(page); check('large text: More does not scroll sideways', wide() <= 0, wide())
        out = page.evaluate("[...document.querySelectorAll('#more-list .more-row:not([hidden]) > *')].filter((e) => { const r = e.getBoundingClientRect(); return r.width && r.right > innerWidth; }).map((e) => e.textContent)")
        check('and every row is whole', not out, out)
        page.click('#tab-train'); page.click('#btn-start'); page.locator('.ex:not(.off) .ex-menu-btn').click()
        m = page.locator('.ex:not(.off) .ex-menu').bounding_box(); check('large text: the exercise menu is on the screen', m['x'] >= 0 and m['x'] + m['width'] <= 360, m)
    session_ok(pw, full(), big, 'large text', width=360, lang='de')

    # ---- the app on an iPhone's home screen: a swipe from the left edge does what the back button does, and the phone's own swipe has nowhere to go
    def home_screen(page):
        cdp = page.context.new_cdp_session(page); cdp.send('Emulation.setTouchEmulationEnabled', {'enabled': True})
        def touch(kind, x=None, y=None): cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [] if x is None else [{'x': x, 'y': y}]})
        def swipe(x0, x1, y0=420, y1=420, hold=None):
            touch('touchStart', x0, y0)
            for i in range(1, 9): touch('touchMove', x0 + (x1 - x0) * i / 8, y0 + (y1 - y0) * i / 8)
            if hold: hold()
            touch('touchEnd'); page.wait_for_timeout(120)
        where = lambda: page.evaluate("() => { const v = [...document.querySelectorAll('.view')].find((x) => x.getClientRects().length); return [v && v.id, document.querySelector('#menu-cur').textContent, !document.querySelector('#nav-back').hidden, !!document.querySelector('.sheet-wrap'), !document.querySelector('#session').hidden && !!v && v.id === 'v-train']; }")
        steps = page.evaluate('history.length')
        page.click('#tab-plan')
        opens = [('Training days', lambda: plan_page(page, 'days'))] if LOOK2 else []
        opens += [('More, Logging', lambda: (page.click('#tab-settings'), page.click('#more-logging'))), ('Exercises', lambda: (page.click('#tab-settings'), page.click('#more-exercises')))]
        if LOOK2: opens += [('Add food', lambda: food_page(page, 'add')), ('one lift', lambda: (page.click('#tab-progress'), page.locator('#plist .prow').first.click()))]
        for name, go in opens:
            go(); page.wait_for_timeout(150); at = where(); page.click('#nav-back'); page.wait_for_timeout(150); arrow = where()
            go(); page.wait_for_timeout(150); swipe(6, 110); check('home screen: %s: a swipe does the same as the back button' % name, where() == arrow != at, [at, arrow, where()])
        check('home screen: the history does not grow, so the phone has no page of its own to go back to', page.evaluate('history.length') == steps and page.evaluate('history.state.yc') == 1, [steps, page.evaluate('history.length')])
        page.click('#tab-settings'); page.click('#more-logging'); page.wait_for_timeout(150); at = where()
        mark = []
        swipe(6, 46, hold=lambda: mark.append(page.locator('.swipe-b:not(.go)').count())); check('let go too soon: it stays, and the mark is gone', where() == at and mark == [1] and page.locator('.swipe-b').count() == 0, [where(), mark])
        swipe(90, 260); check('a swipe that starts further in does nothing', where() == at, where())
        page.click('#nav-back'); page.click('#more-exercises'); page.wait_for_selector('#xl-list .xl-row'); page.wait_for_timeout(200); at = where()
        swipe(6, 30, 700, 300); check('scrolling at the edge scrolls', where() == at and page.evaluate('scrollY') > 100, [where(), page.evaluate('scrollY')])
        page.wait_for_timeout(1500)  # a tap on a page that still rolls only stops it
        b = page.locator('#nav-back').bounding_box(); touch('touchStart', b['x'] + 6, b['y'] + b['height'] / 2); page.wait_for_timeout(60); touch('touchEnd'); check('a tap on the back button at the edge is still a tap', b['x'] + 6 <= 24 and until(lambda: where() != at), [b, where()])
        page.click('#more-logging'); page.reload(); page.wait_for_selector('#nav-back:not([hidden])'); page.wait_for_timeout(200); swipe(6, 110); check('also after a reload on that page', where()[2] is False and where()[0] == 'v-settings', where())
        swipe(6, 110); check('from a tab it goes to Train', is_at(page, 'train'), where())
        at = where(); swipe(6, 110); check('and on Train it does nothing', where() == at, where())
        page.click('#btn-start'); page.wait_for_selector('.set'); swipe(6, 110); check('out of a workout: Train, and the workout is still open', until(lambda: page.locator('#btn-continue, #btn-start').count() > 0 and not where()[4]), where())
        if LOOK2:
            page.click('#btn-swap'); page.wait_for_selector('.sheet-wrap'); swipe(6, 110); check('with a panel open: only the panel closes', until(lambda: page.locator('.sheet-wrap').count() == 0) and is_at(page, 'train'), where())
    session_ok(pw, full(), home_screen, 'iPhone home screen', width=390, height=844, init="Object.defineProperty(navigator, 'standalone', { get: () => true })")

    # ---- visitors: the landing page, sign-in
    def s9(page):
        page.add_init_script("localStorage.removeItem('sb-qazvzhhoalkyyasakphs-auth-token')"); page.goto(OUTSIDE); page.goto(BASE + '#settings/look'); page.wait_for_selector('#v-home', state='visible'); check('a visitor lands on Home whatever the address says', here(page)['view'] == 'home', here(page))
    session_ok(pw, Backend(), s9, 'visitor', home=True)
    no_outside_requests()
    done()
elif __name__ == '__main__': print('passed 0 failed 0 (this file is about the new menus; YC_MENU=old runs the old ones)')
