"""Exercise videos: a library exercise with a DeltaBolic video (and your own exercise linked to one) shows Watch how to do it under
How to do it in a workout and in the exercise list; one without a video shows no button. Nothing is asked of YouTube before the tap;
the tap puts in the youtube-nocookie.com player (allowed by the page's policy) with the credit to the channel under it. The player is
muted and inline, so music keeps playing, and it is taken out once it is out of sight: How to closed, another exercise, another screen."""
from harness import *

LP, PU = 'bNmvKpJSWKM', 'g_cCyYK8my4'  # Lat pulldown (l10), Pull-up (l11)
YT = 'https://www.youtube-nocookie.com/'

def seed(be):
    seed_root(be)
    seed_exercise(be, 'lp', 'Lat pulldown', 'Back', library_id='l10')
    seed_exercise(be, 'mine', 'My pull-ups', 'Back', library_id='l11')  # your own name, linked to the library's Pull-up
    seed_exercise(be, 'chin', 'Assisted dip', 'Chest', library_id='l09')  # in the library, no video (the id 'chin' is only a name here)
    seed_template(be, 'pull', 'Pull day', [item(e, o, 2, '8', TODAY, 90) for o, e in enumerate(('lp', 'mine', 'chin'), 1)], kind='Pull', focus='Back', weekday=WEEKDAY)

def stub(page, reqs):
    page.on('request', lambda r: reqs.append(r.url))
    # the player itself is not fetched: a page that stands in for it, so the test stays off the network
    page.route(YT + '**', lambda r: r.fulfill(status=200, content_type='text/html', body='<!doctype html><title>player</title><p>player</p>'))

def yt(reqs): return [u for u in reqs if 'youtube' in u]

def card(page, n):
    page.click('.fchip >> nth=%d' % n); page.wait_for_timeout(200)

with browse() as pw:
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
        tick(page, 'lp_1'); page.wait_for_timeout(500)
        check('the video stays after a tick', page.locator('#how-lp .ex-video iframe').count() == 1)
        card(page, 1)
        page.click('#how-mine summary'); page.click('#how-mine .ex-video-btn')
        check('the linked own exercise plays the Pull-up video', until(lambda: PU in (page.locator('#how-mine iframe').get_attribute('src') or '')))
        src = page.locator('#how-mine iframe').get_attribute('src') or ''
        check('it plays muted and in the page, so the music you train to keeps playing', 'mute=1' in src and 'playsinline=1' in src, src)
        check('the next exercise stopped the first video: its button is back', page.locator('#how-lp iframe').count() == 0 and page.locator('#how-lp .ex-video-btn').count() == 1)
        page.click('#how-mine summary')
        check('closing How to do it stops the video (once it has folded shut)', until(lambda: page.locator('#how-mine iframe').count() == 0 and page.locator('#how-mine .ex-video-btn').count() == 1, 3))
        page.click('#how-mine summary'); page.click('#how-mine .ex-video-btn'); until(lambda: page.locator('#how-mine iframe').count() == 1)
        page.click('#sb-back')
        check('leaving the workout screen stops the video', until(lambda: page.locator('#how-mine iframe').count() == 0, 3), page.locator('#how-mine iframe').count())
    errs = session(pw, be, ALICE, s1, width=390, csp=True); check('no page errors or CSP errors (workout)', not errs, errs)

    be = Backend(); seed(be)
    def s2(page):
        reqs = []; stub(page, reqs)
        page.wait_for_selector('#tab-exercises', state='attached')
        page.evaluate("document.querySelector('#tab-exercises').click()"); page.wait_for_selector('#xl-list .xl-row', timeout=8000)
        page.fill('#xl-search', 'assisted dip'); page.wait_for_timeout(300)
        page.locator('#xl-list .xl-row:visible').filter(has=page.locator('.xl-name:text-is("Assisted dip")')).click()
        check('the list: no button for an exercise without a video', page.locator('.xl-detail:visible').count() == 1 and page.locator('.xl-detail:visible .ex-video-btn').count() == 0)
        page.fill('#xl-search', 'lat pulldown'); page.wait_for_timeout(300)
        page.locator('#xl-list .xl-row:visible').filter(has=page.locator('.xl-name:text-is("Lat pulldown")')).click()
        b = page.locator('.xl-detail:visible .ex-video-btn')
        check('the list: the button in the opened exercise', until(lambda: b.count() == 1), page.locator('#xl-list').inner_text()[:600])
        check('the list: nothing from YouTube before the tap', not yt(reqs), yt(reqs))
        b.click()
        check('the list: the player after the tap', until(lambda: LP in (page.locator('.xl-detail:visible iframe').get_attribute('src') or '')))
        check('the list: the credit', page.locator('.xl-detail:visible .ex-video-credit a[href="https://www.youtube.com/@DeltaBolic"]').count() == 1)
        page.locator('#xl-list .xl-row:visible').filter(has=page.locator('.xl-name:text-is("Lat pulldown")')).click()
        check('the list: closing the exercise stops the video', until(lambda: page.locator('.xl-detail iframe').count() == 0, 3), page.locator('.xl-detail iframe').count())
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
    session_ok(pw, be, s3, 'German', width=390, lang='de')
    be = Backend(); seed_root(be)
    seed_exercise(be, 'ham', 'Hammer curl', 'Arms', library_id='l31')
    seed_template(be, 'arms', 'Arm day', [item('ham', 1, 2, '10', TODAY, 60)], kind='Other', focus='Arms', weekday=WEEKDAY)
    def s4(page):
        reqs = []; stub(page, reqs)
        page.click('#tab-train'); page.wait_for_selector('#btn-start', state='visible', timeout=8000); page.click('#btn-start')
        page.wait_for_selector('#how-ham', state='attached'); page.click('#how-ham summary'); page.click('#how-ham .ex-video-btn')
        a = page.locator('#how-ham .ex-video-credit a')
        check('another channel: the credit names it and links to it', until(lambda: a.count() == 1) and a.text_content() == 'Scott Herman Fitness' and a.get_attribute('href') == 'https://www.youtube.com/@ScottHermanFitness', a.text_content() if a.count() else None)
    session_ok(pw, be, s4, 'other channel', width=390)
    no_outside_requests()

# ---- the list: every id points at a library exercise with a known channel, the app and tools/exercise-videos.json agree,
# and the common lifts are in it
import json as _json, re as _re, os as _os
_repo = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..')
_src = open(_os.path.join(_repo, 'src', 'yes-coach.html'), encoding='utf-8').read()
_vid = _json.loads(_re.search(r'^const LIB_VIDEO = (\{.*\});$', _src, _re.M).group(1))
_lib = {l['id']: l['name'] for l in _json.loads(_re.search(r'^const LIB = (\[.*\]);$', _src, _re.M).group(1))}
_chan = set(_re.findall(r"^  ([A-Z0-9]{2}): \['", _src[_src.index('const VIDEO_CHANNELS'):_src.index('};', _src.index('const VIDEO_CHANNELS'))], _re.M))
_tool = _json.load(open(_os.path.join(_repo, 'tools', 'exercise-videos.json'), encoding='utf-8'))
check('every video belongs to a library exercise', all(k in _lib for k in _vid), [k for k in _vid if k not in _lib])
check('every video names a channel the credit line knows', all(v[1] in _chan for v in _vid.values()), sorted({v[1] for v in _vid.values()} - _chan))
check('the app and the tools list have the same videos and channels', _vid == {k: [v[1], v[3]] for k, v in _tool.items()})
check('the tools list names each exercise as the library does', all(_lib[k] == v[0] for k, v in _tool.items()), [(k, v[0], _lib.get(k)) for k, v in _tool.items() if _lib.get(k) != v[0]])
for _n in ('Barbell bench press', 'Squat', 'Romanian deadlift', 'Seated cable row', 'Face pull', 'Lat pulldown', 'Deadlift', 'Hammer curl', 'Chin-up', 'Walking lunge', 'Power clean', 'Kettlebell swing'):
    check('%s has a video' % _n, any(_lib[k] == _n for k in _vid))
# one video may show two exercises (Chest OR Triceps Dip, Hanging Knee / Leg Raise, Back Extension); no more than that
_seen = {}
for _k, _v in _vid.items(): _seen.setdefault(_v[0], []).append(_lib[_k])
check('a video is shared by at most two exercises', all(len(x) <= 2 for x in _seen.values()), {k: x for k, x in _seen.items() if len(x) > 2})
done()
