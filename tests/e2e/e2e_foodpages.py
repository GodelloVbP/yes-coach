"""Food: the day, and its pages. Add food (the plus adds the same as last time, the name opens it), a meal you put together, targets, the week in bars."""
import math
from harness import *

NEVO = {r[1]: r for r in json.load(open(REPO + '/foods-nevo.json'))['foods']}
def at(name, g):
    r = NEVO[name]; k = g / 100
    return {'src': 'nevo', 'ref': str(r[0]), 'name': name, 'g': g, 'u': 'g', 'kcal': round(r[5] * k), 'p': round(r[6] * k, 1), 'c': round(r[7] * k, 1), 'f': round(r[8] * k, 1)}
BREAD, EGG = 'Tarwebrood bruin', 'Ei kippen- gekookt gem'
names = lambda be, d=TODAY: sorted(e['name'] for e in food_entries(be, d))
title = lambda page: page.inner_text('#menu-cur').lower()
toast = lambda page: page.inner_text('#toast-text')

with browse() as pw:
    # ---- the day and Add food
    be = Backend(); seed_root(be, settings={'show_calories': True}, nutrition={'kcal': 2000, 'protein': 100})
    seed_food(be, days_ago(1), {'a': dict(at(EGG, 100), at=2), 'b': dict(at(BREAD, 70), at=1), 'c': dict(name='Chicken wrap', at=3, kcal=520, p=30, c=48, f=20)})
    seed_food(be, days_ago(2), {'a': dict(at(EGG, 50), at=2)})
    seed_food(be, days_ago(3), {'a': dict(at(EGG, 50), at=2), 'c': dict(name='Chicken wrap', at=3, kcal=500, p=28, c=48, f=20)})
    def add(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-go-add', state='visible')
        left = page.locator('.fd-left').all_inner_texts()
        check('the day opens with what is left, protein first', len(left) == 2 and left[0].split('\n')[0] == '100' and 'g protein left' in left[0] and '0 of 100' in left[0] and left[1].startswith('2,000') and 'kcal left' in left[1], left)
        page.click('#fd-go-add')
        check('Add food is a page of its own', title(page) == 'add food' and vis(page, '#nav-back') and page.evaluate('location.hash') == '#food/add' and not vis(page, '#fd-meter'))
        rows = page.locator('.fo-row b').all_inner_texts()
        check('what you eat most often is on top', rows == [EGG, 'Chicken wrap', BREAD], rows)
        check('with the amount of last time', page.locator('.fo-row small').first.inner_text() == '100 g · %g g protein · %d kcal' % (at(EGG, 100)['p'], at(EGG, 100)['kcal']), page.locator('.fo-row small').first.inner_text())
        egg = page.locator('.fo-row').first
        egg.locator('.fo-add').click()
        check('the plus adds it', until(lambda: names(be) == [EGG]) and [e['g'] for e in food_entries(be)] == [100], food_entries(be))
        check('the row counts it, and stays where it is', until(lambda: egg.locator('.fo-n').inner_text() == '1 ×') and page.locator('.fo-row b').all_inner_texts() == rows)
        check('and the button says what it does', egg.locator('.fo-add').get_attribute('aria-label') == 'Add %s to today' % EGG)
        page.wait_for_timeout(300); egg.locator('.fo-add').click()
        check('a second tap adds a second one', until(lambda: egg.locator('.fo-n').inner_text() == '2 ×' and len(names(be)) == 2))
        check('with Undo', 'Added' in toast(page) and (page.click('#toast-undo') or until(lambda: len(names(be)) == 1)))
        page.locator('.fo-t').nth(2).click(); page.wait_for_selector('#fd-g', state='visible')
        check('the name opens the food at the amount of last time', page.input_value('#fd-g') == '70')
        page.fill('#fd-g', '35'); page.click('#fd-add')
        check('added, you are back on the day', until(lambda: vis(page, '#fd-meter') and title(page) == 'food') and names(be) == [EGG, BREAD], names(be))
        p = round(at(EGG, 100)['p'] + at(BREAD, 35)['p'])
        check('and the bar moved', until(lambda: day_ate(page) == str(p)), day_ate(page))
        page.click('#fd-go-add'); page.locator('.fo-t', has_text='Chicken wrap').click()
        check('a food without a table opens with its numbers', until(lambda: '520' in page.inner_text('#fd-result')), page.inner_text('#fd-result'))
        page.go_back(); check('Back closes the food first', until(lambda: not vis(page, '#fd-form') and vis(page, '#fd-often')))
        page.go_back(); check('then the page', until(lambda: vis(page, '#fd-meter')))
        # ---- the week
        bars = page.locator('.fw-b')
        check('seven bars, today marked', bars.count() == 7 and page.locator('.fw-b[aria-current]').count() == 1 and bars.nth(6).get_attribute('aria-current') == 'date')
        check('a bar says its day and its protein', bars.nth(5).get_attribute('aria-label').endswith('%d g protein' % round(at(EGG, 100)['p'] + at(BREAD, 70)['p'] + 30)), bars.nth(5).get_attribute('aria-label'))
        bars.nth(5).click()
        check('a tap opens that day', until(lambda: page.inner_text('#fd-date').lower() == 'yesterday' and page.locator('#fd-list .fd-row').count() == 3))
        page.click('#fd-go-add'); check('and what you add goes to that day', 'to today' not in page.locator('.fo-add').first.get_attribute('aria-label'), page.locator('.fo-add').first.get_attribute('aria-label'))
        page.reload(); page.wait_for_selector('#fd-often .fo-row', timeout=8000)
        check('a reload stays on the page', title(page) == 'add food')
        page.click('#tab-food'); check('the tab goes back to the day', until(lambda: vis(page, '#fd-meter')))
    session_ok(pw, be, add, 'add food', width=390)

    # ---- a meal you put together
    def meal(page):
        food_page(page, 'mine'); check('nothing saved says so', 'Nothing saved yet.' in page.inner_text('#fd-own-list'))
        page.click('#fd-meal-new'); check('a new meal starts empty', title(page) == 'new meal' and not vis(page, '#fd-meal-save'))
        page.click('#fd-meal-add')
        rows = page.locator('.fo-row b').all_inner_texts(); check('only foods with an amount can go in', sorted(rows) == sorted([EGG, BREAD]), rows)
        page.locator('.fo-row', has_text=EGG).locator('.fo-add').click(); page.locator('.fo-row', has_text=BREAD).locator('.fo-t').click(); page.wait_for_selector('#fd-g', state='visible')
        check('the button says where it goes', page.inner_text('#fd-add').lower() == 'add to the meal', page.inner_text('#fd-add'))
        page.fill('#fd-g', '70'); page.click('#fd-add'); page.wait_for_selector('#fd-meal .fd-row')
        check('both are in it', page.locator('#fd-meal .fd-row-name').all_inner_texts() == [EGG, BREAD])
        check('nothing was logged', names(be) == before, names(be))
        page.click('#fd-meal-save'); check('it asks for a name', page.inner_text('#fd-meal-msg') == 'Give it a name.')
        page.fill('#fd-meal-name', 'Egg sandwich'); page.click('#fd-meal-save')
        d = lambda: doc(be, 'yc/meals/egg-sandwich')
        check('saved with its foods and totals', until(lambda: d() is not None) and [i['g'] for i in d()['items']] == [100, 70] and d()['p'] == round(at(EGG, 100)['p'] + at(BREAD, 70)['p'], 1), d())
        row = page.locator('#fd-own-list .gorow'); check('and listed', until(lambda: row.count() == 1 and 'Egg sandwich' in row.inner_text() and '2 foods' in row.inner_text()))
        page.click('#fd-meal-new'); page.click('#fd-meal-add'); page.locator('.fo-add').first.click(); page.click('#nav-back'); page.fill('#fd-meal-name', 'egg SANDWICH'); page.click('#fd-meal-save')
        check('a name you have is not overwritten', page.inner_text('#fd-meal-msg') == 'You already have a meal with this name.' and len(d()['items']) == 2)
        page.click('#nav-back'); row.click()
        check('a tap opens the meal', title(page) == 'egg sandwich' and page.locator('#fd-meal .fd-row').count() == 2)
        page.click('#fd-meal-name'); page.keyboard.press('End')
        for _ in range(len('Egg sandwich')): page.keyboard.press('Backspace')
        page.keyboard.press('Tab'); page.wait_for_timeout(200)
        check('an empty name is not taken: the old one stays', d()['name'] == 'Egg sandwich' and page.input_value('#fd-meal-name') == 'Egg sandwich', (d()['name'], page.input_value('#fd-meal-name')))
        page.fill('#fd-meal-name', 'Egg sandwich two'); page.keyboard.press('Tab'); check('a new name is', until(lambda: d()['name'] == 'Egg sandwich two')); page.fill('#fd-meal-name', 'Egg sandwich'); page.keyboard.press('Tab'); until(lambda: d()['name'] == 'Egg sandwich')
        page.locator('#fd-meal .fd-amt').first.click(); page.fill('.fd-amt-in', '50'); page.keyboard.press('Enter')
        check('an amount can be changed, and is kept', until(lambda: d()['items'][0]['g'] == 50 and d()['items'][0]['p'] == at(EGG, 50)['p']), d()['items'][0])
        page.click('#fd-meal [aria-label="Remove %s"]' % BREAD); check('a food can be taken out', until(lambda: len(d()['items']) == 1) and page.locator('#fd-meal [aria-label^="Remove "]').count() == 0)
        page.click('#toast-undo'); check('and put back', until(lambda: len(d()['items']) == 2))
        page.click('#fd-meal-log'); check('Add to today logs it as one line', until(lambda: 'Egg sandwich' in names(be)) and until(lambda: vis(page, '#fd-meter')), names(be))
    before = names(be)
    session_ok(pw, be, meal, 'a meal', width=390)

    # ---- 200 saved meals is the most: what you just put together is not thrown away
    full = Backend(); seed_root(full); seed_food(full, days_ago(1), {'a': dict(at(EGG, 100), at=2)})
    for i in range(200): seed_doc(full, 'yc/meals/m%d' % i, {'name': 'Meal %d' % i, 'items': [at(EGG, 50)], 'kcal': 70, 'p': 6, 'c': 1, 'f': 5, 'n': 1, 'last': i})
    def at_limit(page):
        food_page(page, 'mine'); page.click('#fd-meal-new'); page.click('#fd-meal-add'); page.locator('.fo-add').first.click(); page.click('#nav-back')
        page.fill('#fd-meal-name', 'One too many'); page.click('#fd-meal-save')
        check('it says why it is not saved', until(lambda: 'You have 200 saved meals' in toast(page)), toast(page))
        page.click('#fd-meal-add'); page.click('#nav-back')
        check('and the new meal is still there', page.input_value('#fd-meal-name') == 'One too many' and page.locator('#fd-meal .fd-row').count() == 1)
    session_ok(pw, full, at_limit, '200 meals', width=390)

    # ---- targets
    def targets(page):
        food_page(page, 'targets')
        labels = page.locator('#fd-targets .ed-f .lab').all_inner_texts()
        check('protein, calories, carbs and fat', [l.split(' ')[0].lower() for l in labels] == ['protein', 'calories', 'carbs', 'fat'], labels)
        page.fill('#fd-t-c', '230'); page.fill('#fd-t-f', '70')
        n = lambda: root_data(be)['nutrition']
        check('saved, next to the ones you had', until(lambda: n().get('fat') == 70) and n() == {'kcal': 2000, 'protein': 100, 'carbs': 230, 'fat': 70}, n())
        page.click('#nav-back'); check('the day shows them', until(lambda: '/ 230 g' in page.inner_text('#fd-meter') and '/ 70 g' in page.inner_text('#fd-meter')), page.inner_text('#fd-meter'))
        food_page(page, 'targets'); page.fill('#fd-t-p', '150'); page.click('#nav-back')
        check('typed and gone back at once: saved all the same', until(lambda: n()['protein'] == 150) and until(lambda: page.locator('#fd-go-targets .gr-v').inner_text() == '150 g, 2,000 kcal'), n())
        food_page(page, 'targets'); page.fill('#fd-t-p', '100'); page.click('#nav-back'); until(lambda: n()['protein'] == 100); page.wait_for_timeout(700)
        check('and so does the row', page.locator('#fd-go-targets .gr-v').inner_text() == '100 g, 2,000 kcal', page.locator('#fd-go-targets .gr-v').inner_text())
    session_ok(pw, be, targets, 'targets', width=390)

    # ---- a typed number: three figures behind a dot, a comma or a space are thousands, a comma is a decimal sign too
    be = Backend(); seed_root(be, settings={'show_calories': True}, nutrition={'kcal': 2000, 'protein': 100})
    seed_food(be, TODAY, {'a': dict(at(EGG, 100), at=1)})
    def typed(page):
        n = lambda: root_data(be)['nutrition']
        for text, kcal in (('2,200', 2200), ('1.850', 1850), ('2 100', 2100), ('1950', 1950)):
            food_page(page, 'targets'); page.fill('#fd-t-kcal', text); page.click('#nav-back')
            check('a target of %s is %d' % (text, kcal), until(lambda: n()['kcal'] == kcal, 3), n())
        food_page(page, 'targets'); page.fill('#fd-t-f', '62,5'); page.click('#nav-back')
        check('62,5 is sixty-two and a half', until(lambda: n().get('fat') in (62.5, 63), 3), n())
        for text, g in (('1.200', 1200), ('2,5', 2.5), ('1,200', 1200), ('80.5', 80.5)):
            page.locator('#fd-list .fd-amt').click(); page.fill('.fd-amt-in', text); page.keyboard.press('Enter')
            check('an amount of %s is %g g' % (text, g), until(lambda: food_entries(be)[0]['g'] == g and food_entries(be)[0]['kcal'] == math.floor(NEVO[EGG][5] * g / 100 + 0.5), 3), food_entries(be))
        food_page(page, 'add'); page.locator('.fo-t').first.click(); page.fill('#fd-g', '1,200')
        check('in the card of a food too', until(lambda: page.input_value('#fd-kcal') == str(NEVO[EGG][5] * 12), 3), page.input_value('#fd-kcal'))
        page.click('#fd-cancel'); page.click('#nav-back')
        food_page(page, 'mine'); page.click('#fd-own-new'); page.fill('#fd-own-name', 'Kwark'); page.fill('#fd-kcal', '57'); page.fill('#fd-p', '8,5'); page.fill('#fd-c', '3.9'); page.click('#fd-add')
        check('and 8,5 g protein in a food of your own is eight and a half', until(lambda: ((doc(be, 'yc/myfoods/own-kwark') or {}).get('own') or {}).get('p') == 8.5) and doc(be, 'yc/myfoods/own-kwark')['own']['c'] == 3.9, doc(be, 'yc/myfoods/own-kwark'))
    session_ok(pw, be, typed, 'typed numbers', width=390)

    # ---- numbers you changed on a food from the tables stay yours, and follow the amount
    be = Backend(); seed_root(be, settings={'show_calories': True}, nutrition={'kcal': 2000, 'protein': 100})
    LUNCH = {'items': [dict(at(EGG, 50), kcal=110, p=12), at(BREAD, 70)]}
    seed_food(be, TODAY, {'a': dict(at(BREAD, 50), at=1, kcal=110, p=12), 'b': dict(name='Lunch', at=2, kcal=110 + at(BREAD, 70)['kcal'], p=round(12 + at(BREAD, 70)['p'], 1), c=30, f=6, **LUNCH)})
    def changed(page):
        e = lambda k: doc(be, 'yc/food/' + TODAY)['entries'][k]
        got = lambda i: [i.get(k) for k in ('g', 'kcal', 'p', 'c')]; carbs = lambda g: math.floor(NEVO[BREAD][7] * g / 10 + 0.5) / 10
        amount = lambda row, text: (row.locator('.fd-amt').first.click(), page.fill('.fd-amt-in', text), page.keyboard.press('Enter'))
        food_page(page); bread = page.locator('#fd-list .fd-row').first
        amount(bread, '100')
        check('twice the amount is twice your numbers, and the table for the rest', until(lambda: e('a')['g'] == 100, 3) and got(e('a')) == [100, 220, 24, carbs(100)], e('a'))
        amount(bread, '50')
        check('and back is what you typed', until(lambda: e('a')['g'] == 50, 3) and got(e('a')) == [50, 110, 12, carbs(50)], e('a'))
        page.locator('#fd-list .fd-items summary').click(); amount(page.locator('#fd-list .fd-items'), '100')
        check('a food in a meal too', until(lambda: e('b')['items'][0]['g'] == 100, 3) and got(e('b')['items'][0])[:3] == [100, 220, 24] and e('b')['kcal'] == 220 + at(BREAD, 70)['kcal'], e('b'))
        val = lambda: [page.input_value(s) for s in ('#fd-g', '#fd-kcal', '#fd-p')]
        food_page(page, 'add'); page.locator('.fo-row', has_text=BREAD).locator('.fo-t').click(); page.wait_for_selector('#fd-g', state='visible')
        check('the name opens it with your numbers', val() == ['50', '110', '12'], val())
        page.fill('#fd-g', '150'); check('that follow there as well', until(lambda: val() == ['150', '330', '36'], 3), val())
        page.click('#fd-adjust'); page.fill('#fd-p', '30'); page.fill('#fd-g', '75')
        check('a number typed in the card follows a new amount', until(lambda: val() == ['75', '165', '15'], 3), val())
        page.click('#fd-cancel'); page.click('#nav-back')
        # rounding is no change: the table's numbers are used, not the rounded ones of a small amount
        find_food(page, EGG); page.locator('#fd-hits .fd-hit').first.click(); page.fill('#fd-g', '1'); page.click('#fd-add')
        small = page.locator('#fd-list .fd-row').last; until(lambda: small.locator('.fd-amt').count() == 1, 3); amount(small, '100')
        check('from 1 g to 100 g is the table', until(lambda: any(got(x) == got(at(EGG, 100)) for x in food_entries(be)), 3), food_entries(be))
    session_ok(pw, be, changed, 'changed numbers', width=390)

    # ---- a food of your own that you corrected: what you add from then on is right, what is logged stays
    be = Backend(); seed_root(be, settings={'show_calories': True}, nutrition={'kcal': 2000, 'protein': 100})
    seed_doc(be, 'yc/myfoods/own-bar', {'food': 'own:bar', 'name': 'Bar', 'aka': {}, 'n': 0, 'last': 0, 'portions': {}, 'own': {'kcal': 37, 'p': 30, 'c': 35, 'f': 12, 'u': 'g'}})
    BAR = {'src': 'own', 'ref': 'bar', 'name': 'Bar', 'g': 60, 'u': 'g', 'kcal': 22, 'p': 18, 'c': 21, 'f': 7.2}
    seed_food(be, days_ago(1), {'a': dict(BAR, at=1), 'b': dict(at(EGG, 50), at=2, kcal=99)})
    seed_doc(be, 'yc/meals/snack', {'name': 'Snack', 'items': [BAR, at(EGG, 50)], 'kcal': 22 + at(EGG, 50)['kcal'], 'p': 24, 'c': 21, 'f': 12, 'n': 1, 'last': 1})
    def corrected(page):
        kcal = lambda d=TODAY: sorted((e['name'], e['kcal']) for e in food_entries(be, d))
        food_page(page, 'mine'); page.locator('#fd-own-list .gorow', has_text='Bar').click(); page.click('text=Edit this food'); page.fill('#fd-kcal', '370'); page.click('#fd-add')
        until(lambda: doc(be, 'yc/myfoods/own-bar')['own']['kcal'] == 370); page.click('#fd-cancel')
        food_page(page, 'add'); row = lambda name: page.locator('.fo-row', has_text=name)
        snack = 222 + at(EGG, 50)['kcal']
        check('the list says the right number', '222 kcal' in row('Bar').inner_text() and '%d kcal' % snack in row('Snack').inner_text(), page.locator('.fo-row').all_inner_texts())
        row('Bar').locator('.fo-add').click(); row('Snack').locator('.fo-add').click()
        check('the plus and a saved meal add the food as it is now', until(lambda: kcal() == [('Bar', 222), ('Snack', snack)], 4), kcal())
        check('with the meal and its foods the same', [i['kcal'] for e in food_entries(be) for i in e.get('items', [])] == [222, at(EGG, 50)['kcal']], food_entries(be))
        for r in range(2): page.click('#tab-food'); page.locator('#fd-list .icon-b').first.click(); page.wait_for_timeout(300)
        until(lambda: vis(page, '#fd-yday')); page.click('#fd-yday')
        check('and so does Same as yesterday, a food from the tables stays as it was', until(lambda: kcal() == sorted([('Bar', 222), (EGG, 99)]), 4), kcal())
        check('what was logged keeps its numbers', kcal(days_ago(1)) == sorted([('Bar', 22), (EGG, 99)]), kcal(days_ago(1)))
        food_page(page, 'mine'); page.locator('#fd-own-list .gorow', has_text='Snack').click()
        check('the meal opens with the right number', until(lambda: '222 kcal' in page.inner_text('#fd-meal')), page.inner_text('#fd-meal'))
    session_ok(pw, be, corrected, 'own food corrected', width=390)

    # ---- calories hidden: opening what you had before and adding it does not lose them
    be = Backend(); seed_root(be, settings={'show_calories': False}, nutrition={'protein': 100})
    MEAL = [at(EGG, 100), at(BREAD, 70)]
    seed_food(be, days_ago(1), {'a': {'name': 'Pizza out', 'at': 1, 'kcal': 900, 'p': 35, 'c': None, 'f': None}, 'b': {'name': 'Breakfast', 'at': 2, 'kcal': sum(i['kcal'] for i in MEAL), 'p': 19, 'c': 28, 'f': 11, 'items': MEAL}})
    def hidden(page):
        kcal = lambda: sorted(((e['name'], e['kcal']) for e in food_entries(be)), key=str)
        want = [('Breakfast', sum(i['kcal'] for i in MEAL)), ('Pizza out', 900)]
        for name in ('Pizza out', 'Breakfast'):
            food_page(page, 'add'); page.locator('.fo-row', has_text=name).locator('.fo-t').click(); page.wait_for_selector('#fd-add', state='visible')
            check('no calories on the card: ' + name, 'kcal' not in page.inner_text('#fd-form'), page.inner_text('#fd-form')); page.click('#fd-add'); until(lambda: vis(page, '#fd-meter'))
        check('the calories stay in the log', until(lambda: kcal() == want, 4), kcal())
        food_page(page, 'add'); page.locator('.fo-row', has_text='Pizza out').locator('.fo-add').click()
        check('also the next time', until(lambda: kcal() == want + [('Pizza out', 900)], 4), kcal())
    session_ok(pw, be, hidden, 'calories hidden', width=390)

    # ---- small phone, German: nothing is wider than the screen
    def small(page):
        page.click('#tab-food'); page.wait_for_selector('#fd-go-add', state='visible')
        for p in ('day', 'add', 'mine', 'targets', 'trend'):
            food_page(page, p); page.wait_for_timeout(250)
            check('fits at 360 px: ' + p, page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
            low = page.evaluate("[...document.querySelectorAll('#fd-body button, #fd-body summary')].filter((b) => b.getClientRects().length && !b.matches('.fd-amt') && b.getBoundingClientRect().height < 43.5).map((b) => b.className + ' ' + b.textContent)")
            check('and every button is 44 px high: ' + p, not low, low)
    session_ok(pw, be, small, 'small', width=360, lang='de')
    no_outside_requests()
done()
