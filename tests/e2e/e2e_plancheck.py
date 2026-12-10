"""The plan check on the Plan page: minutes, findings with errors first, sets per muscle, and Fix my plan only when something is plainly wrong.
config.js planCheckOnly can still limit who sees it; the shipped list is empty, so everyone does."""
import re
from harness import *

EX = {'squat': ('Back squat', 'Legs'), 'bench': ('Bench press', 'Chest'), 'legext': ('Leg extension', 'Legs'), 'row': ('Barbell row', 'Back'), 'rdl': ('Romanian deadlift', 'Legs')}

def seed(be, days, profile=None):
    seed_root(be, profile=profile or {'experience': 'some', 'session_length': 'medium', 'days_per_week': 2},
              schedule={'enabled': True, 'mode': 'rotation', 'days': ['Mon', 'Thu'], 'rotation': [k for k, _ in days]})
    for k, (nm, g) in EX.items(): seed_exercise(be, k, nm, g)
    for i, (tid, items) in enumerate(days):
        seed_template(be, tid, tid.title(), [item(ex, j + 1, sets, '8 to 12', rest_s=120) for j, (ex, sets) in enumerate(items)], order=i, kind='Other', focus='')

def only(page, who):
    def cfg(r):
        t = re.sub(r"planCheckOnly: \[[^\]]*\]", 'planCheckOnly: [%s]' % who, r.fetch().text(), count=1)
        r.fulfill(status=200, content_type='application/javascript', body=t)
    page.route('**/config.js*', cfg)
    page.goto(BASE); page.wait_for_selector('#today-card', timeout=8000)

def to_plan(page):
    page.click('#tab-plan'); page.wait_for_selector('.pw-card', timeout=8000); page.wait_for_timeout(300)

# no hinge and no pull in the week: errors
BAD = [('upper', [('bench', 4)]), ('lower', [('squat', 4), ('legext', 3)])]
GOOD = [('a', [('squat', 3), ('bench', 3), ('row', 3)]), ('b', [('rdl', 3), ('bench', 3), ('row', 3)])]

with browse() as pw:
    # 1. the shipped config opens it to everyone (owner, 5 Dec): any account sees it
    be = Backend(); seed(be, BAD)
    def s1(page):
        to_plan(page)
        check('open to everyone: the plan check shows', page.locator('#plan-check').count() == 1)
    session_ok(pw, be, s1, 'hidden', width=390)

    # 2. on the list: the card, errors first, Fix my plan opens the adjust screen with the findings filled in
    be = Backend(); seed(be, BAD)
    def s2(page):
        only(page, "'alice@example.com'"); to_plan(page)
        card = page.locator('#plan-check')
        check('the card shows', card.count() == 1 and 'plan check' in card.inner_text().lower(), card.count())
        text = card.inner_text()
        check('minutes and the time they have', re.search(r'takes (about )?\d+.*You have 60', text) is not None, text)
        lis = card.locator('.wz-items li')
        check('at most 3 findings shown', 1 <= lis.count() <= 3, lis.count())
        check('an error comes first', 'bad' in (lis.first.get_attribute('class') or '') and 'No ' in lis.first.inner_text(), lis.first.inner_text())
        check('missing hinge and pull are named', 'hinge' in text and 'row, pull-up or pulldown' in text, text)
        check('sets per muscle closed at first', card.locator('.pc-mus').count() == 0)
        page.click('#pc-mus-tog'); page.wait_for_timeout(200)
        mus = page.locator('#plan-check .pc-mus tbody tr')
        check('10 muscles listed', mus.count() == 10, mus.count())
        chest = page.locator('#plan-check .pc-mus tbody tr', has_text='Chest')
        check('chest: 4 sets a week (twice round 2 days in 2 sessions), shown low', chest.locator('td b').inner_text() == '4' and 'low' in (chest.get_attribute('class') or ''), chest.inner_text())
        check('the plan table is the Progress one: same columns, rows sorted high to low, the About fold closed', page.evaluate("(() => { const t = document.querySelector('#plan-check table.mus-t.pc-mus'); const hs = [...t.querySelectorAll('thead th')].map((x) => x.textContent); const v = [...t.querySelectorAll('tbody td b')].map((x) => parseFloat(x.textContent)); const a = t.nextElementSibling; return hs.join('|') === 'Muscle|Sets each week|Range' && v.every((x, i) => !i || v[i - 1] >= x) && a.matches('details.mus-about') && !a.open; })()"))
        check('Fix my plan is there', page.locator('#pc-fix').count() == 1)
        page.click('#pc-fix'); page.wait_for_selector('#wz-adjust', timeout=5000)
        found = page.locator('#wz-findings')
        check('the adjust screen lists the findings read-only, errors first, at most 3', found.count() == 1 and 1 <= found.locator('li').count() <= 3 and 'hinge' in found.inner_text() and 'bad' in (found.locator('li').first.get_attribute('class') or ''), found.inner_text() if found.count() else '')
        check('and the box is the person\'s own note, empty', page.locator('#wz-adjust').input_value() == '')
    session_ok(pw, be, s2, 'shown', width=390)

    # 3. a sound plan: no Fix my plan button
    be = Backend(); seed(be, GOOD)
    def s3(page):
        only(page, "'alice@example.com'"); to_plan(page)
        card = page.locator('#plan-check')
        check('the card shows (sound plan)', card.count() == 1)
        check('no errors in a sound plan', card.locator('li.bad').count() == 0, card.inner_text())
        check('no Fix my plan without errors', page.locator('#pc-fix').count() == 0)
    session_ok(pw, be, s3, 'sound', width=390)

    # 4. an empty list in config: everyone sees it, also in Dutch
    be = Backend(); seed(be, BAD)
    def s4(page):
        only(page, ''); to_plan(page)
        card = page.locator('#plan-check')
        check('empty list: shown to everyone', card.count() == 1)
        check('Dutch: the card is translated', 'schemacheck' in card.inner_text().lower() and 'Een training duurt' in card.inner_text(), card.inner_text())
    session_ok(pw, be, s4, 'nl', width=390, lang='nl')
done()
