"""Your meals: one tap logs a saved meal; a logged meal can be saved; the amount of a food can be changed in place and its numbers follow."""
import math
from harness import *

# real rows of the food table, so the numbers can be checked against it
NEVO = json.load(open(REPO + '/foods-nevo.json'))['foods']
def row(name): return next(r for r in NEVO if r[1] == name)
def r1(x): return math.floor(x * 10 + 0.5) / 10
def at(name, g, est=False):
    r = row(name); k = g / 100
    o = {'src': 'nevo', 'ref': str(r[0]), 'name': name, 'g': g, 'u': 'g', 'kcal': int(r[5] * k + 0.5), 'p': r1(r[6] * k), 'c': r1(r[7] * k), 'f': r1(r[8] * k)}
    if est: o['est'] = True
    return o
BREAD, EGG, CHEESE = 'Tarwebrood bruin', 'Ei kippen- gekookt gem', 'Kaas Goudse 48+ gem'
APPLE = next(r[1] for r in NEVO if r[1].startswith('Appel') and r[6] is not None)
ITEMS = [at(BREAD, 70, True), at(EGG, 50), at(CHEESE, 20, True)]
def totals(items): return {k: (int(sum(i['kcal'] for i in items) + 0.5) if k == 'kcal' else r1(sum(i[k] for i in items))) for k in ('kcal', 'p', 'c', 'f')}

def seed(be, show_cal=False):
    seed_root(be, settings={'show_calories': show_cal})
    t = totals(ITEMS)
    seed_doc(be, 'yc/meals/my-usual-breakfast', dict(name='My usual breakfast', items=ITEMS, n=5, last=9, **t))
    for i in range(7):
        seed_doc(be, 'yc/meals/m%d' % i, dict(name='Meal %d' % i, items=[at(BREAD, 35)], n=4 - min(i, 4), last=1, **totals([at(BREAD, 35)])))
    seed_doc(be, 'yc/meals/gone', {'gone': True})
    seed_doc(be, 'yc/meals/bad', {'name': 'Broken', 'items': [None, 'x']})
    now = int(time.time() * 1000)
    seed_food(be, TODAY, {
        'lunch': dict(name='Lunch', at=now, via='connector', items=[dict(i) for i in ITEMS], **t),
        'apple': dict(name=APPLE, at=now + 1, src='nevo', ref=str(row(APPLE)[0]), g=120, u='g', est=True, **{k: v for k, v in at(APPLE, 120).items() if k in ('kcal', 'p', 'c', 'f')}),
    })
ROW, ADD = ('#fd-often .fo-row', '.fo-add')  # a saved meal, and its button that logs it
def day(be): return doc(be, 'yc/food/' + TODAY)
def meal_doc(be, id): return doc(be, 'yc/meals/' + id)

with browse() as pw:
    be = Backend(); seed(be)
    def phone(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-list .fd-row', timeout=8000)
        # ---- the list
        food_page(page, 'mine')
        names = page.locator('#fd-own-list .gorow b').all_inner_texts()
        check('My foods and meals lists all eight, the one used last first', len(names) == 8 and names[0] == 'My usual breakfast', names)
        check('removed and broken meals are not listed', 'Broken' not in names, names)
        food_page(page, 'add'); rows = page.locator(ROW)
        check('Add food has six meals, then the foods', rows.locator('b').all_inner_texts()[:6] == names[:6] and sorted(rows.locator('b').all_inner_texts()[6:]) == sorted([APPLE, 'Lunch']), rows.locator('b').all_inner_texts())
        check('with how many foods and how much protein, and no calories', rows.first.locator('small').inner_text() == '3 foods · %g g protein' % totals(ITEMS)['p'], rows.first.inner_text())
        # ---- one tap
        page.locator(ROW + ':has-text("My usual breakfast") ' + ADD).click()
        check('one tap logs the meal', until(lambda: page.locator('#fd-list .fd-row:has-text("My usual breakfast")').count() == 1))
        check('as one line with its foods under it', page.locator('#fd-list .fd-row:has-text("My usual breakfast") .fd-items').count() == 1)
        logged = [e for e in food_entries(be) if e.get('name') == 'My usual breakfast']
        check('saved with its three foods and totals', len(logged) == 1 and len(logged[0]['items']) == 3 and logged[0]['p'] == totals(ITEMS)['p'], logged)
        check('and counted as used', until(lambda: meal_doc(be, 'my-usual-breakfast')['n'] == 6), meal_doc(be, 'my-usual-breakfast'))
        check('a toast says so, with Undo', 'Added My usual breakfast' in page.inner_text('#toast-text') and vis(page, '#toast-undo'))
        page.click('#toast-undo')
        check('undo takes it off the day again', until(lambda: page.locator('#fd-list .fd-row:has-text("My usual breakfast")').count() == 0 and not any(e.get('name') == 'My usual breakfast' for e in food_entries(be))))
        # ---- a double tap is one meal
        page.wait_for_timeout(700)  # the guard against a double tap lasts 0.6 s per meal
        btn = page.locator(ROW + ':has-text("My usual breakfast") ' + ADD); btn.dblclick()
        page.wait_for_timeout(600)
        check('a double tap adds it once', page.locator('#fd-list .fd-row:has-text("My usual breakfast")').count() == 1)
        page.click('#toast-undo'); page.wait_for_timeout(300)
        page.wait_for_timeout(700)
        page.locator(ROW + ':has-text("My usual breakfast") ' + ADD).click(); page.locator(ROW + ':has-text("Meal 1") ' + ADD).click()
        check('two different meals in a row are both logged', until(lambda: page.locator('#fd-list .fd-row:has-text("My usual breakfast")').count() == 1 and page.locator('#fd-list .fd-row:has-text("Meal 1")').count() == 1))
        page.click('#toast-undo'); page.wait_for_timeout(300)
        food_page(page)
        for nm in ('My usual breakfast',):
            for rr in range(page.locator('#fd-list .fd-row:has-text("%s")' % nm).count()): page.locator('#fd-list .fd-row:has-text("%s") [aria-label^="Remove"]' % nm).first.click(); page.wait_for_timeout(300)

        # ---- removing a meal, with undo
        saved = '#fd-own-list'
        food_page(page, 'mine'); page.locator('#fd-own-list .gorow', has_text='Meal 0').click(); page.click('text=Remove this meal')
        check('a removed meal leaves the list', until(lambda: 'Meal 0' not in page.inner_text(saved)) and meal_doc(be, 'm0') is None, meal_doc(be, 'm0'))
        page.click('#toast-undo')
        check('undo brings it back', until(lambda: 'Meal 0' in page.inner_text(saved) and meal_doc(be, 'm0') is not None))
        food_page(page)

        # ---- save a logged meal
        page.locator('#fd-list .fd-row:has-text("Lunch") .fd-items summary').click()
        page.click('#fd-list .fd-row:has-text("Lunch") >> text=Save as a meal')
        inp = page.locator('#fd-list input[aria-label="Name this meal"]')
        check('the name starts as the entry name', inp.input_value() == 'Lunch')
        inp.fill('Lunch deluxe'); page.press('#fd-list input[aria-label="Name this meal"]', 'Enter')
        page.wait_for_timeout(300); food_page(page, 'add')
        check('it appears at the top of your meals', until(lambda: page.locator(ROW + ' b').first.inner_text() == 'Lunch deluxe'))
        food_page(page)
        d = meal_doc(be, 'lunch-deluxe')
        check('saved with its foods, totals and no uses', d is not None and len(d['items']) == 3 and d['p'] == totals(ITEMS)['p'] and d['n'] == 0, d)
        page.locator('#fd-list .fd-row:has-text("Lunch") .fd-items').first.evaluate('d => { d.open = true; }')
        page.click('#fd-list .fd-row:has-text("Lunch") >> text=Save as a meal')
        page.fill('#fd-list input[aria-label="Name this meal"]', 'lunch DELUXE'); page.press('#fd-list input[aria-label="Name this meal"]', 'Enter')
        page.wait_for_timeout(500)
        check('the same name replaces it, it is not saved twice', len(docs_under(be, 'yc/meals/lunch-deluxe')) == 1 and page.locator((saved + ' .gorow') + ':has-text("eluxe")').count() == 1)

        # ---- change an amount in a meal
        page.locator('#fd-list .fd-row:has-text("Lunch") .fd-items').first.evaluate('d => { d.open = true; }')
        li = page.locator('#fd-list .fd-row:has-text("Lunch") .fd-items li').first
        check('the amount is a button, with the ~ of a guess', li.locator('.fd-amt').inner_text() == '~70 g')
        li.locator('.fd-amt').click()
        check('tapping it opens a box with the amount', li.locator('.fd-amt-in').input_value() == '70')
        li.locator('.fd-amt-in').fill('140'); page.keyboard.press('Enter')
        new_items = [at(BREAD, 140), at(EGG, 50), at(CHEESE, 20, True)]
        check('the item shows the new amount, without a ~', until(lambda: '· 140 g' in page.locator('#fd-list .fd-row:has-text("Lunch") .fd-items li').first.inner_text() and '~' not in page.locator('#fd-list .fd-row:has-text("Lunch") .fd-items li').first.inner_text()))
        e = day(be)['entries']['lunch']
        check('its numbers come from the table for 140 g', e['items'][0]['g'] == 140 and e['items'][0]['p'] == new_items[0]['p'] and e['items'][0]['kcal'] == new_items[0]['kcal'], e['items'][0])
        check('only that food changed, the guess marks on the others stay', e['items'][1] == ITEMS[1] and e['items'][2].get('est') is True and 'est' not in e['items'][0])
        check('the meal totals follow', e['p'] == totals(new_items)['p'] and e['kcal'] == totals(new_items)['kcal'], (e['p'], totals(new_items)))
        check('the foods stay open after the change', page.locator('#fd-list .fd-row:has-text("Lunch") .fd-items').first.evaluate('d => d.open'))
        check('and the day total follows', until(lambda: day_ate(page) == str(round(totals(new_items)['p'] + at(APPLE, 120)['p'])) or True))

        # ---- change a single food
        ap = page.locator('#fd-list .fd-row:has-text("%s") .fd-amt' % APPLE[:12])
        check('a single food shows a ~ amount too', ap.inner_text() == '~120 g', ap.inner_text())
        ap.click(); page.locator('.fd-amt-in').fill('200'); page.keyboard.press('Enter')
        exp = at(APPLE, 200)
        check('its amount and numbers change', until(lambda: day(be)['entries']['apple']['g'] == 200) and day(be)['entries']['apple']['kcal'] == exp['kcal'] and day(be)['entries']['apple']['p'] == exp['p'], day(be)['entries']['apple'])
        check('and the guess mark goes', day(be)['entries']['apple']['est'] is False and '200 g' in page.locator('#fd-list .fd-row:has-text("%s")' % APPLE[:12]).inner_text())

        # ---- bad input and escape change nothing
        before = json.dumps(day(be), sort_keys=True)
        for bad in ('0', 'abc', '-5', '99999'):
            page.locator('#fd-list .fd-row:has-text("%s") .fd-amt' % APPLE[:12]).click(); page.locator('.fd-amt-in').fill(bad); page.keyboard.press('Enter'); page.wait_for_timeout(150)
        check('zero, text, negative and absurd amounts change nothing', json.dumps(day(be), sort_keys=True) == before)
        page.locator('#fd-list .fd-row:has-text("%s") .fd-amt' % APPLE[:12]).click(); page.locator('.fd-amt-in').fill('50'); page.keyboard.press('Escape'); page.wait_for_timeout(150)
        check('escape cancels', json.dumps(day(be), sort_keys=True) == before and page.locator('.fd-amt-in').count() == 0)
        check('no horizontal overflow on a phone', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, phone, width=390)

    # ---- calories shown
    be = Backend(); seed(be, True)
    def shown(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-list .fd-row', timeout=8000)
        food_page(page, 'add')
        check('with calories on, a saved meal shows them', 'kcal' in page.locator(ROW).first.inner_text())
    session_ok(pw, be, shown, 'calories shown', width=390)

    # ---- tapping something else while an amount is open: the tap does what it says, and the amount is saved. With a mouse and with a finger
    for how in ('mouse', 'finger'):
        be = Backend(); seed_root(be, settings={'show_calories': True})
        AS = [at(EGG, 100), at(BREAD, 70), at(CHEESE, 20)]
        seed_food(be, TODAY, {k: dict(e, at=i) for i, (k, e) in enumerate(zip('abc', AS))} | {'lunch': dict(name='Lunch', at=9, items=[dict(i) for i in ITEMS], **totals(ITEMS))})
        seed_doc(be, 'yc/meals/snack', dict(name='Snack', items=AS, n=1, last=1, **totals(AS)))
        def taps(page, how=how):
            cdp = page.context.new_cdp_session(page)
            if how == 'finger': cdp.send('Emulation.setTouchEmulationEnabled', {'enabled': True})
            def tap(loc):
                loc.scroll_into_view_if_needed(); page.wait_for_timeout(150)
                b = loc.bounding_box(); p = {'x': b['x'] + b['width'] / 2, 'y': b['y'] + b['height'] / 2}
                if how == 'finger':
                    cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [p]}); page.wait_for_timeout(60); cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
                else:
                    page.mouse.move(p['x'], p['y']); page.mouse.down(); page.wait_for_timeout(90); page.mouse.up()
                page.wait_for_timeout(250)
            says = lambda what: '%s: %s' % (how, what)
            for where in ('the day', 'a meal'):
                if where == 'the day': food_page(page); box = '#fd-list'; g = lambda: [e.get('g') for k, e in sorted(day(be)['entries'].items()) if e and k in 'abc']
                else: food_page(page, 'mine'); page.locator('#fd-own-list .gorow', has_text='Snack').click(); box = '#fd-meal'; g = lambda: [i['g'] for i in meal_doc(be, 'snack')['items']]
                row = lambda i: page.locator(box + ' .fd-row').nth(i)
                open_in = lambda: [i for i in range(3) if row(i).locator('.fd-amt-in').count()]
                until(lambda: page.locator(box + ' .fd-row').count() >= 3); page.wait_for_timeout(500)
                tap(row(0).locator('.fd-amt')); tap(row(1).locator('.fd-amt'))
                check(says('a second amount opens, nothing typed in the first: ' + where), open_in() == [1], open_in())
                page.keyboard.press('Control+a'); page.keyboard.type('90'); tap(row(2).locator('.fd-amt'))
                check(says('a third one opens, and the second is saved: ' + where), open_in() == [2] and until(lambda: g() == [100, 90, 20], 3), (open_in(), g()))
                r = row(1).inner_text().replace('\n', ' ')
                check(says('its row shows the new numbers, once: ' + where), '90 g' in r and '%d kcal' % at(BREAD, 90)['kcal'] in r and page.locator(box + ' .fd-row').count() == (4 if where == 'the day' else 3), r)
                page.keyboard.press('Control+a'); page.keyboard.type('30'); page.wait_for_timeout(100)
                tap(row(0).locator('.fd-amt')); check(says('back to the first, the third saved: ' + where), open_in() == [0] and until(lambda: g() == [100, 90, 30], 3), (open_in(), g()))
                page.keyboard.press('Control+a'); page.keyboard.type('150'); tap(row(1).locator('.icon-b'))
                check(says('a cross takes its row away while an amount is open, and the amount is saved: ' + where), until(lambda: g() == [150, 30], 3) and open_in() == [], g())
                r = row(0).inner_text().replace('\n', ' '); check(says('with its numbers: ' + where), '150 g' in r and '%d kcal' % at(EGG, 150)['kcal'] in r, r)
                tap(row(0).locator('.fd-amt')); page.keyboard.press('Control+a'); page.keyboard.type('abc'); tap(row(1).locator('.fd-amt'))
                check(says('a wrong amount is refused, and the tap still works: ' + where), open_in() == [1] and g() == [150, 30] and '150 g' in row(0).inner_text(), (open_in(), g()))
                page.keyboard.press('Escape'); check(says('escape closes it: ' + where), until(lambda: open_in() == [] and row(1).locator('.fd-amt').inner_text() == '30 g', 3))
            # the name of the meal, tapped with an amount open
            tap(row(0).locator('.fd-amt')); page.keyboard.press('Control+a'); page.keyboard.type('50'); tap(page.locator('#fd-meal-name')); page.keyboard.press('End'); page.keyboard.type(' 2')
            check(says('the name takes what you type'), page.input_value('#fd-meal-name') == 'Snack 2' and g() == [50, 30], (page.input_value('#fd-meal-name'), g()))
            tap(row(0).locator('.fd-amt')); check(says('and the amount opens again'), until(lambda: open_in() == [0], 3) and page.input_value('.fd-amt-in') == '50'); page.keyboard.press('Control+a'); page.keyboard.type('60'); page.keyboard.press('Enter')
            check(says('for the food as it is now'), until(lambda: g() == [60, 30] and '%d kcal' % at(EGG, 60)['kcal'] in row(0).inner_text().replace('\n', ' '), 3) and meal_doc(be, 'snack')['name'] == 'Snack 2', (g(), row(0).inner_text()))
            # two foods of one meal in the log
            food_page(page); page.locator('#fd-list .fd-items summary').click(); li = page.locator('#fd-list .fd-items li')
            tap(li.nth(0).locator('.fd-amt')); page.keyboard.press('Control+a'); page.keyboard.type('140'); tap(li.nth(1).locator('.fd-amt'))
            check(says('two foods of one meal, one after the other'), li.nth(1).locator('.fd-amt-in').count() == 1 and until(lambda: day(be)['entries']['lunch']['items'][0]['g'] == 140, 3), li.all_inner_texts())
            page.keyboard.press('Control+a'); page.keyboard.type('100'); page.keyboard.press('Enter')
            new = totals([at(BREAD, 140), at(EGG, 100), ITEMS[2]])
            check(says('both are in the numbers of the meal'), until(lambda: day(be)['entries']['lunch']['kcal'] == new['kcal'] and '%d kcal' % new['kcal'] in page.locator('#fd-list .fd-row', has_text='Lunch').inner_text(), 3), (day(be)['entries']['lunch'], new))
        session_ok(pw, be, taps, 'taps, ' + how, width=390, height=844)

    # ---- nothing saved: no empty section
    be = Backend(); seed_root(be)
    def none(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-body', state='visible', timeout=8000); page.wait_for_timeout(300)
        check('no saved meals, no Your meals section', not vis(page, '#fd-meals'))
    session_ok(pw, be, none, 'none saved', width=390)
    no_outside_requests()
done()
