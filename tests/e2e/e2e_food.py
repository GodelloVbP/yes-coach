"""Food screen: the tables load before the first keystroke, a failed load can be retried, no match says so, sane default portions, portion words and sizes."""
import datetime, json, re
from playwright.sync_api import sync_playwright
from harness import *
from harness import EXTERNAL

TODAY = datetime.date.today().isoformat()
def root(be, cal=True):
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True, 'settings': {'show_calories': cal}}})
def day(be, date=TODAY): return next((d['data'] for d in be.docs if d['path'] == 'yc/food/' + date), {'entries': {}})
def entries(be, date=TODAY): return [e for e in day(be, date).get('entries', {}).values() if e]

server = serve()
try:
    with sync_playwright() as pw:
        # ---- F-01: loading starts when Food opens; pending and failure are said, and a failure is not remembered
        be = Backend(); root(be)
        def loading(page):
            seen = []
            page.on('request', lambda r: seen.append(r.url) if 'foods-nevo.json' in r.url else None)
            held = []
            def hold(route): held.append(route)  # the tables stay on their way until released
            page.route('**/foods-*.json*', hold)
            page.route('**/portions-nevo.json*', hold)
            page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            check('the tables are asked for when Food opens, before anything is typed', until(lambda: len(seen) >= 1), seen)
            page.fill('#fd-name', 'kwark')
            check('while they load the results say so', until(lambda: 'Loading foods…' in page.inner_text('#fd-hits')), page.inner_text('#fd-hits') if vis(page, '#fd-hits') else 'hidden')
            for r in held: r.continue_()
            check('and the results follow', until(lambda: page.locator('#fd-hits .fd-hit b').count() > 2 and 'Loading' not in page.inner_text('#fd-hits')))
        errs = session(pw, be, ALICE, loading, width=390); check('no page errors (loading)', not errs, errs)

        be = Backend(); root(be)
        def failing(page):
            page.route('**/foods-nevo.json*', lambda r: r.abort())
            page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            page.wait_for_timeout(400)
            page.fill('#fd-name', 'kwark')
            check('a failed load says so, with Try again', until(lambda: 'Could not load the food list.' in page.inner_text('#fd-hits') and page.locator('#fd-hits .fd-state button').count() == 1), page.inner_text('#fd-hits') if vis(page, '#fd-hits') else 'hidden')
            check('it does not offer to save the food as a duplicate', 'as your own food' not in page.inner_text('#fd-hits'))
            page.unroute('**/foods-nevo.json*')
            page.click('#fd-hits .fd-state button')
            check('after the network is back, Try again finds the food', until(lambda: page.locator('#fd-hits .fd-hit b').count() > 2 and 'Could not load' not in page.inner_text('#fd-hits')), page.inner_text('#fd-hits'))
        errs = session(pw, be, ALICE, failing, width=390); check('no page errors (failing)', not errs, errs)

        # ---- no match
        be = Backend(); root(be)
        def nothing(page):
            page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            page.fill('#fd-name', 'zzqxv')
            check('no match says so above the Save and Log rows', until(lambda: 'No food found for “zzqxv”' in page.inner_text('#fd-hits')))
            t = page.inner_text('#fd-hits')
            check('and the two rows follow it', t.index('No food found') < t.index('Log “zzqxv” once') and t.index('No food found') < t.index('Save “zzqxv”'), t)
        errs = session(pw, be, ALICE, nothing, width=390); check('no page errors (no match)', not errs, errs)

        # ---- F-03: the first portion is a normal serving, never a 1 g piece, a whole animal or a bulk pack
        be = Backend(); root(be)
        def portions(page):
            page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            def first_line(q, name=None):
                page.fill('#fd-name', q)
                until(lambda: page.locator('#fd-hits .fd-hit b').count() > 0 and (name is None or any(name == page.locator('#fd-hits .fd-hit b').nth(i).inner_text() for i in range(page.locator('#fd-hits .fd-hit b').count()))))
                page.wait_for_timeout(150)
                hits = page.locator('#fd-hits .fd-hit')
                for i in range(hits.count()):
                    if name is None or hits.nth(i).locator('b').inner_text() == name: return hits.nth(i).locator('.fd-mini').inner_text()
                return ''
            def grams(line): return float(re.search(r'([\d.]+) (g|ml)\b', line).group(1))
            turkey = first_line('kalkoen rauw', 'Kalkoen rauw')
            check('turkey starts at a normal portion, not a whole bird', 50 <= grams(turkey) <= 200, turkey)
            water = first_line('water gem', 'Water gem')
            check('water starts at a glass, not an ice cube', 150 <= grams(water) <= 300 and 'ml' in water, water)
            crisps = first_line('chips naturel', 'Chips naturel')
            check('crisps start at a bowl or a bag, not one crisp or a family bag', 20 <= grams(crisps) <= 60, crisps)
            hum = first_line('hummus naturel', 'Hummus naturel')
            check('hummus (NEVO) starts at a spoon or a slice amount', 10 <= grams(hum) <= 60, hum)
            usda = first_line('hummus commercial', 'Hummus, commercial')
            check('USDA hummus does not start at a guessed 240 g', grams(usda) == 100 and 'Estimate' in usda, usda)
            page.fill('#fd-name', 'kalkoen rauw'); until(lambda: page.locator('#fd-hits .fd-hit').count() > 0)
            page.locator('#fd-hits .fd-hit', has_text='Kalkoen rauw').first.click()
            check('the turkey card starts at 100 g with sizes of a meat portion', page.input_value('#fd-g') == '100', page.input_value('#fd-g'))
        errs = session(pw, be, ALICE, portions, width=390); check('no page errors (portions)', not errs, errs)

        # ---- F-05: three size chips and More sizes, Dutch household words in English
        be = Backend(); root(be)
        def chips(page):
            page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            page.fill('#fd-name', 'tarwebrood bruin'); until(lambda: page.locator('#fd-hits .fd-hit').count() > 0)
            page.locator('#fd-hits .fd-hit', has_text='Tarwebrood bruin').first.click()
            until(lambda: page.locator('#fd-amount .fd-chip').count() > 0)
            vis_chips = page.locator('#fd-amount .fd-chip:visible')
            texts = [vis_chips.nth(i).inner_text() for i in range(vis_chips.count())]
            check('the amount card shows three sizes and More sizes', len([t for t in texts if t != 'More sizes']) == 3 and 'More sizes' in texts, texts)
            check('the first sizes are in English, not Dutch', all(w not in ' '.join(texts) for w in ('snee', 'stuks', 'plak')) and any('slice' in t or 'piece' in t for t in texts), texts)
            page.locator('#fd-amount .fd-chip-more').click()
            check('More sizes shows the rest and goes away', page.locator('#fd-amount .fd-chip:visible').count() > 3 and page.locator('#fd-amount .fd-chip-more').count() == 0)
        errs = session(pw, be, ALICE, chips, width=390); check('no page errors (chips)', not errs, errs)

        # ---- F-06, F-08, F-10: the own food form
        be = Backend(); root(be)
        def own(page):
            page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            page.click('#fd-ownfoods > summary'); page.click('#fd-own-new')
            check('protein, carbs and fat say 0, not optional', [page.get_attribute(x, 'placeholder') for x in ('#fd-p', '#fd-c', '#fd-f')] == ['0', '0', '0'])
            page.fill('#fd-own-name', 'Oat drink'); page.select_option('#fd-unit', 'ml'); page.fill('#fd-kcal', '46'); page.fill('#fd-p', '300')
            page.click('#fd-add')
            check('a number out of range names the nutrient in one sentence', page.inner_text('#fd-msg') == 'Enter protein per 100 ml, from 0 to 100.', page.inner_text('#fd-msg'))
            page.fill('#fd-p', '1'); page.fill('#fd-c', '500'); page.click('#fd-add')
            check('and so does carbs, in grams too', page.inner_text('#fd-msg') == 'Enter carbs per 100 ml, from 0 to 100.', page.inner_text('#fd-msg'))
            page.select_option('#fd-unit', 'g'); page.click('#fd-add')
            check('per 100 g for grams', page.inner_text('#fd-msg') == 'Enter carbs per 100 g, from 0 to 100.', page.inner_text('#fd-msg'))
            page.fill('#fd-c', ''); page.fill('#fd-f', ''); page.click('#fd-add')
            d = next((x['data'] for x in be.docs if x['path'] == 'yc/myfoods/own-oat-drink'), None)
            check('empty carbs and fat are saved as 0', until(lambda: next((x['data'] for x in be.docs if x['path'] == 'yc/myfoods/own-oat-drink'), None) is not None) and next(x['data'] for x in be.docs if x['path'] == 'yc/myfoods/own-oat-drink')['own'] == {'kcal': 46, 'p': 1, 'c': 0, 'f': 0, 'u': 'g'}, [x['data'] for x in be.docs if 'myfoods' in x['path']])
            check('the card note is short', 'Saved. How much?' in page.text_content('#fd-card-title') and 'Cancel: it stays' not in page.text_content('#fd-card-title'), page.text_content('#fd-card-title'))
        errs = session(pw, be, ALICE, own, width=390); check('no page errors (own food)', not errs, errs)

        # ---- F-07: the message bar does not cover the date or the meter, and the meter has no dead space under it
        be = Backend(); root(be)
        def toast(page):
            page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            check('no empty quick row under the meter when there is nothing to copy', not vis(page, '#fd-quick'))
            page.fill('#fd-name', 'bier pils'); until(lambda: page.locator('#fd-hits .fd-hit').count() > 0)
            page.locator('#fd-hits .fd-hit').first.click(); page.click('#fd-add')
            check('Added toast shows', until(lambda: vis(page, '#toast') and 'Added' in page.inner_text('#toast-text')))
            r = page.evaluate("(() => { const b = (s) => document.querySelector(s).getBoundingClientRect(); return { toast: b('#toast').bottom, date: b('#fd-date').top, meter: b('#fd-meter').top }; })()")
            check('it sits above the date and the meter', r['toast'] <= r['date'] + 0.5 and r['toast'] <= r['meter'] + 0.5, r)
        errs = session(pw, be, ALICE, toast, width=390); check('no page errors (toast)', not errs, errs)

        # ---- recent foods on an empty search box, and Copy to today on another day
        be = Backend(); root(be)
        NEVO = json.load(open(REPO + '/foods-nevo.json'))['foods'][:12]
        for i, r in enumerate(NEVO):
            be.docs.append({'path': 'yc/myfoods/nevo-%s' % r[0], 'data': {'food': 'nevo:%s' % r[0], 'name': r[1], 'aka': {}, 'n': i + 1, 'last': i, 'portions': {}}})
        YDAY = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        be.docs.append({'path': 'yc/food/' + YDAY, 'data': {'date': YDAY, 'entries': {'a': {'name': 'Rice', 'kcal': 130, 'p': 3, 'c': 28, 'f': 0.3, 'at': 1, 'g': 200, 'u': 'g'}}}})
        def recents(page):
            page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            page.click('#fd-name')
            check('an empty search box with focus shows six foods you use', until(lambda: page.locator('#fd-hits .fd-hit').count() == 6), page.locator('#fd-hits .fd-hit').count())
            names = [page.locator('#fd-hits .fd-hit b').nth(i).inner_text() for i in range(6)]
            want = [NEVO[i][1] for i in range(11, 5, -1)]
            check('the most used first', [n.split(' ')[0] for n in names] == [n.split(' ')[0] for n in want], names)
            page.fill('#fd-name', 'x'); check('one letter shows nothing', until(lambda: not vis(page, '#fd-hits')))
            page.fill('#fd-name', ''); check('clearing the box shows them again', until(lambda: page.locator('#fd-hits .fd-hit').count() == 6))
            page.keyboard.press('Escape')
            check('today has no Copy to today', page.locator('#fd-list .fd-row-copy').count() == 0)
            page.click('#fd-prev')
            check('another day offers Copy to today per entry', until(lambda: page.locator('#fd-list .fd-row-copy').count() == 1), page.inner_text('#fd-list'))
            page.click('#fd-list .fd-row-copy')
            check('it copies the entry to today with a toast', until(lambda: any(e.get('name') == 'Rice' for e in entries(be)) and 'Copied to today' in page.inner_text('#toast-text')), entries(be))
            check('the day you look at is unchanged', len(entries(be, YDAY)) == 1)
            page.click('#toast-undo')
            check('Undo takes the copy off again', until(lambda: not entries(be)), entries(be))
        errs = session(pw, be, ALICE, recents, width=390); check('no page errors (recents)', not errs, errs)

        # ---- one search with the connector: the plain food first, amounts said with the food
        be = Backend(); root(be)
        def shared(page):
            page.click('#tab-food'); page.wait_for_selector('#fd-name', state='visible', timeout=8000)
            def first(q):
                page.fill('#fd-name', q)
                until(lambda: page.locator('#fd-hits .fd-hit b').count() >= 1 and 'Loading' not in page.inner_text('#fd-hits'))
                page.wait_for_timeout(300)
                return page.locator('#fd-hits .fd-hit').first
            check('cucumber: the raw one first', 'raw' in first('cucumber').inner_text().lower() or 'rauw' in first('cucumber').inner_text().lower(), first('cucumber').inner_text())
            check('potato: not sweet potato', 'zoete' not in first('potato').inner_text().lower() and 'sweet' not in first('potato').inner_text().lower(), first('potato').inner_text())
            first('oat milk')
            t = page.inner_text('#fd-hits')
            check('oat milk: the oat drinks, no goat milk or porridge in their place', 'Drink haver-' in t and 'geit' not in t.lower() and 'pap' not in t.lower() and 'Plant versions of milk and yoghurt are not in the tables.' not in t, t)
            h = first('half a bag of crisps')
            check('half a bag of crisps: the line shows 87.5 g', '87.5 g' in h.inner_text(), h.inner_text())
            h.click(); page.wait_for_selector('#fd-g', state='visible', timeout=4000)
            check('and the card opens with 87.5', page.input_value('#fd-g') == '87.5', page.input_value('#fd-g'))
            page.click('#fd-cancel') if page.locator('#fd-cancel').count() else page.keyboard.press('Escape')
            page.fill('#fd-name', '')
            h = first('a large cookie')
            h.click(); page.wait_for_selector('#fd-g', state='visible', timeout=4000)
            check('a large cookie opens at 75 g', page.input_value('#fd-g') == '75', page.input_value('#fd-g'))
            check('the cookie sizes are offered as chips', 'ookie' in page.inner_text('#fd-amount') or 'koek' in page.inner_text('#fd-amount').lower(), page.inner_text('#fd-amount'))
            page.click('#fd-cancel') if page.locator('#fd-cancel').count() else page.keyboard.press('Escape')
            # amounts in other languages, a typing mistake, a dish word
            h = first('een halve zak chips')
            check('een halve zak chips: half a bag, 87.5 g', '87.5 g' in h.inner_text(), h.inner_text())
            h = first('zwei Scheiben Brot')
            check('zwei Scheiben Brot: two slices, 70 g', '70 g' in h.inner_text(), h.inner_text())
            h = first('chiken breast')
            check('chiken breast: the chicken fillet', 'kipfilet' in h.inner_text().lower() or 'chicken' in h.inner_text().lower(), h.inner_text())
            check('and it says which words it searched for', 'Showing foods for “chicken breast”' in page.inner_text('#fd-hits'), page.inner_text('#fd-hits'))
            first('kipfilet')
            check('a word that is found has no such line', 'Showing foods for' not in page.inner_text('#fd-hits'))
            h = first('spaghetti bolognese')
            check('spaghetti bolognese: the dish first', 'spaghetti bolognese' in h.inner_text().lower(), h.inner_text())
            check('and the pasta and the sauce with it', 'pasta witte' in page.inner_text('#fd-hits').lower() and 'bolognese-' in page.inner_text('#fd-hits').lower(), page.inner_text('#fd-hits'))
        errs = session(pw, be, ALICE, shared, width=390); check('no page errors (shared search)', not errs, errs)
finally:
    server.terminate()
check('nothing left the machine', not EXTERNAL, EXTERNAL)
done()
