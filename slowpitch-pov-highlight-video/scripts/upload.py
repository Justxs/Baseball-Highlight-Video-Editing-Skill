"""Upload finished videos and Shorts to YouTube with the YouTube Data API v3: the video, title, description
(chapters), tags, category, recording date, privacy or a scheduled publish time, the thumbnail and the playlist.

  python upload.py login [--client-secret client_secret.json]   # once: sign in in the browser, pick the channel
  python upload.py EDIT.json [EDIT2.json ...] --dry-run          # what would be sent; no sign-in, no network
  python upload.py EDIT.json [EDIT2.json ...] [--publish-at "2026-12-18 18:00" [--every 1]] [--privacy private]
                   [--playlist "Season 2026"] [--shorts-playlist "Shorts 2026"] [--title N] [--video FILE.mp4]
  python upload.py EDIT.json --update                            # re-send metadata + thumbnail of an uploaded one

The metadata comes from out/<name>_youtube.json, written by youtube.py (edit "title", "description", "tags"
there, or pass --title N to pick title option N). A _youtube.json path may be given instead of the edit file.
The video is found next to the project: the newest <name>_4K.mp4 or <name>.mp4 (also with _60fps) in the edit file's folder or the one above
(C:/Videos/<Project>/); --video for anything else (one file only).

Privacy: default "private" (only the owner sees it; publish in Studio). --publish-at schedules it: the video is
uploaded private and YouTube makes it public at that time. Times are Europe/Vilnius (--tz) unless they carry
an offset; with several files --every DAYS spaces them (default 1: long video first, then a Short a day, as
the files are listed). A time in the past is refused (YouTube would publish at once).
Playlists are looked up (or created with --create-playlist) before the first upload, so a wrong name stops the run
while nothing has been sent; a second run also adds an uploaded video to a playlist it is still missing from.
After the upload: the thumbnail (Shorts: once YouTube has finished processing, or it may not stick), the
playlist(s), then a check that YouTube kept the privacy / schedule (an unaudited API project gets every upload
locked to private: see SKILL.md). Each upload is recorded in out/<name>_upload.json (video id, link, schedule);
a second run skips recorded videos (--force uploads again, --update re-sends metadata and the thumbnail).
Before uploading, qc.py checks the file (--skip-qc to skip); a FAIL stops that video.

What the API cannot do (printed at the end as "in Studio"): Test & Compare thumbnails, Shorts "Related video",
end screens. Quota: uploads have their own bucket (100 a day); thumbnail + playlist + update are 50 units each
of the 10,000 a day.

Credentials live outside the skill and the repo: %APPDATA%/slowpitch-youtube/ on Windows (else
~/.config/slowpitch-youtube/): client_secret.json (the OAuth "Desktop app" client from Google Cloud) and
token.json (written at login). Needs: pip install google-api-python-client google-auth-oauthlib tzdata
"""
import argparse, datetime as dt, json, os, random, subprocess, sys, time

SCOPES = ['https://www.googleapis.com/auth/youtube']        # upload, thumbnails, playlists, update
HERE = os.path.dirname(os.path.abspath(__file__))
CONF = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~/.config'), 'slowpitch-youtube')
SECRET, TOKEN = os.path.join(CONF, 'client_secret.json'), os.path.join(CONF, 'token.json')
PIP = 'pip install google-api-python-client google-auth-oauthlib tzdata'
AUDIT_FORM = 'https://support.google.com/youtube/contact/yt_api_form'
THUMB_MAX = 2 * 1024 * 1024      # 2 MiB: the old general limit, still enforced for some channels; stay under it
CHUNK = 32 * 1024 * 1024
RETRY_STATUS = {500, 502, 503, 504}


# ---------------------------------------------------------------- metadata, files, checks (no network)

def tag_length(tags):
    """YouTube's count for the 500-character tag limit: separators count, a tag with a space adds 2 (quotes)."""
    return sum(len(t) + (2 if ' ' in t else 0) for t in tags) + max(len(tags) - 1, 0)


def fit_tags(tags):
    out, seen = [], set()
    for t in (str(t).strip() for t in tags):
        if 1 < len(t) <= 100 and t.lower() not in seen and tag_length(out + [t]) <= 500:
            out.append(t); seen.add(t.lower())
    return out


def find_meta(path):
    """(meta dict, path of _youtube.json, out dir, name) from an edit file or a _youtube.json."""
    d = json.load(open(path, encoding='utf-8'))
    if 'timeline' in d:                       # edit file
        name = d['name']; od = os.path.join(os.path.dirname(os.path.abspath(path)), 'out')
        mp = os.path.join(od, f'{name}_youtube.json')
        if not os.path.exists(mp):
            sys.exit(f'{mp} is missing: run youtube.py {path} first (it writes the title, description and thumbnails)')
        return json.load(open(mp, encoding='utf-8')), mp, od, name
    if 'title' in d and 'description' in d:   # _youtube.json
        od = os.path.dirname(os.path.abspath(path)); name = os.path.basename(path)[:-len('_youtube.json')]
        return d, path, od, name
    sys.exit(f'{path}: neither an edit file nor a _youtube.json')


def find_video(od, name):
    """The newest <name>[_4K][_60fps].mp4 in the project folder, else in the work folder."""
    work = os.path.dirname(od); proj = os.path.dirname(work)
    for d in (proj, work):
        hits = [p for p in (os.path.join(d, name + s + '.mp4') for s in ('_4K', '_4K_60fps', '', '_60fps')) if os.path.exists(p)]
        if hits:
            return max(hits, key=os.path.getmtime)
    return None


def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height:format=duration', '-of', 'json', path], capture_output=True, text=True)
    if r.returncode:
        return None
    j = json.loads(r.stdout); s = (j.get('streams') or [{}])[0]
    return s.get('width'), s.get('height'), float(j.get('format', {}).get('duration', 0))


def parse_time(s, tz):
    from zoneinfo import ZoneInfo
    s = s.strip().replace('T', ' ')
    for fmt in ('%Y-%m-%d %H:%M:%S%z', '%Y-%m-%d %H:%M%z', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M'):
        try:
            t = dt.datetime.strptime(s.replace('Z', '+0000'), fmt)
            return t if t.tzinfo else t.replace(tzinfo=ZoneInfo(tz))
        except ValueError:
            pass
    sys.exit(f'--publish-at "{s}": use "YYYY-MM-DD HH:MM" ({tz}) or an ISO time with an offset')


def utc_iso(t):
    return t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')


def build(meta, a, publish_at):
    """The videos.insert / videos.update body, and a list of problems (empty = OK)."""
    errs = []
    opts = meta.get('title_options') or [meta['title']]
    title = meta['title']
    if a.title is not None:
        if 1 <= a.title <= len(opts):
            title = opts[a.title - 1]
        else:
            errs.append(f'--title {a.title}: there are {len(opts)} title options')
    short = meta.get('format') == 'short'
    if short and '#shorts' not in title.lower():
        title = f'{title} #shorts'
    desc = meta.get('description', '')
    for k, v, mx in (('title', title, 100), ('description', desc, 5000)):
        if len(v) > mx:
            errs.append(f'{k} is {len(v)} characters (YouTube allows {mx})')
        if '<' in v or '>' in v:
            errs.append(f'{k} contains < or > (YouTube refuses them)')
    if not title.strip():
        errs.append('empty title')
    tags = fit_tags(meta.get('tags', []))
    dropped = [t for t in meta.get('tags', []) if t not in tags]
    body = {'snippet': {'title': title, 'description': desc, 'tags': tags, 'categoryId': str(meta.get('category', '17')),
                        'defaultLanguage': meta.get('language', 'en')},
            'status': {'privacyStatus': 'private' if publish_at else (a.privacy or 'private'), 'selfDeclaredMadeForKids': False,
                       'embeddable': True, 'publicStatsViewable': True, 'license': 'youtube',
                       'containsSyntheticMedia': bool(meta.get('altered_content', False))}}
    if publish_at:
        body['status']['publishAt'] = utc_iso(publish_at)
    if meta.get('recording_date'):
        body['recordingDetails'] = {'recordingDate': f"{meta['recording_date']}T12:00:00.000Z"}
    return body, errs, dropped


def thumb_file(od, meta):
    """First thumbnail, re-compressed under 2 MiB when needed. (path to send, path of the original) or (None, None)."""
    names = meta.get('thumbnails') or []
    if not names:
        return None, None
    p = names[0] if os.path.isabs(names[0]) else os.path.join(od, names[0])
    if not os.path.exists(p):
        return None, p
    if os.path.getsize(p) <= THUMB_MAX:
        return p, p
    from PIL import Image
    im = Image.open(p).convert('RGB'); q = 90; small = os.path.splitext(p)[0] + '_upload.jpg'
    while True:
        im.save(small, quality=q)
        if os.path.getsize(small) <= THUMB_MAX or q <= 60:
            return small, p
        q -= 5


def links(vid, short):
    return (f'https://youtube.com/shorts/{vid}' if short else f'https://youtu.be/{vid}',
            f'https://studio.youtube.com/video/{vid}/edit')


# ---------------------------------------------------------------- YouTube (network)

def need_libs():
    try:
        import googleapiclient, google_auth_oauthlib  # noqa: F401
    except ImportError:
        sys.exit(f'the Google API client is not installed: {PIP}')


def service(interactive=False):
    need_libs()
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build as gbuild
    creds = Credentials.from_authorized_user_file(TOKEN, SCOPES) if os.path.exists(TOKEN) else None
    if creds and not creds.valid and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception as ex:                       # revoked, or a "Testing" app's 7-day token ran out
            print(f'sign-in expired ({ex.__class__.__name__}); signing in again')
            creds = None
    if not creds or not creds.valid:
        if not interactive:
            sys.exit('not signed in to YouTube (or the sign-in expired: a "Testing" Google app\'s lasts 7 days): '
                     'run  python upload.py login  on the PC, in a browser')
        if not os.path.exists(SECRET):
            sys.exit(f'{SECRET} is missing: download the OAuth "Desktop app" client JSON from Google Cloud and pass '
                     f'it with --client-secret (setup steps in SKILL.md, "Upload to YouTube")')
        flow = InstalledAppFlow.from_client_secrets_file(SECRET, SCOPES)
        creds = flow.run_local_server(port=0, prompt='consent', open_browser=True,
                                      authorization_prompt_message='Sign in and pick the channel in the browser:\n{url}')
        os.makedirs(CONF, exist_ok=True)
        with open(TOKEN, 'w') as f:
            f.write(creds.to_json())
        try:
            os.chmod(TOKEN, 0o600)
        except OSError:
            pass
    return gbuild('youtube', 'v3', credentials=creds, cache_discovery=False)


def call(req, what, tries=6):
    """Execute with retries on 5xx / network errors (exponential backoff)."""
    from googleapiclient.errors import HttpError
    for k in range(tries):
        try:
            return req.execute()
        except HttpError as ex:
            if ex.resp.status not in RETRY_STATUS or k == tries - 1:
                raise
        except (OSError, TimeoutError):
            if k == tries - 1:
                raise
        wait = min(2 ** k + random.random(), 60); print(f'  {what}: retry in {wait:.0f} s'); time.sleep(wait)


def channel(yt):
    r = call(yt.channels().list(part='snippet', mine=True), 'channel')
    items = r.get('items') or []
    if not items:
        sys.exit('this Google account has no YouTube channel (pick the channel, e.g. a brand account, at login)')
    return items[0]['id'], items[0]['snippet']['title']


def upload_file(yt, path, body, notify):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    media = MediaFileUpload(path, mimetype='video/mp4', chunksize=CHUNK, resumable=True)
    req = yt.videos().insert(part=','.join(body), body=body, media_body=media, notifySubscribers=notify)
    size = os.path.getsize(path); t0 = time.time(); resp = None; fails = 0; last = -1
    while resp is None:
        try:
            status, resp = req.next_chunk()
            fails = 0
            if status:
                done = status.resumable_progress; pct = int(100 * done / size)
                if pct // 5 != last // 5:
                    rate = done / max(time.time() - t0, 1e-3)
                    print(f'  {pct:3d} %  {done / 2**20:,.0f} / {size / 2**20:,.0f} MB  {rate / 2**20:.1f} MB/s  '
                          f'ETA {int((size - done) / max(rate, 1)) // 60}:{int((size - done) / max(rate, 1)) % 60:02d}', flush=True)
                    last = pct
        except HttpError as ex:
            if ex.resp.status not in RETRY_STATUS:
                raise
            fails += 1
        except (OSError, TimeoutError):
            fails += 1
        if fails:
            if fails > 10:
                sys.exit('upload failed 10 times in a row: check the connection and run again')
            wait = min(2 ** fails + random.random(), 64); print(f'  connection problem, resuming in {wait:.0f} s'); time.sleep(wait)
    print(f'  uploaded {size / 2**20:,.0f} MB in {int(time.time() - t0) // 60}:{int(time.time() - t0) % 60:02d}')
    return resp


def wait_processed(yt, vid, minutes):
    """Poll processingDetails until YouTube has processed the video (needed before a Short's thumbnail)."""
    end = time.time() + minutes * 60; st = None
    while time.time() < end:
        items = call(yt.videos().list(part='processingDetails,status', id=vid), 'status').get('items') or []
        if items:
            st = items[0].get('processingDetails', {}).get('processingStatus')
            if st in ('succeeded', 'failed', 'terminated'):
                return st
        time.sleep(30)
    return st or 'unknown'


def set_thumb(yt, vid, path):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    try:
        call(yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(path, mimetype='image/jpeg')), 'thumbnail')
        return 'set'
    except HttpError as ex:
        msg = str(ex)
        if ex.resp.status == 403:
            return ('refused (403): custom thumbnails need a verified channel (phone check at '
                    'https://www.youtube.com/verify), then set it in Studio')
        return f'failed ({ex.resp.status}): {msg[:160]}'


def playlist_id(yt, name, create, privacy, cache):
    if name in cache:
        return cache[name]
    if name.startswith('PL') and ' ' not in name and len(name) > 20:
        cache[name] = name; return name
    tok = None
    while True:
        r = call(yt.playlists().list(part='snippet', mine=True, maxResults=50, pageToken=tok), 'playlists')
        for it in r.get('items', []):
            if it['snippet']['title'].strip().lower() == name.strip().lower():
                cache[name] = it['id']; return it['id']
        tok = r.get('nextPageToken')
        if not tok:
            break
    if not create:
        sys.exit(f'no playlist named "{name}" on this channel (check the name, or add --create-playlist)')
    r = call(yt.playlists().insert(part='snippet,status', body={'snippet': {'title': name},
                                                                 'status': {'privacyStatus': privacy}}), 'create playlist')
    print(f'  created playlist "{name}" ({privacy})')
    cache[name] = r['id']; return r['id']


def add_to_playlist(yt, pid, vid):
    from googleapiclient.errors import HttpError
    try:
        if call(yt.playlistItems().list(part='id', playlistId=pid, videoId=vid), 'playlist').get('items'):
            return 'already in it'
        call(yt.playlistItems().insert(part='snippet', body={'snippet': {'playlistId': pid, 'resourceId':
                                                                         {'kind': 'youtube#video', 'videoId': vid}}}), 'playlist')
        return 'added'
    except HttpError as ex:
        return f'failed ({ex.resp.status})'


def join_playlist(yt, it, vid, cache):
    """Add an uploaded video to its playlist and record it; [] when there is nothing to do."""
    if not it['playlist'] or it['done'].get('playlist_id') == cache[it['playlist']]:
        return []
    pid = cache[it['playlist']]; got = add_to_playlist(yt, pid, vid)
    if not got.startswith('failed'):
        it['done'].update(playlist=it['playlist'], playlist_id=pid); save_record(it)
    else:
        got += '; run the same command again to retry'
    return [f"playlist \"{it['playlist']}\": {got}"]


def save_record(it):
    with open(it['rec'], 'w', encoding='utf-8') as f:
        json.dump(it['done'], f, ensure_ascii=False, indent=2)


def verify(yt, vid, body):
    """What YouTube kept: privacy and schedule. A mismatch = the project's uploads are locked private (audit)."""
    items = call(yt.videos().list(part='status', id=vid), 'status').get('items') or []
    if not items:
        return ['video not found right after the upload (check Studio)']
    got, want = items[0]['status'], body['status']; warn = []
    if got.get('privacyStatus') != want['privacyStatus']:
        warn.append(f"privacy is {got.get('privacyStatus')}, asked for {want['privacyStatus']}")
    if want.get('publishAt') and not got.get('publishAt'):
        warn.append('the scheduled publish time was dropped')
    if got.get('uploadStatus') in ('rejected', 'failed'):
        warn.append(f"upload {got['uploadStatus']}: {got.get('rejectionReason') or got.get('failureReason')}")
    if warn and (want['privacyStatus'] != 'private' or want.get('publishAt')):
        warn.append('this API project is probably not audited yet, so YouTube locks its uploads to private. '
                    f'Submit the audit form ({AUDIT_FORM}); until then upload in Studio or keep --privacy private')
    return warn


# ---------------------------------------------------------------- main

def plan(a):
    items = []
    for k, path in enumerate(a.files):
        meta, mp, od, name = find_meta(path)
        video = a.video or find_video(od, name)
        when = None
        if a.publish_at:
            when = parse_time(a.publish_at, a.tz) + dt.timedelta(days=a.every * k)
        body, errs, dropped = build(meta, a, when)
        short = meta.get('format') == 'short'
        rec = os.path.join(od, f'{name}_upload.json')
        done = json.load(open(rec, encoding='utf-8')) if os.path.exists(rec) else None
        uploading = not done or a.force
        if not uploading:
            pass
        elif not video or not os.path.exists(video):
            errs.append(f'final video not found ({name}_4K.mp4 / {name}.mp4 next to the project): pass --video')
        else:
            pr = probe(video)
            if not pr:
                errs.append(f'{video}: not a readable video (ffprobe)')
            elif short and (pr[0] > pr[1] or pr[2] > 180):
                errs.append(f'{os.path.basename(video)}: a Short must be vertical and <= 180 s '
                            f'(it is {pr[0]}x{pr[1]}, {pr[2]:.1f} s)')
        if when and when < dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=15):
            errs.append(f'publish time {when:%Y-%m-%d %H:%M %Z} is in the past or too close (YouTube would publish at once)')
        thumb, thumb_src = thumb_file(od, meta)
        if thumb_src and not thumb:
            errs.append(f'thumbnail {thumb_src} is missing (run youtube.py again)')
        pl = a.shorts_playlist if short and a.shorts_playlist else a.playlist or meta.get('playlist')
        items.append(dict(path=path, meta=meta, meta_path=mp, od=od, name=name, video=video, when=when, body=body,
                          errs=errs, dropped=dropped, short=short, rec=rec, done=done, thumb=thumb, playlist=pl))
    return items


def show(it, tz):
    b = it['body']; s = b['snippet']; st = b['status']
    print(f"\n== {it['name']}  ({'Short' if it['short'] else 'video'})")
    print(f"  file       {it['video']}" + (f"  ({os.path.getsize(it['video']) / 2**20:,.0f} MB)" if it['video'] and os.path.exists(it['video']) else ''))
    print(f"  title      {s['title']}")
    if it['when']:
        from zoneinfo import ZoneInfo
        print(f"  publish    scheduled {it['when'].astimezone(ZoneInfo(tz)):%a %Y-%m-%d %H:%M} {tz} "
              f"({st['publishAt']}), private until then")
    else:
        print(f"  privacy    {st['privacyStatus']}")
    print(f"  category   {s['categoryId']}  language {s['defaultLanguage']}  recorded "
          f"{b.get('recordingDetails', {}).get('recordingDate', '?')[:10]}  made for kids: no  altered content: "
          f"{'yes' if st['containsSyntheticMedia'] else 'no'}")
    print(f"  tags       {', '.join(s['tags'])}  ({tag_length(s['tags'])}/500)" +
          (f"  dropped: {', '.join(it['dropped'])}" if it['dropped'] else ''))
    print(f"  thumbnail  {it['thumb'] or 'none'}" + (f"  ({os.path.getsize(it['thumb']) // 1024} KB)" if it['thumb'] else ''))
    print(f"  playlist   {it['playlist'] or 'none'}")
    print('  description:\n    ' + s['description'].replace('\n', '\n    '))
    if it['done']:
        print(f"  ALREADY UPLOADED {it['done'].get('url')} on {it['done'].get('uploaded_at', '?')[:16]}"
              " (skipped; --update re-sends metadata, --force uploads again)")
    for e in it['errs']:
        print(f'  PROBLEM    {e}')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('files', nargs='+', help='edit files or _youtube.json files, in publishing order; or "login"')
    ap.add_argument('--client-secret', help='login: the OAuth Desktop-app client JSON to store in ' + CONF)
    ap.add_argument('--video', help='the video file (only with one edit file)')
    ap.add_argument('--title', type=int, help='use title option N (1-based) from _youtube.json')
    ap.add_argument('--privacy', choices=['private', 'unlisted', 'public'],
                    help='default private; with --update only sent when given (or with --publish-at)')
    ap.add_argument('--publish-at', help='schedule: "YYYY-MM-DD HH:MM" in --tz (or ISO with offset); forces private until then')
    ap.add_argument('--every', type=float, default=1.0, help='days between the scheduled times of the listed files (default 1)')
    ap.add_argument('--tz', default='Europe/Vilnius')
    ap.add_argument('--playlist', help='playlist name or id for the videos (default: "playlist" in _youtube.json)')
    ap.add_argument('--shorts-playlist', help='playlist for the Shorts (default: --playlist)')
    ap.add_argument('--create-playlist', action='store_true', help='create a missing playlist')
    ap.add_argument('--playlist-privacy', choices=['private', 'unlisted', 'public'], default='public')
    ap.add_argument('--no-notify', action='store_true', help="don't notify subscribers")
    ap.add_argument('--wait', type=float, default=20, help='minutes to wait for processing before a Short\'s thumbnail')
    ap.add_argument('--dry-run', action='store_true', help='print what would be sent; no sign-in, no network')
    ap.add_argument('--update', action='store_true', help='re-send title, description, tags, privacy and thumbnail of uploaded videos')
    ap.add_argument('--force', action='store_true', help='upload again even when out/<name>_upload.json exists')
    ap.add_argument('--skip-qc', action='store_true')
    a = ap.parse_args()

    if a.files == ['login']:
        if a.client_secret:
            os.makedirs(CONF, exist_ok=True)
            with open(a.client_secret, encoding='utf-8') as f:
                j = json.load(f)
            if 'installed' not in j:
                sys.exit('that client JSON is not a "Desktop app" OAuth client (create one of type Desktop app)')
            with open(SECRET, 'w', encoding='utf-8') as f:
                json.dump(j, f)
        if os.path.exists(TOKEN):
            os.remove(TOKEN)                       # a fresh sign-in, so the channel can be picked again
        yt = service(interactive=True)
        cid, ctitle = channel(yt)
        print(f'LOGIN OK  channel "{ctitle}" ({cid}); token in {TOKEN}')
        return
    if a.video and len(a.files) > 1:
        sys.exit('--video works with one edit file only')

    items = plan(a)
    for it in items:
        show(it, a.tz)
    bad = [it for it in items if it['errs'] and not (it['done'] and not a.force and not a.update)]
    if a.dry_run:
        print(f"\nDRY RUN: {len(items)} file(s), {len(bad)} with problems. Nothing was sent.")
        sys.exit(1 if bad else 0)
    if bad:
        sys.exit('\nfix the PROBLEM rows first; nothing was uploaded')

    yt = service()
    cid, ctitle = channel(yt)
    print(f'\nchannel: "{ctitle}" ({cid})')
    cache, summary = {}, []
    for it in items:                               # before any upload: a wrong playlist name must stop the run here
        if it['playlist']:
            playlist_id(yt, it['playlist'], a.create_playlist, a.playlist_privacy, cache)
    for it in items:
        b, short = it['body'], it['short']
        if it['done'] and not a.force:
            if not a.update:
                vid = it['done']['video_id']
                summary.append((it, vid, 'skipped (already uploaded)', join_playlist(yt, it, vid, cache))); continue
            vid = it['done']['video_id']; print(f"\n== updating {it['name']} ({vid})")
            if not (a.publish_at or a.privacy):        # keep what YouTube has (a schedule, or public by now)
                b = {k: v for k, v in b.items() if k != 'status'}
            call(yt.videos().update(part=','.join(b), body={'id': vid, **b}), 'update')
            notes = [f"thumbnail: {set_thumb(yt, vid, it['thumb'])}"] if it['thumb'] else []
            it['done'].update(title=b['snippet']['title'], updated_at=dt.datetime.now().isoformat(timespec='seconds'))
            if 'status' in b:
                it['done'].update(privacy=b['status']['privacyStatus'], publish_at=b['status'].get('publishAt'))
            save_record(it); notes += join_playlist(yt, it, vid, cache)
            summary.append((it, vid, 'updated', notes + (verify(yt, vid, b) if 'status' in b else []))); continue
        if not a.skip_qc:
            q = subprocess.run([sys.executable, os.path.join(HERE, 'qc.py'), it['video'], '--kind', 'final'])
            if q.returncode:
                summary.append((it, None, 'NOT uploaded: qc.py FAIL (fix it, or --skip-qc)', [])); continue
        print(f"\n== uploading {it['name']}: {os.path.basename(it['video'])}")
        resp = upload_file(yt, it['video'], b, not a.no_notify)
        vid = resp['id']; url, studio = links(vid, short); notes = []
        it['done'] = {'video_id': vid, 'url': url, 'studio': studio, 'channel': ctitle, 'channel_id': cid,
               'title': b['snippet']['title'], 'privacy': b['status']['privacyStatus'],
               'publish_at': b['status'].get('publishAt'), 'file': it['video'],
               'uploaded_at': dt.datetime.now().isoformat(timespec='seconds')}
        save_record(it)                            # before anything can fail
        if it['thumb']:
            if short:
                print(f'  waiting for YouTube to process the Short (up to {a.wait:.0f} min) before the thumbnail')
                st = wait_processed(yt, vid, a.wait)
                notes.append(f'thumbnail: {set_thumb(yt, vid, it["thumb"])}' if st == 'succeeded' else
                             f'thumbnail: not set (processing {st}); later: upload.py {it["path"]} --update')
            else:
                notes.append(f"thumbnail: {set_thumb(yt, vid, it['thumb'])}")
        notes += join_playlist(yt, it, vid, cache)
        summary.append((it, vid, 'uploaded', notes + verify(yt, vid, b)))

    from zoneinfo import ZoneInfo
    print('\n' + '=' * 70)
    for it, vid, what, notes in summary:
        print(f"{what.upper() if what == 'uploaded' else what}: {it['body']['snippet']['title']}")
        if vid:
            url, studio = links(vid, it['short'])
            st = it['body']['status'] if (what != 'updated' or a.publish_at or a.privacy) else None
            print(f'  {url}   (Studio: {studio})')
            if st and st.get('publishAt'):
                t = dt.datetime.fromisoformat(st['publishAt'].replace('Z', '+00:00')).astimezone(ZoneInfo(a.tz))
                print(f'  scheduled {t:%a %d.%m %H:%M} {a.tz}')
            elif st and what != 'skipped (already uploaded)':
                print(f"  privacy: {st['privacyStatus']}")
        for n in notes:
            print(f'  {n}')
        todo = [t for t in it['meta'].get('studio_todo', []) if 'playlist' not in t.lower() or not it['playlist']]
        if vid and todo:
            print('  in Studio: ' + '; '.join(todo))
    print('UPLOAD DONE' if all(w in ('uploaded', 'updated') or w.startswith('skipped') for _, _, w, _ in summary)
          else 'UPLOAD INCOMPLETE')


if __name__ == '__main__':
    main()
