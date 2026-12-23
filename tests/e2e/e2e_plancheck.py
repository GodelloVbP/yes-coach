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

def to_plan(page):
    """Plan, with the plan check on it: a row that opens a page."""
    plan_page(page); page.wait_for_selector('#pl-check', timeout=8000); page.wait_for_timeout(300)
CARD = '#pl-check'

def open_check(page):
    """The page with the plan check; gives back what is on it, as one text."""
    page.click('#pl-check'); page.wait_for_selector('#pc-head')
    return page.text_content('#editor')
def bar(page, muscle): return page.locator('.pc-mus .mbar', has=page.get_by_text(muscle, exact=True))

# no hinge and no pull in the week: errors
BAD = [('upper', [('bench', 4)]), ('lower', [('squat', 4), ('legext', 3)])]
GOOD = [('a', [('squat', 3), ('bench', 3), ('row', 3)]), ('b', [('rdl', 3), ('bench', 3), ('row', 3)])]

with browse() as pw:
    # 1. the shipped config opens it to everyone (owner, 5 Dec): any account sees it
    be = Backend(); seed(be, BAD)
    def s1(page):
        to_plan(page)
        check('open to everyone: the plan check shows', page.locator(CARD).count() == 1)
    session_ok(pw, be, s1, 'hidden', width=390)

    # 2. on the list: the card, errors first, Fix my plan opens the adjust screen with the findings filled in
    be = Backend(); seed(be, BAD)
    def s2(page):
        to_plan(page)
        row = page.locator('#pl-check')
        check('the row says what is wrong', row.count() == 1 and 'plan check' in row.inner_text().lower() and '2 problems' in row.inner_text(), row.inner_text())
        text = open_check(page)
        check('minutes and the time they have', re.search(r'takes (about )?\d+.*You have 60', text) is not None, text)
        tips = page.locator('#editor .tips li')
        check('at most 3 findings in words, the first one big', page.locator('#pc-head').count() == 1 and tips.count() <= 2, tips.all_text_contents())
        check('no words for what the bars show already', not any('sets a week, range' in x for x in tips.all_text_contents()), tips.all_text_contents())
        check('an error comes first, and the next one stands out', page.inner_text('#pc-head').lower().startswith('no ') and 'bad' in (tips.first.get_attribute('class') or '') and tips.first.evaluate("(e) => getComputedStyle(e).color !== getComputedStyle(e.parentElement).color"), tips.first.inner_text())
        check('missing hinge and pull are named', 'hinge' in text and 'row, pull-up or pulldown' in text, text)
        check('10 muscles listed', page.locator('.pc-mus .mbar').count() == 10, page.locator('.pc-mus .mbar').count())
        chest = bar(page, 'Chest')
        check('chest: 4 sets a week (twice round 2 days in 2 sessions), shown low', chest.locator('b').text_content() == '4 of 10 to 16' and 'low' in chest.get_attribute('class'), chest.text_content())
        check('every bar says its number and its range in words', all(re.search(r'\d of \d+ to \d+$', x) for x in page.locator('.pc-mus .mbar').all_text_contents()), page.locator('.pc-mus .mbar').all_text_contents())
        check('Fix my plan is there, the one button', page.locator('#pc-fix').count() == 1 and page.locator('#editor button').count() == 1)
        adjust(page)
    def adjust(page):
        page.click('#pc-fix'); page.wait_for_selector('#wz-adjust', timeout=5000)
        found = page.locator('#wz-findings')
        check('the adjust screen lists the findings read-only, errors first, at most 3', found.count() == 1 and 1 <= found.locator('li').count() <= 3 and 'hinge' in found.inner_text() and 'bad' in (found.locator('li').first.get_attribute('class') or ''), found.inner_text() if found.count() else '')
        check('and the box is the person\'s own note, empty', page.locator('#wz-adjust').input_value() == '')
    session_ok(pw, be, s2, 'shown', width=390, config={'planCheckOnly': ['alice@example.com']})

    # 3. a sound plan: no Fix my plan button
    be = Backend(); seed(be, GOOD)
    def s3(page):
        to_plan(page)
        card = page.locator('#editor')
        check('the card shows (sound plan)', page.locator(CARD).count() == 1)
        check('the row speaks of tips, not problems', '10 tips' in card.inner_text(), card.inner_text())
        open_check(page)
        check('no errors in a sound plan', card.locator('li.bad').count() == 0, card.inner_text())
        check('no Fix my plan without errors', page.locator('#pc-fix').count() == 0)
        # the first tip can be done with one tap, and undone
        sets = lambda: bar(page, 'Chest').locator('b').text_content().split(' ')[0]
        count = lambda: len(doc(be, 'yc/templates/a')['items'])
        check('the first tip names the muscle and what it misses', page.inner_text('#pc-head').lower() == 'chest: 4 more sets a week' and sets() == '6', [page.inner_text('#pc-head'), sets()])
        page.click('#pc-add')
        check('its button adds an exercise for it, and the bar grows', until(lambda: sets() == '9' and count() == 4), [sets(), count()])
        page.click('#toast-undo')
        check('Undo takes it out again', until(lambda: sets() == '6' and count() == 3), [sets(), count()])
    session_ok(pw, be, s3, 'sound', width=390, config={'planCheckOnly': ['alice@example.com']})

    # 3b. low on sets, but the sessions already take the time the person has: it says so, and nothing offers to make them longer
    be = Backend(); seed(be, [(k, [(ex, 4) for ex in l]) for k, l in (('a', ('squat', 'bench', 'row')), ('b', ('rdl', 'bench', 'row')))], profile={'experience': 'some', 'session_length': 'short', 'days_per_week': 2})
    def s3b(page):
        to_plan(page)
        text = open_check(page)
        check('full sessions: it says they are full', 'but your sessions are full' in text, text)
        check('and has no button that adds to them', page.locator('#pc-add, #pc-fix').count() == 0)
    session_ok(pw, be, s3b, 'full', width=390)

    # 3c. what it offers can be done where the person trains: from the questions (5 days, no equipment, two years or more) to the button
    be = Backend(); seed_doc(be, 'yc', {'app': 'yes-coach', 'schema': 1})
    def s3c(page):
        page.wait_for_selector('#wiz .wz-opt')
        for i in (3, 2, 2): page.locator('#wiz .wz-opt').nth(i).click(); page.wait_for_timeout(200)
        page.click('#wz-start'); page.wait_for_selector('#btn-start'); until(lambda: 'schedule' in root_data(be))
        to_plan(page); open_check(page)
        check('without equipment it offers no exercise with a dumbbell', page.text_content('#pc-head') == 'Hamstrings: 8 more sets a week' and page.text_content('#pc-add') == 'Add Single-leg hip thrust to Lower A', [page.text_content('#pc-head'), page.text_content('#pc-add')])
        page.click('#pc-add'); check('and that is what goes in the plan', until(lambda: doc(be, 'yc/exercises/single-leg-hip-thrust') is not None) and doc(be, 'yc/exercises/single-leg-romanian-deadlift') is None)
    session_ok(pw, be, s3c, 'no equipment', width=390)

    # 4. an empty list in config: everyone sees it, also in Dutch
    be = Backend(); seed(be, BAD)
    def s4(page):
        to_plan(page)
        card = page.locator(CARD)
        check('empty list: shown to everyone', card.count() == 1)
        text = card.inner_text()
        check('Dutch: the row is translated', 'Schemacheck' in text and '2 problemen' in text, text); text += open_check(page)
        check('Dutch: the card is translated', 'schemacheck' in text.lower() and 'Een training duurt' in text and ('van 10 tot 16' in text), text)
    session_ok(pw, be, s4, 'nl', width=390, lang='nl', config={'planCheckOnly': []})
done()
