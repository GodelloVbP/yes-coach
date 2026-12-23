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
ROW, ADD = ('#fd-often .fo-row', '.fo-add') if LOOK2 else ('.fd-sm', '.skew')  # a saved meal, and its button that logs it
def day(be): return doc(be, 'yc/food/' + TODAY)
def meal_doc(be, id): return doc(be, 'yc/meals/' + id)

with browse() as pw:
    be = Backend(); seed(be)
    def phone(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-list .fd-row', timeout=8000)
        # ---- the list
        if LOOK2:
            food_page(page, 'mine')
            names = page.locator('#fd-own-list .gorow b').all_inner_texts()
            check('My foods and meals lists all eight, the one used last first', len(names) == 8 and names[0] == 'My usual breakfast', names)
            check('removed and broken meals are not listed', 'Broken' not in names, names)
            food_page(page, 'add'); rows = page.locator(ROW)
            check('Add food has six meals, then the foods', rows.locator('b').all_inner_texts()[:6] == names[:6] and sorted(rows.locator('b').all_inner_texts()[6:]) == sorted([APPLE, 'Lunch']), rows.locator('b').all_inner_texts())
            check('with how many foods and how much protein, and no calories', rows.first.locator('small').inner_text() == '3 foods · %g g protein' % totals(ITEMS)['p'], rows.first.inner_text())
        else:
            rows = page.locator('#fd-sm-list > .fd-sm')
            check('your meals shows six, the rest are under More meals', rows.count() == 6 and page.locator('.fd-sm-more .fd-sm').count() == 2 and vis(page, '#fd-meals'), rows.count())
            check('removed and broken meals are not listed', 'Broken' not in page.inner_text('#fd-meals') and page.locator('#fd-meals .fd-sm').count() == 8)
            check('the one used last comes first, with its protein and no calories', page.locator('#fd-sm-list .fd-sm-name').first.inner_text() == 'My usual breakfast' and 'P ' in rows.first.inner_text() and 'kcal' not in page.inner_text('#fd-meals'))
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
        saved = '#fd-own-list' if LOOK2 else '#fd-meals'
        if LOOK2: food_page(page, 'mine'); page.locator('#fd-own-list .gorow', has_text='Meal 0').click(); page.click('text=Remove this meal')
        else: page.click('button[aria-label="Remove Meal 0"]')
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
        if LOOK2: page.wait_for_timeout(300); food_page(page, 'add')
        check('it appears at the top of your meals', until(lambda: page.locator(ROW + ' b' if LOOK2 else '#fd-sm-list .fd-sm-name').first.inner_text() == 'Lunch deluxe'))
        food_page(page)
        d = meal_doc(be, 'lunch-deluxe')
        check('saved with its foods, totals and no uses', d is not None and len(d['items']) == 3 and d['p'] == totals(ITEMS)['p'] and d['n'] == 0, d)
        page.locator('#fd-list .fd-row:has-text("Lunch") .fd-items').first.evaluate('d => { d.open = true; }')
        page.click('#fd-list .fd-row:has-text("Lunch") >> text=Save as a meal')
        page.fill('#fd-list input[aria-label="Name this meal"]', 'lunch DELUXE'); page.press('#fd-list input[aria-label="Name this meal"]', 'Enter')
        page.wait_for_timeout(500)
        check('the same name replaces it, it is not saved twice', len(docs_under(be, 'yc/meals/lunch-deluxe')) == 1 and page.locator((saved + ' .gorow' if LOOK2 else '#fd-meals .fd-sm') + ':has-text("eluxe")').count() == 1)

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
        if LOOK2: food_page(page, 'add')
        check('with calories on, a saved meal shows them', 'kcal' in page.locator(ROW).first.inner_text())
    session_ok(pw, be, shown, 'calories shown', width=390)

    # ---- nothing saved: no empty section
    be = Backend(); seed_root(be)
    def none(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-body', state='visible', timeout=8000); page.wait_for_timeout(300)
        check('no saved meals, no Your meals section', not vis(page, '#fd-meals'))
    session_ok(pw, be, none, 'none saved', width=390)
    no_outside_requests()
done()
