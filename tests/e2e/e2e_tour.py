"""The tutorial: five short steps that open each tab, light it up and say what it is for. It starts by itself once on a new account and any time from More;
Skip, Escape and Back end it. In all six languages, on a small phone, with large text and beside the tabs on a wide screen."""
from harness import *

TABS = ['train', 'plan', 'progress', 'food', 'settings']
TEXT = ['Here is your workout for today. Tap Start and tick each set you do.', 'Here is your week. Change your days and exercises.', 'Here you see how much stronger you get.',
        'Write down what you eat. The app counts your protein, carbs and fat.', 'Settings, exercises and help. Tap ? at the top to see how a page works.']
# where the lit frame, the tab and the card are; ok: the card is whole on screen, clear of the tab, and nothing in it is cut off
SHAPE = """(tab) => { const R = (s) => { const r = document.querySelector(s).getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }; };
  const c = R('.tour-card'), s = R('.tour-spot'), t = R('#tab-' + tab), card = document.querySelector('.tour-card');
  return { lit: Math.abs(s.l - t.l) < 1.5 && Math.abs(s.t - t.t) < 1.5 && Math.abs(s.w - t.w) < 1.5, whole: c.l >= 0 && c.t >= 0 && c.r <= innerWidth && c.b <= innerHeight,
    clear: c.b <= t.t || c.l >= t.r, cut: card.scrollWidth > card.clientWidth + 1, scrolls: card.scrollHeight > card.clientHeight + 1, side: c.l >= t.r,
    tap: [...card.querySelectorAll('button')].filter((b) => b.checkVisibility()).map((b) => Math.round(b.getBoundingClientRect().height)) }; }"""

def account():
    be = Backend(); seed_root(be); seed_exercise(be, 'bench', 'Bench press')
    seed_template(be, 'push', 'Push day', [item('bench', 1, 3)], weekday=WEEKDAY); return be
def is_open(page): return page.locator('.tour').count() == 1
def text(page): return page.inner_text('.tour-card p')
def from_more(page):
    page.click('#tab-settings'); page.click('#more-tour'); page.wait_for_selector('.tour-card')

with browse() as pw:
    # ---- a new account: after the setup questions it starts by itself, walks the five tabs and does not come back
    be = Backend()
    def new_account(page):
        for _ in range(3): wz_next(page); page.wait_for_timeout(150)
        page.wait_for_selector('#wz-start'); check('not during the setup questions', not is_open(page))
        page.click('#wz-start'); page.wait_for_selector('#btn-start')
        check('new account: it starts by itself on Train', until(lambda: is_open(page)))
        for i, tab in enumerate(TABS):
            page.wait_for_selector('#v-%s' % tab, state='visible')
            check('step %d: opens %s and says what it is for' % (i + 1, tab), text(page) == TEXT[i], text(page))
            m = page.evaluate(SHAPE, tab)
            check('step %d: its tab is lit, the card is whole and clear of it' % (i + 1), m['lit'] and m['whole'] and m['clear'] and not m['cut'] and not m['scrolls'], m)
            check('step %d: the title is the name of the tab' % (i + 1), page.inner_text('.tour-card h2').lower() == page.inner_text('#tab-%s span' % tab).lower())
            check('step %d: buttons of at least 40 px' % (i + 1), min(m['tap']) >= 40, m['tap'])
            check('step %d: %d of the 5 marks are on' % (i + 1, i + 1), page.locator('.tour .wz-dots .on').count() == i + 1)
            check('step %d: a sentence or two, no more' % (i + 1), len(text(page).split()) <= 16)
            if i == 4: check('the last step has only Done', page.inner_text('#tour-next').lower() == 'done' and page.is_hidden('#tour-skip'))
            page.click('#tour-next')
        check('Done ends it on Train', not is_open(page) and page.is_visible('#btn-start') and page.is_visible('#v-train'))
        check('the page works again', page.evaluate("document.querySelectorAll('[inert]').length") == 0)
        check('the account remembers it was shown', until(lambda: root_data(be).get('ask_tour') is False), root_data(be).get('ask_tour'))
        page.reload(); page.wait_for_selector('#btn-start'); page.wait_for_timeout(1000)
        check('a second visit: it does not start again', not is_open(page))
    session_ok(pw, be, new_account, 'new account', width=390, tour=True)

    # ---- a slow line: Train is there before the server has the plan; the tutorial waits until it is saved
    SLOW = """(() => { const f = window.fetch; window.fetch = async (...a) => { const r = await f(...a);
      if (String(a[0] && a[0].url || a[0]).includes('/rpc/yc_update')) await new Promise((ok) => setTimeout(ok, 1500)); return r; }; })();"""
    def slow(page):
        for _ in range(3): wz_next(page); page.wait_for_timeout(150)
        page.click('#wz-start')
        check('slow line: the plan is saved first, then it starts', until(lambda: is_open(page) or 'Plan saved' in page.inner_text('#toast'), 20) and not is_open(page))
        check('slow line: and it does start', until(lambda: is_open(page)))
        page.click('#tour-skip')
    session_ok(pw, Backend(), slow, 'slow line', width=390, tour=True, init=SLOW)

    # ---- someone who builds their own plan gets it too
    def own_plan(page):
        page.click('.wz-skip')
        check('I will build my own: it starts too', until(lambda: is_open(page)))
        page.click('#tour-skip'); check('Skip ends it', not is_open(page) and page.is_visible('#btn-build'))
    session_ok(pw, Backend(), own_plan, 'own plan', width=390, tour=True)

    # ---- an account from before: only from More, and every way out leads back there
    be = account()
    def existing(page):
        on_train(page); page.wait_for_timeout(900)
        check('an account from before: it does not start by itself', not is_open(page) and 'ask_tour' not in root_data(be))
        from_more(page)
        check('from More: it starts at Train', page.is_visible('#v-train') and text(page) == TEXT[0])
        check('the button Next has the focus, the page behind is out of reach', page.evaluate("document.activeElement.id") == 'tour-next' and page.evaluate("document.querySelector('#main').inert && document.querySelector('#tabs-nav').inert"))
        check('a screen reader hears a dialog named Tutorial', page.get_by_role('dialog', name='Tutorial').count() == 1 and page.get_attribute('.tour-card [aria-live]', 'aria-live') == 'polite')
        for _ in range(4): page.keyboard.press('Tab')
        check('Tab does not reach the page behind it', page.evaluate("!document.activeElement || document.activeElement === document.body || !!document.activeElement.closest('.tour')"))
        page.mouse.click(195, 200); page.wait_for_timeout(150)
        check('a tap on the dim page does nothing', is_open(page) and text(page) == TEXT[0])
        page.locator('.tour-spot').click()
        check('a tap on the lit tab goes on', text(page) == TEXT[1] and page.is_visible('#v-plan'), text(page))
        page.click('#tour-skip')
        check('Skip: back on More, on the same row', not is_open(page) and page.is_visible('#v-settings') and page.evaluate('document.activeElement.id') == 'more-tour')
        from_more(page); page.keyboard.press('Enter'); page.keyboard.press('Escape')
        check('Escape ends it too', not is_open(page) and page.is_visible('#v-settings'))
        if not OLD_MENUS:
            from_more(page); page.click('#tour-next'); page.wait_for_timeout(300); page.go_back()
            check('Back ends it and stays in the app', until(lambda: not is_open(page)) and page.is_visible('#v-settings'))
            page.wait_for_timeout(300); page.go_back()
            check('and the next Back goes to Train', until(lambda: page.is_visible('#v-train')))
    session_ok(pw, be, existing, 'existing account', width=390, tour=True)

    # ---- the ? at the top: what each part of the page you are on is for
    PART = """() => { const R = (s) => document.querySelector(s).getBoundingClientRect(), c = R('.tour-card'), s = R('.tour-spot'), card = document.querySelector('.tour-card');
      const bars = ['#appbar', '#sbar', '#p-index', '#sess-chips'].map((q) => document.querySelector(q)).filter((b) => b && b.offsetHeight && b.offsetWidth > b.offsetHeight).map((b) => b.getBoundingClientRect());
      return { whole: c.left >= 0 && c.top >= 0 && c.right <= innerWidth && c.bottom <= innerHeight, clear: c.top >= s.bottom || c.bottom <= s.top, cut: card.scrollWidth > card.clientWidth + 1 || card.scrollHeight > card.clientHeight + 1,
        lit: s.width > 40 && s.height > 30 && s.top >= 0 && s.bottom <= innerHeight, covered: bars.some((b) => b.bottom > s.top + 8 && b.top < s.bottom - 8 && !(b.top <= s.top + 8 && b.bottom >= s.bottom - 8)), title: document.querySelector('.tour-card h2').textContent }; }"""
    def explain(page, name, steps):
        q = page.locator('[data-help]:visible')
        check('%s: one ? on screen, named for a screen reader' % name, q.count() == 1 and q.get_attribute('aria-label') == 'How this page works', q.count())
        y = page.evaluate('scrollY'); q.click(); seen = []; bad = []
        while is_open(page) and len(seen) < 9:
            page.wait_for_timeout(230); m = page.evaluate(PART); seen.append(m['title'])
            if not (m['whole'] and m['clear'] and m['lit']) or m['cut'] or m['covered'] or not m['title'] or len(text(page).split()) > 12: bad.append((m, text(page)))
            page.click('#tour-next')
        check('%s: %d parts, top to bottom' % (name, len(steps)), seen == steps, seen)
        check('%s: each part is lit and in sight, its card whole and clear of it' % name, not bad, bad)
        check('%s: afterwards the page is as it was, with the focus on the ?' % name, page.evaluate("document.activeElement.matches('[data-help]') && !document.querySelector('[inert]')") and abs(page.evaluate('scrollY') - y) <= 1)
    def full():
        b = account(); seed_exercise(b, 'row', 'Seated row', 'Back')
        for k in (3, 6, 9): seed_session(b, days_ago(k), {'bench_%d' % n: work_set('bench', n, 8, 50 - k) for n in (1, 2, 3)}, 'push')
        return b
    MORE = ['Logging', 'Get a plan or import', 'Backup and restore', 'Tutorial'] if OLD_MENUS else ['Logging', 'Import', 'Export and backup', 'Tutorial']
    def new_pages(page, size, w):
        """The new look: the five tabs, and every page below them that has something to explain."""
        tab = lambda t, sel: (page.click('#tab-' + t), page.wait_for_selector(sel, state='visible'), page.wait_for_timeout(300))
        on_train(page); page.wait_for_timeout(300); explain(page, size + ' Train', ['Start', 'Exercises', 'Another workout', 'Change exercises'])
        tab('plan', '#pl-days'); explain(page, size + ' Plan', ['Week or month', 'Your week', 'Training days', 'Workouts', 'Plan check', 'Change it with AI'])
        for which, parts in (('days', ['Which days?', 'Miss a day?', 'Your workouts']), ('workouts', ['Your workouts', 'New workout']), ('check', ['Plan check', 'Sets a week'])):
            plan_page(page, which); page.wait_for_timeout(300); explain(page, size + ' Plan, ' + which, parts)
        plan_workout(page, 'Push day'); page.wait_for_timeout(300); explain(page, size + ' a workout in Plan', ['Colour', 'Exercises'])
        tab('progress', '#plist .prow'); explain(page, size + ' Progress', ['Three pages', 'Period', 'Body part', 'Your lifts'])
        prog_tab(page, 'body'); page.wait_for_timeout(300); explain(page, size + ' Body weight', ['Three pages', 'Body weight'])
        prog_tab(page, 'days'); page.wait_for_timeout(300); explain(page, size + ' Workouts', ['Three pages', 'Period', 'Body part', 'Your days'])
        prog_tab(page, 'lifts'); page.locator('#plist .prow').first.click(); page.wait_for_selector(LIFT, state='visible'); check(size + ': no ? on the page of one lift', page.locator('[data-help]:visible').count() == 0)
        tab('food', '#fd-body'); explain(page, size + ' Food', ['Total', 'Add food'])
        food_page(page, 'add'); page.wait_for_timeout(300); explain(page, size + ' Add food', ['Search', 'What you eat often'])
        food_page(page, 'targets'); page.wait_for_timeout(300); explain(page, size + ' Daily targets', ['Protein'])
        tab('settings', '#more-list'); explain(page, size + ' More', ['About you', 'Logging', 'Import', 'Export and backup', 'Tutorial'])
        page.click('#more-exercises'); page.wait_for_selector('#xl-list .xl-row'); page.wait_for_timeout(300); explain(page, size + ' Exercises', ['Search exercises', 'Body part', 'All exercises', 'Add your own'])
        tab('settings', '#more-list'); page.click('#more-me'); page.wait_for_timeout(200)
        check(size + ': no ? on a page that is only a form', page.locator('[data-help]:visible').count() == 0)
        page.click('#tab-train'); page.click('#btn-start'); page.wait_for_selector('.set'); page.wait_for_timeout(300)
        explain(page, size + ' Workout', ['Exercises', 'Sets', 'All exercises', 'Finish'] if w < 1000 else ['Exercises', 'Sets', 'Finish workout'])  # wide: the list stands beside the exercise
    for size, w, h in (('phone', 390, 844), ('small phone', 320, 640), ('wide', 1280, 800)):
        def pages(page, size=size, w=w):
            if LOOK2: return new_pages(page, size, w)
            on_train(page); page.wait_for_timeout(300)
            explain(page, size + ' Train', ['Start', "Change today's workout", 'Your week', 'Add to calendar'])
            page.click('#tab-plan'); page.wait_for_timeout(300); explain(page, size + ' Plan', ['Training days', 'If you miss a day', 'Your workouts', 'Plan check'])
            page.get_by_role('button', name='Edit day').first.click(); page.wait_for_timeout(300); explain(page, size + ' Edit day', ['In your week', 'Exercises'])
            page.click('#tab-progress'); page.wait_for_selector('#plist .prow'); page.wait_for_timeout(300); explain(page, size + ' Progress', ['Body part and period', 'Body weight', 'Your lifts'])
            page.click('#tab-food'); page.wait_for_selector('#fd-body', state='visible'); page.wait_for_timeout(300); explain(page, size + ' Food', ['Eaten', 'Add food', 'Daily targets'])
            page.click('#tab-settings'); page.wait_for_timeout(300); explain(page, size + ' More', MORE)
            page.click('#more-exercises'); page.wait_for_selector('#xl-list .xl-row'); page.wait_for_timeout(300); explain(page, size + ' Exercises', ['For you', 'Search exercises', 'All exercises', '+ Add your own'])
            if not OLD_MENUS:
                page.click('#tab-settings'); page.click('#more-me'); page.wait_for_timeout(200)
                check(size + ': no ? on a page that is only a form', page.locator('[data-help]:visible').count() == 0)
            page.click('#tab-train'); page.click('#btn-start'); page.wait_for_selector('.set'); page.wait_for_timeout(300)
            explain(page, size + ' Workout', ['Exercises', 'Target', 'Sets', 'Finish workout'])
        session_ok(pw, full(), pages, size + ', every page', width=w, height=h, tour=True)

    # ---- Training days: the ? shows in pictures what each choice does with the next four days
    if LOOK2:
        be = account(); names = {'a': 'Upper body and arms', 'b': 'Legs', 'c': 'Shoulders', 'd': 'Conditioning'}
        for i, (k, n) in enumerate(names.items()): seed_template(be, k, n, [item('bench', 1, 3)], order=i + 1)
        root_data(be)['schedule'] = {'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Tue', 'Thu', 'Fri'], 'per_week': 3, 'rotation': list(names)}
        def pictures(page):
            plan_page(page, 'days'); page.wait_for_timeout(300); explain(page, 'rolling days', ['Which days?', 'Workouts a week', 'Miss a day?', 'Replace a day?', 'Your workouts'])
            page.click('[data-help]:visible'); page.click('#tour-next'); page.click('#tour-next')
            rows = lambda: [[{v: k for k, v in names.items()}.get(x, x) for x in r.locator('i').all_text_contents()] for r in page.locator('.tour-card .mini').all()]
            check('a missed day is done the next time, or skipped', page.locator('.tour-card .ways b').all_text_contents() == ['Do it next time', 'Skip it'] and rows() == [['–', 'a', 'b', 'c'], ['–', 'b', 'c', 'd']], rows())
            page.click('#tour-next')
            check('a replaced day: go on from the new workout, or the two trade places', page.locator('.tour-card .ways b').all_text_contents() == ['Continue from it', 'Swap the two'] and rows() == [['c', 'd', 'a', 'b'], ['c', 'b', 'a', 'd']], rows())
            check('and it reads aloud', page.locator('.tour-card .mini').first.get_attribute('aria-label') == 'Shoulders, Conditioning, Upper body and arms, Legs', page.locator('.tour-card .mini').first.get_attribute('aria-label'))
            page.keyboard.press('Escape')
        session_ok(pw, be, pictures, 'the pictures', width=320, height=640, tour=True)

    # ---- every language: translated, and the card fits a small phone; then with text at 200%, lying down, and beside the tabs on a wide screen
    for lang in ('en', 'nl', 'de', 'es', 'fr', 'it'):
        def language(page, lang=lang):
            page.wait_for_function("(l) => document.documentElement.lang === l", arg=lang)
            page.click('#tab-settings'); row = page.inner_text('#more-tour'); page.click('#more-tour'); page.wait_for_selector('.tour-card')
            seen = []
            for tab in TABS:
                page.wait_for_timeout(120); seen.append(text(page))
                m = page.evaluate(SHAPE, tab)
                check('%s 320: %s fits' % (lang, tab), m['lit'] and m['whole'] and m['clear'] and not m['cut'] and not m['scrolls'], m)
                page.click('#tour-next')
            if lang != 'en':
                check('%s: all five steps are translated' % lang, len(set(seen)) == 5 and not set(seen) & set(TEXT), seen)
                check('%s: the row in More is there' % lang, row.strip() != '', row)
            for name, w, h, size in (('text at 200%', 360, 740, '200%'), ('lying down', 740, 360, ''), ('wide', 1280, 800, '')):
                page.evaluate("(s) => { document.documentElement.style.fontSize = s; }", size); page.set_viewport_size({'width': w, 'height': h}); page.wait_for_timeout(150)  # the app looks at the text size when the window changes
                page.click('#tab-settings'); page.click('#more-tour'); page.wait_for_selector('.tour-card')
                for tab in TABS:
                    page.wait_for_timeout(80); m = page.evaluate(SHAPE, tab)
                    check('%s %s: %s is whole on screen, clear of its tab, not cut off' % (lang, name, tab), m['lit'] and m['whole'] and m['clear'] and not m['cut'] and (name != 'wide' or m['side']), m)
                    page.click('#tour-next')
        session_ok(pw, account(), language, lang, width=320, height=640, lang=lang, tour=True)
    no_outside_requests()
done()
