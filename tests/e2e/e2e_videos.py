"""Exercise videos: a library exercise with a DeltaBolic video (and your own exercise linked to one) shows Watch how to do it under
How to do it in a workout and in the exercise list; one without a video shows no button. Nothing is asked of YouTube before the tap;
the tap puts in the youtube-nocookie.com player (allowed by the page's policy) with the credit to the channel under it."""
import datetime
from playwright.sync_api import sync_playwright
from harness import *
from harness import EXTERNAL

TODAY = datetime.date.today().isoformat()
LP, PU = 'bNmvKpJSWKM', 'g_cCyYK8my4'  # Lat pulldown (l10), Pull-up (l11)
YT = 'https://www.youtube-nocookie.com/'

def seed(be):
    be.docs.append({'path': 'yc', 'data': {'app': 'yes-coach', 'schema': 1, 'intro_seen': True}})
    ex = lambda name, lid=None: {'name': name, 'group': 'Back', 'category': 'strength', 'unit': 'kg', 'better': 'higher', **({'library_id': lid} if lid else {})}
    be.docs.append({'path': 'yc/exercises/lp', 'data': ex('Lat pulldown', 'l10')})
    be.docs.append({'path': 'yc/exercises/mine', 'data': ex('My pull-ups', 'l11')})  # your own name, linked to the library's Pull-up
    be.docs.append({'path': 'yc/exercises/chin', 'data': ex('Chin-up', 'l12')})  # in the library, no video
    wd = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][datetime.date.today().weekday()]
    it = lambda e, o: {'ex': e, 'order': o, 'sets': 2, 'reps': '8', 'target': '', 'target_at': TODAY, 'rest_s': 90, 'note': None}
    be.docs.append({'path': 'yc/templates/pull', 'data': {'name': 'Pull day', 'order': 1, 'kind': 'Pull', 'focus': 'Back', 'weekday': wd, 'items': [it('lp', 1), it('mine', 2), it('chin', 3)]}})

def stub(page, reqs):
    page.on('request', lambda r: reqs.append(r.url))
    # the player itself is not fetched: a page that stands in for it, so the test stays off the network
    page.route(YT + '**', lambda r: r.fulfill(status=200, content_type='text/html', body='<!doctype html><title>player</title><p>player</p>'))

def yt(reqs): return [u for u in reqs if 'youtube' in u]

def card(page, n):
    page.click('.fchip >> nth=%d' % n); page.wait_for_timeout(200)

server = serve()
try:
    with sync_playwright() as pw:
        be = Backend(); seed(be)
        def s1(page):
            reqs = []; stub(page, reqs)
            page.click('#tab-train'); page.wait_for_selector('#btn-start', state='visible', timeout=8000); page.click('#btn-start')
            page.wait_for_selector('#how-lp', state='attached'); page.wait_for_timeout(300)
            check('a library exercise with a video has the button under How to do it', page.locator('#how-lp .ex-video-btn').count() == 1)
            check('your own exercise linked to the library gets its video', page.locator('#how-mine .ex-video-btn').count() == 1)
            check('a library exercise without a video has none', page.locator('#how-chin').count() == 1 and page.locator('#how-chin .ex-video-btn').count() == 0)
            check('no iframe before the tap', page.locator('iframe').count() == 0)
            page.click('#how-lp summary')
            check('the button reads Watch how to do it', page.locator('#how-lp .ex-video-btn').text_content().strip() == 'Watch how to do it', page.locator('#how-lp .ex-video-btn').text_content())
            page.wait_for_timeout(500)
            check('nothing goes to YouTube before the tap', not yt(reqs), yt(reqs))
            page.click('#how-lp .ex-video-btn')
            fr = page.locator('#how-lp .ex-video iframe')
            check('the tap puts in the player', until(lambda: fr.count() == 1))
            src = fr.get_attribute('src') or ''
            check('the player is youtube-nocookie with the video id', src.startswith(YT + 'embed/' + LP), src)
            check('the player has a title', 'Exercise video' in (fr.get_attribute('title') or ''), fr.get_attribute('title'))
            check('the player is asked for only now', until(lambda: any(u.startswith(YT + 'embed/' + LP) for u in reqs)), yt(reqs))
            check('the player loaded under the policy', until(lambda: any(f.url.startswith(YT) for f in page.frames)), [f.url for f in page.frames])
            check('the button is gone', page.locator('#how-lp .ex-video-btn').count() == 0)
            box = fr.bounding_box()
            check('16:9', box and abs(box['width'] / box['height'] - 16 / 9) < 0.05, box)
            a = page.locator('#how-lp .ex-video-credit a')
            check('credit line', 'Video: DeltaBolic (Andrew Kwong)' in page.inner_text('#how-lp .ex-video-credit'), page.inner_text('#how-lp .ex-video-credit'))
            check('the credit links to the channel in a new tab', a.get_attribute('href') == 'https://www.youtube.com/@DeltaBolic' and a.get_attribute('target') == '_blank' and 'noopener' in (a.get_attribute('rel') or ''))
            check('only the tapped video loads', not any(PU in u for u in reqs))
            # ticking a set rebuilds nothing that closes the video
            page.locator('.set:has(#f-lp_1-load) .set-tick').click(); page.wait_for_timeout(500)
            check('the video stays after a tick', page.locator('#how-lp .ex-video iframe').count() == 1)
            card(page, 1)
            page.click('#how-mine summary'); page.click('#how-mine .ex-video-btn')
            check('the linked own exercise plays the Pull-up video', until(lambda: PU in (page.locator('#how-mine iframe').get_attribute('src') or '')))
        errs = session(pw, be, ALICE, s1, width=390, csp=True); check('no page errors or CSP errors (workout)', not errs, errs)

        be = Backend(); seed(be)
        def s2(page):
            reqs = []; stub(page, reqs)
            page.wait_for_selector('#tab-exercises', state='attached')
            page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-list .xl-row', timeout=8000)
            page.fill('#xl-search', 'chin-up'); page.wait_for_timeout(300)
            page.locator('#xl-list .xl-row:visible').filter(has=page.locator('.xl-name:text-is("Chin-up")')).click()
            check('the list: no button for an exercise without a video', page.locator('.xl-detail:visible').count() == 1 and page.locator('.xl-detail:visible .ex-video-btn').count() == 0)
            page.fill('#xl-search', 'lat pulldown'); page.wait_for_timeout(300)
            page.locator('#xl-list .xl-row:visible').filter(has=page.locator('.xl-name:text-is("Lat pulldown")')).click()
            b = page.locator('.xl-detail:visible .ex-video-btn')
            check('the list: the button in the opened exercise', until(lambda: b.count() == 1), page.locator('#xl-list').inner_text()[:600])
            check('the list: nothing from YouTube before the tap', not yt(reqs), yt(reqs))
            b.click()
            check('the list: the player after the tap', until(lambda: LP in (page.locator('.xl-detail:visible iframe').get_attribute('src') or '')))
            check('the list: the credit', page.locator('.xl-detail:visible .ex-video-credit a[href="https://www.youtube.com/@DeltaBolic"]').count() == 1)
        errs = session(pw, be, ALICE, s2, width=1000, csp=True); check('no page errors or CSP errors (exercise list)', not errs, errs)

        be = Backend(); seed(be)
        def s3(page):
            reqs = []; stub(page, reqs)
            page.click('#tab-train'); page.wait_for_selector('#btn-start', state='visible', timeout=8000); page.click('#btn-start')
            page.wait_for_selector('#how-lp', state='attached'); page.click('#how-lp summary')
            check('German: the button is translated', until(lambda: page.locator('#how-lp .ex-video-btn').text_content().strip() == 'Ansehen, wie es geht'), page.locator('#how-lp .ex-video-btn').text_content())
            page.click('#how-lp .ex-video-btn')
            check('German: the credit is translated', until(lambda: page.inner_text('#how-lp .ex-video-credit').startswith('Video: DeltaBolic')), page.inner_text('#how-lp .ex-video-credit'))
            check('German: the title is translated', until(lambda: (page.locator('#how-lp iframe').get_attribute('title') or '').startswith('Übungsvideo')), page.locator('#how-lp iframe').get_attribute('title'))
        errs = session(pw, be, ALICE, s3, width=390, lang='de'); check('no page errors (German)', not errs, errs)
        check('no outside requests', not EXTERNAL, EXTERNAL)
finally:
    server.terminate()
done()
