"""Gentler numbers: reaching a target is enough, calories get a band, entries without calories are not a verdict, and a rough entry is fine."""
from harness import *
WHOLE = True  # the scenarios hand state to each other, so the runner does not split this file

def seed(be, kcal, protein, show_cal=True, targets=(2000, 100), no_kcal=False, entries=True):
    seed_root(be, settings={'show_calories': show_cal}, nutrition={'kcal': targets[0], 'protein': targets[1]})
    e = {'name': 'Big day', 'p': protein, 'at': 1}
    if not no_kcal: e['kcal'] = kcal
    seed_food(be, TODAY, {'a': e} if entries else {})

with browse() as pw:
    def meter(kcal, protein, **kw):
        be = Backend(); seed(be, kcal, protein, **kw); out = {}
        def sc(page):
            page.click('#tab-food'); page.wait_for_selector('#fd-meter .fd-bar', timeout=8000); page.wait_for_timeout(300)
            out['text'] = page.inner_text('#fd-meter')
            out['over'] = page.locator('#fd-meter .fd-bar.over').count()
            if LOOK2:  # what is said about each: "On target." and "Target reached." on the right, what is left or over next to the number
                say = lambda k: next((t for t in page.locator('#fd-meter .fd-left.%s .fl-h > :not(b)' % k).all_inner_texts()[::-1] if ' of ' not in t), '')
                out['k'], out['p'] = say('k'), say('p')
                return
            out['k'] = page.locator('#fd-meter .fd-mrow:has-text("Calories") .note').inner_text() if page.locator('#fd-meter .fd-mrow:has-text("Calories") .note').count() else ''
            out['p'] = page.locator('#fd-meter .fd-mrow:has-text("Protein") .note').inner_text()
        out['errs'] = session(pw, be, ALICE, sc, width=390)
        return out
    a = meter(1500, 60);   check('below the targets: what is left', 'left' in a['k'] and 'left' in a['p'] and a['over'] == 0, a)
    a = meter(1900, 100);  check('protein reached says so', a['p'] == 'Target reached.', a['p'])
    check('calories within 10% say On target, with no mark', a['k'] == 'On target.' and a['over'] == 0, a)
    a = meter(2200, 100);  check('the top of the band is still on target', a['k'] == 'On target.' and a['over'] == 0, a['k'])
    a = meter(1800, 100);  check('the bottom of the band is still on target', a['k'] == 'On target.', a['k'])
    a = meter(2500, 180);  check('more protein than the target is never "above"', a['p'] == 'Target reached.' and 'above' not in a['p'])
    check('calories well above are said plainly, and marked', 'above your target' in a['k'] and a['over'] == 1, a)
    a = meter(1700, 100);  check('below the band is what is left', a['k'].endswith('kcal left') and a['over'] == 0, a['k'])
    check('no page errors (meter)', not a['errs'], a['errs'])

    # ---- a day with entries that have no calories is a minimum, not a verdict
    a = meter(0, 40, no_kcal=True)
    check('entries without calories say so', 'Some entries have no calories yet.' in a['text'], a['text'])
    a = meter(500, 40)
    check('and the note is not there when every entry has calories', 'no calories yet' not in a['text'])
    a = meter(0, 40, show_cal=False, no_kcal=True)
    check('nothing about calories when they are hidden', 'no calories yet' not in a['text'] and 'Calories' not in a['text'])

    # ---- rough entries, calories shown
    be = Backend(); seed(be, 0, 0, no_kcal=True, entries=False)
    def rough(page):
        food_page(page, 'add')
        def own(name):
            find_food(page, name); until(lambda: vis(page, '#fd-hits') and page.locator('#fd-hits .fd-once').count() > 0); page.wait_for_timeout(150)
            page.click('#fd-hits .fd-once'); page.wait_for_selector('#fd-form', state='visible')
        own('Big lunch')
        check('own numbers offers a rough guess', vis(page, '#fd-rough') and page.locator('#fd-rough .fd-chip').count() == 3)
        page.click('#fd-add')
        check('nothing at all asks for calories or protein', 'calories (kcal) or protein' in page.inner_text('#fd-msg'), page.inner_text('#fd-msg'))
        page.fill('#fd-kcal', 'abc'); page.click('#fd-add')
        check('calories that are not a number are refused', 'as a number' in page.inner_text('#fd-msg'))
        page.fill('#fd-kcal', '')
        page.click('#fd-rough .fd-chip:has-text("Medium")')
        check('a size fills in its protein and is marked', page.input_value('#fd-p') == '25' and page.get_attribute('#fd-rough .fd-chip:has-text("Medium")', 'aria-pressed') == 'true')
        page.click('#fd-add')
        check('protein alone is enough, calories can stay empty', until(lambda: any(e.get('name') == 'Big lunch' for e in food_entries(be))), page.inner_text('#fd-msg'))
        e = next(e for e in food_entries(be) if e['name'] == 'Big lunch')
        check('saved as a rough guess without calories', e['p'] == 25 and e.get('kcal') is None and e.get('rough') is True, e)
        check('shown with a ~', '~25 g' in page.inner_text('#fd-list'), page.inner_text('#fd-list'))
        check('and the day says some entries have no calories', until(lambda: 'Some entries have no calories yet.' in page.inner_text('#fd-meter')))
        # typing your own number is not a guess
        own('Soup')
        page.click('#fd-rough .fd-chip:has-text("Small")'); page.fill('#fd-p', '12'); page.click('#fd-add')
        check('typing over a guess is not marked as one', until(lambda: any(e.get('name') == 'Soup' for e in food_entries(be))) and next(e for e in food_entries(be) if e['name'] == 'Soup').get('rough') is None, [e for e in food_entries(be)])
        # a normal food from the tables has no rough chips
        find_food(page, 'mosterd'); until(lambda: page.locator('#fd-hits .fd-hit').count() > 0); page.wait_for_timeout(150)
        page.locator('#fd-hits .fd-hit').first.click(); page.wait_for_selector('#fd-form', state='visible')
        page.click('#fd-adjust')
        check('a food from the tables has no rough guess', not vis(page, '#fd-rough'))
        page.click('#fd-cancel')
        check('no horizontal overflow on a phone', page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    session_ok(pw, be, rough, 'rough', width=390)
    # ---- calories hidden: rough works there too
    be = Backend(); seed(be, 0, 0, show_cal=False, entries=False)
    def hidden(page):
        food_page(page, 'add')
        find_food(page, 'Salad'); until(lambda: page.locator('#fd-hits .fd-once').count() > 0); page.wait_for_timeout(150)
        page.click('#fd-hits .fd-once'); page.wait_for_selector('#fd-form', state='visible')
        page.click('#fd-rough .fd-chip:has-text("Large")'); page.click('#fd-add')
        check('with calories hidden a rough entry is saved too', until(lambda: any(e.get('name') == 'Salad' and e.get('p') == 40 and e.get('rough') for e in food_entries(be))), food_entries(be))
    session_ok(pw, be, hidden, 'hidden', width=390)
    no_outside_requests()
done()
