# Hosting

The rules on what may go online are in `CLAUDE.md`.

- [Without a server: the export](#without-a-server-the-export)
- [Without a server: Netlify](#without-a-server-netlify)
- [Your own server](#your-own-server)
- [The Site tab](#the-site-tab)
- [The server](#the-server)
- [Uploading](#uploading)
- [The video and its password](#the-video-and-its-password)
- [Films and voice](#films-and-voice)
- [Viewers' reports](#viewers-reports)
- [Link previews and crawlers](#link-previews-and-crawlers)
- [Data for AIs and apps](#data-for-ais-and-apps)
- [Backup](#backup)
- [Two machines](#two-machines)
- [The club](#the-club)

## Without a server: the export

"Exporter le site" (a card of the Site tab, an item of the review's menu; `ExportSite.tsx`, `/app/export`) zips the
public pages of the matches picked (none at first, "Tout sélectionner" ticking them all), with their list (`matches.export`, `outputs/export/site.zip`, downloaded named in
the page's language: `matchs.zip` with a `matchs/` folder, `matches` in English): as an upload builds them, without what needs the server (no video behind a password,
no "Signaler", no link previews) nor the gzip copies. Any static host serves it (shared hosting by FTP, GitHub Pages,
Netlify...), and its `index.html` opens from disk. Each export rebuilds the matches: 16 s for two, more the first time a
match's commentary voice is made. None is ticked at first (the owner's rule, 15 Nov); the download is offered while the matches ticked are those of the last zip.

## Without a server: Netlify

"Site gratuit Netlify", a card of the Site tab (first while no server is set, last once one is; `NetlifyCard.tsx`,
`/app/netlify`, `netlify.py`), puts the public pages on a free Netlify site of the user's account, with no server
and no token to paste:

- "Se connecter à Netlify" signs in through OAuth's ticket flow, as Netlify's own CLI does: the app asks for a ticket
  (`POST /oauth/tickets?client_id=…`), opens Netlify's consent page, and polls the ticket while the card shows it waiting;
  once the user agrees it takes the token (`…/exchange`) and creates the site, named after the club
  (`aspom-begles-volley-stats.netlify.app`, with four letters after it when that name is taken). The token, the site and
  what was deployed live in `outputs/netlify/` (gitignored, never synced or backed up: a new sign-in makes a new site).
  "Se déconnecter" forgets them here; the site stays on Netlify.
- The app's OAuth application: `CLIENT_ID` in `netlify.py`, public as the CLI's (the ticket flow has no secret).
  ponytail: empty until the owner registers it at app.netlify.com/applications (any redirect URI: the flow never uses
  it); the card is hidden meanwhile. `VOLLEYBALL_STATS_NETLIFY_CLIENT`, `_API` and `_APP` override the id and
  Netlify's addresses (a fake Netlify for checks).
- The matches ready (as the export's) each say "Pas en ligne", "En retard" (what changed in the tip, as with the server:
  `hosted.page_changes` against what the last deploy sent, `outputs/netlify/pages/`) or "À jour"; above them "Code des
  pages", as on the server's card (late when the site's code differs from the app's; ticked alone, the code alone).
  "Publier" (the newest late or new one ticked at first, else the code, "Tout publier") runs a job (`python -m volleyball_stats.netlify
  --outputs outputs [MATCH...]`): each match built as the export builds it (no video, no pictures, no "Signaler", the
  other pages given the new code) in `outputs/netlify/site/`, then the whole site deployed by its files' SHA1s, only
  those Netlify lacks sent (the bar counts their bytes), live once Netlify says ready. A video in the site stops it.
- Then the site's link to copy or open, and its QR code (`/app/netlify/qr`, OpenCV's encoder) to show at the club.
- The free plan (checked 26 Nov 2026: netlify.com/pricing, docs.netlify.com's credit-based plans): 300 credits a month,
  15 a production deploy, so about 20 publishes a month; bandwidth 20 credits a GB. Past them Netlify pauses every site
  of the account until the next month. The card warns from 15 deploys in 30 days. Each "Publier" is one deploy,
  whatever the number of matches: tick them together.
- ponytail: a match is never removed from the Netlify site (its folder stays until a new sign-in); a site deleted on
  Netlify's side fails the next deploy: sign out and in again.

## Your own server

The Site tab's "Serveur" card, for the uploads, the video's password, the viewers' reports and the backups, needs a Linux
server reachable by SSH with a key, as root (the backups go to
`/root/backups/volleyball-stats`, `backup.ROOT`; the video's password reloads nginx), and rsync there; here
rsync, else (native Windows) `transfer.py`, rsync's options, filters, listing and exit codes the app uses in the standard
library, the server's python3 (3.8 or later) its other side through ssh (`test_transfer.py` runs both on each case). Tested against nginx 1.24 (Ubuntu 24.04's) unprivileged, with [`nginx.conf`](nginx.conf): the video
refused without its key then opened with it (`matches.protected`, `key_command`, `opens`), a report logged, a gzip copy sent.

1. On the server, for a site at `https://stats.example.org/` in `/srv/volleyball/site/`:

   ```bash
   sudo apt install nginx rsync
   sudo mkdir -p /srv/volleyball/site /srv/volleyball/feedback /srv/volleyball/social
   sudo touch /srv/volleyball/video_key.conf          # the videos' password's key, written by the app
   sudo touch /srv/volleyball/social_tokens.conf      # the social networks' tokens, written by the app
   sudo chown www-data /srv/volleyball/feedback       # the viewers' reports, written by nginx
   sudo cp nginx.conf /etc/nginx/conf.d/volleyball.conf   # this repository's docs/nginx.conf, its names changed
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot --nginx -d stats.example.org          # HTTPS
   ```

2. On the machine running the app: `ssh-keygen -t ed25519 -f ~/.ssh/volleyball`, then
   `ssh-copy-id -i ~/.ssh/volleyball root@SERVER`.
3. In the Site tab's "Serveur" card: `root@SERVER`, `/srv/volleyball/site/`, `~/.ssh/volleyball`, `https://stats.example.org/`, then
   "Tester".

The app keeps `video_key.conf` and nginx `feedback/feedback.log` beside the site's folder (`matches.key_command`,
`feedback.fetch`); the pages send the reports to `feedback` under the public address (`matches.feedback_address`). Under a
path (`https://example.org/volleyball/`), name the site's folder after it (`/srv/www/volleyball/`, `root /srv/www;`) and put
the path before the config's locations and patterns, as the owner's server below. After writing the key, the app runs
`nginx -t -q && nginx -s reload`, inside a `volleyballstats` docker compose service when the folder above the site's one
composes it (the owner's). Left out of `nginx.conf`: the owner's crawler block (below) and Cloudflare (whose visitor's
address, `$http_cf_connecting_ip`, keys the limits there). Behind a proxy of your own (Cloudflare, Caddy, a load balancer),
the limits see the proxy's address, every visitor sharing one: give nginx the visitor's with `set_real_ip_from <the proxy's
addresses>;` and `real_ip_header X-Forwarded-For;` (Cloudflare: `CF-Connecting-IP`) in the `server` block.

The app never rewrites `nginx.conf`: a server set up from an older copy takes its new lines by hand (6 Dec: the limits for
all visitors together, `feedback_all` and `video_all`, against a sender with many addresses, and `X-Content-Type-Options`;
17 Dec: the social networks' endpoint, its maps and `location ~ ^/social/`, with `social/` and `social_tokens.conf`).

## The Site tab

The app's "Site" tab (on the list, `#site`, `server.py`, `SiteTab.tsx` in `app.js`, never hosted):

- sets the server (its "Votre serveur" card, linking to [setting one up](#your-own-server)): address, site folder, ssh key,
  public address, in `outputs/server.json`, written into every match's `publish.json` (a new match takes it from there,
  `matches.ensure_publish`); "Tester" checks it answers and holds the folder;
- lists the matches online, each "À jour" or "En retard" with its link, then those ready to go online, "Pas en ligne"
  (`server.listed`: their pipeline ended, their files there, a real match, not in the site folder). "En retard" once the page's data
  changed since its upload (`hosted.read_hosted`; the review's
  tip lists each cause on its line: "Joueurs" names only the named players whose card changed; the tracks without a name,
  kept with their team for the court's dots and renumbered by each run, count as "Positions des joueurs"). Above them
  "Code des pages", the code all the pages share ([below](#the-pages-code)): "En retard" when the app's page, list or 3D
  view differs from the one online, its tip naming which and the commits since; a match is late only for its own data,
  never for the code (the owner's rule, 7 Dec). Ticked alone it goes up alone (`matches --all outputs/matches --code`, seconds);
  any match's upload takes it too, so its box is ticked and locked while a match is;
- "Aperçu" opens the site as it would be once "Code des pages" is sent (`preview.py`, `/preview/` on the app, so on the
  local network too): the pages online from their mirror, with the code built here and their data as online, the videos and
  "Apprendre" included, no password asked. Made in `outputs/preview/` (43 MB, the videos and sounds read from the mirror)
  in 3 s as a page opens, again only once the code, the club or the mirror changed; the mirror is never written, and a viewer's
  report sent from it goes nowhere. After `npm run build`, reload it: no restart needed;
- runs, as jobs that outlive the server, "Mettre à jour" the matches ticked in the list, late or new ones only (an up-to-date
  one's box is off), at first the newest, "Tout sélectionner" ticking every late or new one ("Mettre à jour" when all are, "Mettre en ligne" if a new one is among them; while a backup, a check or a download runs, a line under the button says what it waits for: `matches --all outputs/matches [--only MATCH ...]`, recording each upload as the review does: each page as the upload began, a change made while it runs left late),
  "Mettre en ligne" once a new one is ticked: the review's first-upload choice asked first for those without one
  (`HostChoice`, `server.first_upload`: their `publish.json` written if missing), the video copies missing made in the job
  before the mirror (a "copies" stage per match, hours on a 4K match),
  "Sauvegarder maintenant" (`sync push --all`: every match changed here, then what sits beside them), "Vérifier"
  (`sync verify`) and "Tout récupérer" (`sync pull --all`: every match newer on the server or not here, `sync.due`; those
  changed here replaced once confirmed, their copy from here kept in `backup-sync-<time>/`; the page reloads after, for
  the list). Each has a bar, its stage (which match of how many) and the time left (`jobs.Stages`: each stage's last
  duration on this machine, `outputs/hosting_timings.json`, `outputs/backup_timings.json`);
- zips the site to put on any host ("Exporter le site", [above](#without-a-server-the-export));
- shows how the last copy and check went, switches the automatic backup and lists the copies on the server: its used and
  free room, each day's own size (its files no other copy shares, `find -links 1`: what removing it frees), a copy
  restored from or removed from there (never a match's newest, the one a pull brings), and how many copies the server
  keeps besides each match's newest (`settings.json`'s `keep`, 30 by default, the days a new count removes asked first).

## The server

- https://josselinbuils.dev/volleyball/ lists the matches, each at `/volleyball/DATE-TEAM-vs-TEAM/` (the first match at
  `/volleyball/2026-10-29-aspom-1-vs-aspom-2/`).
- The owner's server (`ssh root@SERVER -i ~/.ssh/KEY`; its address, key and folders in the owner's own notes, not here): a
  `volleyballstats` nginx service in the owner's `docker` repo, the site in `volleyball-stats/site`, the `/volleyball`
  route in `reverse-proxy/Caddyfile`. Every service restarts with the server.
- A monitor logs the CPU every minute, with a snapshot when busy.
- The build manager (`josselinbuils/build-manager`, on a push to the default branch of blog or portfolio) logs in and rebuilds that
  service with `docker compose`.
- The docker repo takes commits on master directly, the owner's choice: GitHub reports the push as bypassing its PR rule.
  A change of a mounted config from `git pull` needs `docker compose up -d --force-recreate --no-deps volleyballstats`:
  the running container keeps the old file.
- `matches.build` tells each match page, and its `video/` one, where the list is (`<meta name="list">`, `link_list`):
  "Tous les matchs" at its top goes back to it, in an export too.
- Caching: `matches.build` writes `.gz` copies nginx sends as they are (`gzip_static`). Cloudflare and browsers keep the
  hashed and `?v=` files for good (the root `assets/`, named by their content; the unhashed ones load with the build's
  hash, card pictures with their own), images a day; pages are checked each time; the video copy's files only in the
  viewer's browser (`private`).

## Uploading

- `outputs/hosted/` holds the hosted site: build each match into it without footage or pictures, list them (which names
  their folders), copy it over; nothing restarts.
- With `outputs/matches/MATCH/publish.json` (`site`, `url`, `light`, `small`, `club`, `upload` as
  `root@SERVER:…/site/`, `key`, `video`; a match's video copies, once made, in its
  `data/matches/MATCH/reencoded/`), the review's "Mettre en ligne" does all of it (`matches.host`, refusing to upload a
  video copy that opens without the password) and says when.
- The review writes an imported match's `publish.json` on opening (`matches.ensure_publish`: the hosting the Site tab's,
  else another match's, its club team from the club's teams, else the theme's name).
- The first "Mettre en ligne" asks: with the video, behind the videos' password (chosen there for the first one), or
  without it (`matches.choose`; to choose again, remove `video` from `publish.json`). Nothing is encoded before that choice: with the video, its copies
  are made then (`video_copies.py`), cut by the automatic zoom (below), then the players' films and the highlights not made
  yet (`film.build`; `matches.first_with_video`), in the review's upload as in the app's list ("Films du match N sur M").
- A change of the data a page is built from reaches the matches online only once rebuilt: the review's "Mettre à jour tous
  les matchs en ligne" (`matches --all outputs/matches`) rebuilds every match online and uploads them at once
  (`rsync --delay-updates`: the new files replace the old together), nothing if one cannot be rebuilt.
- A match built from the same inputs as its pages online only takes the page's code (`web.renew_code`: the template copied
  in, data.js's `v` renewed, 0.1 s against 18-28 s for the Haillan match; byte for byte its rebuild's, on 18 Nov). Its
  inputs are one digest in the hosted folder's `made.json` (`matches.made_from`, 1.5 s): the Python code, the match's
  folder (what hosting, syncing and opening the review write aside), the review's page data without its `v`, the video,
  court, copies, `publish.json` and the club's theme; files of 8 MB or more by their size and time to the second, all a
  pull keeps (the Mac's openrsync drops the nanoseconds). Online with the pages, the mirror brings it back with those another
  machine built. A change of the page alone (31 of the last 80 commits) or of another match no longer rebuilds them; a
  change of the Python code still rebuilds all.
- A match rebuilt computes its data once for both pages (`web.computed`, `build`'s `made`): on the Haillan match 8.7 s
  of 17.8 (warm cache), its photos 5.8 (the review's questions loaded, 5.2); `players.csv` from its cache
  (`tables`, [pipeline](pipeline.md)): 22.2 -> 16.6 s for both pages; the players' smoothed motion made once for both
  (`natural_motion`): 15.8 -> 14.1 s on the Haillan match.

### The pages' code

Every page online loads the same code, so uploading it takes the same time whatever the number of matches:

- `matches.share_code` moves each page's `assets/` (the page's script and sheet, Vite's hashed names) and its
  `scene3d.js` (copied as `assets/scene3d-HASH.js`, named in the page's `<meta name="scene3d">`) into the site's root
  `assets/`, the page's links pointing there. Pages built from the same code name the same files: each is sent once.
- Any upload (a match's "Mettre en ligne" in the review, the Site tab's) gives the app's code to every other page online of
  the same data format (`web.renew_code`, a fraction of a second each), so all the pages online run one code.
  `outputs/hosted/code.json` names it: each page's stamp, the commit and the data format.
- The data format (`web.FORMAT`, `"format"` in data.js): a page online reads data built before the code. A new field is
  optional, read with a fallback; a field gone or changed raises `FORMAT` (`web/src/lib/dataFormat.test.ts` fails until it
  is, from the data's types it keeps in `dataFormat.json`; `UPDATE_FORMAT=1 npx vitest run dataFormat` keeps the new
  ones). A page of another format keeps its own code until it is rebuilt.
- A file no page names any longer stays a week (`assets/retired.json`, its day), for a viewer whose page loaded before,
  then goes (`matches.retire_code`).
- Two machines: the mirror brings the server's `code.json` first; when it was put there by a newer commit than this
  machine's (`git merge-base --is-ancestor`), the upload stops: "Le code en ligne vient d'une app plus récente : mettez
  l'app à jour". A file of `assets/` online that this machine would remove without having retired it stops it too. Update
  the app on both machines before the first upload with shared code: an older one would remove the root `assets/`.

By hand:

```bash
uv run python -m volleyball_stats.web outputs/matches/2026-10-29-aspom-1-vs-aspom-2 --video data/matches/2026-10-29-aspom-1-vs-aspom-2/2026-10-29-aspom-1-vs-aspom-2.mp4 --court outputs/matches/2026-10-29-aspom-1-vs-aspom-2/court.json --footage none --club 1 --no-pictures --video-page video/ --feedback /volleyball/feedback --out outputs/hosted/MATCH
uv run python -m volleyball_stats.matches outputs/hosted --url https://josselinbuils.dev/volleyball/
rsync -rt --delete-after --delay-updates -e "ssh -i ~/.ssh/KEY" outputs/hosted/ root@SERVER:/PATH/volleyball-stats/site/
```

## The video and its password

- A match's video goes in its `video/` folder (`--out outputs/hosted/MATCH/video --footage full --copy-video --club both
  --pictures`); the public build links to it with `--video-page video/`, whose dialog asks the password.
- `--light-video`: a lighter H.264 copy on the same timeline (`ffmpeg -i VIDEO -vf scale=-2:1440:flags=lanczos,fps=50
  -c:v libx264 -preset slow -crf 26 -maxrate 8M -bufsize 16M -g 100 -c:a aac -b:a 96k -movflags +faststart`).
- No AV1 copy since 11 Dec (the owner's call; `--av1-video` until then, `-c:v libsvtav1 -preset 6 -crf 40`, played first
  where the browser could). SVT-AV1 halves the H.264 copy (the tables below), but the PC makes the copies on its graphics
  card, whose AV1 was 13% smaller than its H.264 for 1 VMAF point more (6.98 GB against 8.07 on the six matches online):
  40% of what was hosted for that. SVT-AV1 on the PC's processor: not measured, 1 to 2 hours a match at 50 frames a
  second by the three copies it made at 12.5 frames a second (14 Nov). A match made before lists its AV1 copy until its
  next upload (`video_copies.FORMER`, `matches.drop_former`): it then goes from `reencoded/` and from the server.
- The H.264 and AV1 copies at 1440p (14 Nov), for the automatic zoom, which then enlarged the picture 1.4x (median, up to 1.9x on the two
  matches). VMAF on 18 s of a rally of the Avia match against the 4K source, shown at 1920x1080, the copy enlarged to 4K
  then cropped as the browser does:

  | Copy | kb/s | Whole | Zoom 1.37x | Zoom 1.8x |
  |---|---|---|---|---|
  | AV1 1080p CRF 40 (before) | 999 | 89.9 | 85.8 | 78.6 |
  | AV1 1440p CRF 40 | 1554 | 92.0 | 89.6 | 84.9 |
  | AV1 1440p CRF 38 | 1831 | 92.4 | 90.2 | 85.7 |
  | AV1 1080p CRF 34 | 1593 | 91.3 | 87.5 | 81.1 |
  | AV1 2160p CRF 40 | 3137 | 93.5 | 92.3 | 90.0 |
  | H.264 1080p CRF 28 (before) | 1800 | 87.4 | 82.1 | 73.5 |
  | H.264 1080p CRF 24 | 4409 | 91.3 | 86.8 | 79.7 |
  | H.264 1440p CRF 28 | 3313 | 90.3 | 86.8 | 80.9 |
  | HEVC 1440p CRF 28 | 2102 | 90.1 | 86.7 | 80.8 |
  | H.264 720p CRF 28 (small) | 743 | 79.7 | 71.0 | 57.4 |

  Pixels beat bits: at the same size, 1440p CRF 40 beats 1080p CRF 34. About 3.7 GB a match instead of 2.3, the AV1
  copy about +45% to encode. ponytail: an HEVC copy would give the devices that play it the H.264 one's quality at -37%.
  A copy made at another height is made again on the match's next upload with its video (`video_copies.current`),
  the former one removed from `reencoded/`; updating every match makes them first, as each match's upload does.
- `--small-video`: a 720p H.264 one (same with `scale=1280:720`, -56% against 1080p, -78% against 1440p) the page plays while its player is
  small; the 1440p copy in full screen or over 1600 screen pixels wide (always for copies the page zooms, made before 16
  Nov), the video carrying on where it stood; or the one the viewer picks ("Qualité", match-page.md). A 1440p copy the
  device cannot play gives way to the 720p one.
- Shorter than the match (16 Nov, the owner's calls; `timeline.py`): the rallies at their speed, the breaks within a set
  twice as fast (but 1 s after the rally and before the next serve, the sound sped up by ffmpeg's `atempo`, its pitch
  kept), the long pauses cut with a 0.3 s fade through black, picture and sound (timeouts, between sets, any break over
  45 s, before the first rally and after the last; 2 s kept either side), and each close call played at its speed to its
  bounce, held 2 s while the camera closes in 5x on the ball, silent (until 10 Dec slowed to half speed over its last
  0.6 s: the owner found the attack lost its pace). The bounce (`timeline.bounce_at`): where the ball's fall and rise meet
  around its lowest place in the picture within 0.3 s of the landing touch, on ball.csv's every frame
  (`matches.landing_ball`): the camera often misses the ball on the floor, and the page's ball, one place in four, held it
  up to 3 frames above the floor (10 Dec, Gradignan: 2 of 5 calls; copies made before are stale). On the three
  matches 67, 85 and 91 minutes play in 40, 47 and 52 (29 Oct made so on the PC: 39 min, 2.4 GB for the three copies). The
  close call's card lands as the bounce is held. The copies are made along that map
  (`copies_made.json` keeps it with the camera); the hosted page's data is retimed by it (`timeline.retimed`: rallies,
  touches, timeouts, calls, ball, positions; each rally keeps its own times in `real` and the match its `length` for the
  stats), and the commentary is placed on that time, no line over a cut. The review keeps the source's time.
- Cut by the automatic zoom (16 Nov, the owner's call; `video_copies.make`): each frame of the copies is cut from the 4K
  source where the zoom looks then (`framing.camera`, every 0.1 s, close calls' bounces included, the same in video.js for the page to draw by), so a zoomed
  moment keeps the source's pixels instead of the page enlarging a 1440p copy. ffmpeg decodes the source (on the GPU when it
  can) into raw frames, OpenCV cuts each one at sub-pixel precision (`warpAffine`, bicubic), ffmpeg encodes the copies
  from them with the source's sound. The camera they were cut by is kept beside them in `copies_made.json`
  (with the time map, the 1440p copy's name and size; in `outputs/matches/MATCH/` for copies made before 6 Dec, which goes
  to the other machine: an upload refuses copies whose record is another's, `made_otherwise`): the hosted page draws by it (`match.zoomed`), even once the review's zoom has
  changed, until they are made again once the rallies moved (`timeline.moved`, review.md). VMAF of the 1440p H.264 copy (NVENC CQ 33) on 20 s of the Avia
  match, against the 4K source cut the same way (lanczos), each shown as the browser does (bilinear):

  | 20 s of the Avia match | Screen | Before: 1440p zoomed by the page | Cut from the 4K | Cut, CQ 35 (same size as before) |
  |---|---|---|---|---|
  | 412-432 s, zoom 1.9x on average | 1920x1080 | 76.9 (7.9 MB) | 88.7 (10.4 MB) | 86.3 (8.0 MB) |
  | 412-432 s | 2560x1440 | 69.8 | 88.8 | |
  | 90-110 s, half of it the whole picture | 1920x1080 | 86.0 (7.0 MB) | 87.8 (8.4 MB) | |
  | 2417-2437 s, the whole picture | 1920x1080 | 86.2 (8.0 MB) | 86.8 (7.8 MB) | |

  Bicubic kept: bilinear 2.6 points lower (90-110 s), the pixel area's average 2.4 lower on the whole picture, Lanczos as
  good and twice slower. A zoomed moment costs more bits (+32% at the same CQ, the picture more detailed): the CQ kept, the
  quality taken. The three copies from 20 s of 4K on the RTX 5080: 12.4 s, against 5.0 for the former ones all on the GPU
  (about 37 minutes a match of an hour): the 4K frames go through the CPU. Rejected: ffmpeg's `crop` changed every frame
  (`sendcmd`): stuck on the size change, and whole pixels only. ponytail: a thread reading the next frame while one is cut
  and encoded.
- The camera's frames a second, 50 at most (`video_copies.fps`; 11 Dec, the owner's calls; 25 before, every other frame
  of the owner's camera), a keyframe every 2 s still (`-g 100` at 50). The matches made before keep their copies at 25:
  only a new match's are at its camera's rate. ponytail: a camera over 50 loses frames unevenly (one in six at 60).
  Measured on the RTX 5080 at the same CQs (10 Dec; two stretches of
  3 minutes and the whole Gradignan match; VMAF against the frames sent to the encoder, so above the other tables'):

  | Copy on the RTX 5080 | 25: Mb/s | 50: Mb/s | Size | VMAF, mean |
  |---|---|---|---|---|
  | H.264 1440p | 3.39 | 5.29 | +56% | -0.6 to -0.8 |
  | AV1 1440p (made until 11 Dec) | 2.94 | 4.64 | +58% | -0.6 to -0.8 |
  | H.264 720p | 1.07 | 1.56 | +46% | 0.0 |

  Without their AV1 copy, the six matches online go from 17.4 to 10.4 GB at 25; a match of 47.5 minutes at 50 from 2.90
  to about 2.7 (by the measure's ratios); the three copies at 50 took 47-58 s a minute of copy against 32-43 at 25. The 1440p copy
  goes to level 5.1 (5.0 before), the 720p one to 3.2: a device refusing the first plays the second. Rejected: 50 at the
  former size (CQ 36.4 / 44.9 / 37.5), VMAF 2.8 to 6 lower. On the M4 Pro's x264 (11 Dec; 60 s of the Avia match, copy
  530-590 s, same harness), CRF 28 kept at 50 loses 2.5 to 3.5 points (x264 lowers each picture's quality as the rate
  rises): CRF 26 holds them.

  | Copy on the M4 Pro | MB | VMAF, mean | 5% lowest |
  |---|---|---|---|
  | 1440p at 25, CRF 28 (before) | 30.6 | 89.4 | 83.8 |
  | 1440p at 50, CRF 28 | 33.1 | 86.9 | 81.7 |
  | 1440p at 50, CRF 26 | 46.5 | 89.2 | 85.6 |
  | 1440p at 50, CRF 25 | 55.4 | 90.2 | 86.2 |
  | 720p at 25, CRF 28 (before) | 9.3 | 76.6 | 68.0 |
  | 720p at 50, CRF 28 | 9.8 | 73.1 | 68.3 |
  | 720p at 50, CRF 26 | 12.9 | 76.5 | 72.3 |
  | 720p at 50, CRF 25 | 15.1 | 78.1 | 74.0 |

  There the two copies at 50 take 194 s a minute of copy against 233 for the three at 25, for 59.4 MB against 55.8
  (SVT-AV1's copy 15.8 of them); the 1440p one 6.1 Mb/s on that stretch, 8.9 at most over a second. Not tried: phones and
  TVs playing them, the two copies alone made on the PC.
- Before 16 Nov, on an NVIDIA GPU the frames stayed there (`video_copies.ON_GPU`, `decode.scale_cuda`, `decode.nvenc`; 14 Nov): decoded,
  resized by `scale_cuda` (lanczos) and encoded by NVENC (`-preset p4 -tune hq -rc vbr -b:v 0`, H.264 at `-cq 33` for 1440p
  and `-cq 34` for 720p, AV1 at `-cq 40`), else as above, each copy on NVENC when it can there. Same harness:

  | Copy on the RTX 5080 | kb/s | Whole | Zoom 1.37x | Zoom 1.8x |
  |---|---|---|---|---|
  | AV1 1440p CQ 40, resized on the CPU | 2778 | 92.1 | 89.6 | 85.1 |
  | AV1 1440p CQ 40, all on the GPU | 2837 | 91.6 | 87.8 | 84.9 |
  | AV1 1440p CQ 38, all on the GPU | 3534 | 92.4 | 88.8 | 86.2 |
  | H.264 1440p CQ 33, resized on the CPU | 3041 | 90.9 | 88.2 | 83.3 |
  | H.264 1440p CQ 33, all on the GPU | 3013 | 90.3 | 86.2 | 82.8 |
  | H.264 720p CQ 34, all on the GPU | 729 | 79.2 | 70.0 | 58.3 |

  The three copies from 20 s of 4K: 5.0 s all on the GPU, 11-12 s resized on the CPU (one ffmpeg thread fetches the 4K
  frames, resizes and feeds both encoders in turn: ffmpeg 8.1's threads 8% faster, three ffmpeg runs 15%), about 40 s on
  the CPU alone (x264, SVT-AV1). All on the GPU, ffmpeg 6.1 and 8.1 alike (5.7 s at p5), three runs no faster. NVENC's
  presets: p7 with two passes 9.5 s, p7 6.8, p6 6.2, p5 5.6, p4 4.8, the same scores at p4, p5 and p7 (AV1 91.6-91.7 /
  87.8 / 84.9). `scale_cuda`'s lanczos is a little softer on the way down (no shift; its bicubic worse: 88.8 / 84.8 / 78.5).
  Rejected: NVENC's spatial and temporal AQ with a lookahead (VMAF 0.4-1.3 lower at the same CQ, larger).
- The films and highlights too (`film.encoding`): `h264_nvenc` at `-cq 38`, VMAF 83.9 at 0.90 Mb/s against x264 medium CRF
  29's 83.3 at 0.99 (720x1280), 85.3 at 1.49 against 84.5 at 1.64 (1920x1080), on 10 s of the Avia match; x264 took two
  cores from the drawing. Their source decoded on the GPU (`ball_path.decoder`, through yuv420p: the CPU's pixels): read 1.6x
  faster, three films at once 125 s against 133 (the drawing, on the CPU, takes the rest).
- A keyframe every 2 s keeps the jumps between clips from freezing: at 25 frames a second (`-g 50`), 21 frames to decode
  a jump instead of 131 with `-g 250`, for +30% size in H.264, +60% in AV1.
- An upload skips a copy not made again since the last one (rsync: same size and time; `web.linked` links the same file).
- One password for every match's video, 10 characters at least (`matches.PASSWORD_MIN`, `VIDEO_MIN`): a shared link carries
  its unsalted SHA-256, which a short one gives away offline (one set shorter before 6 Dec still works). The service's nginx serves a `/volleyball/FOLDER/video/` file only with the
  cookie `video_key`, the SHA-256 of `volleyball:` and the password, in `volleyball-stats/video_key.conf` as one line
  `"~^[^:/]+:<sha256>$" 1;` for any folder (mounted in the container: written in place, then `nginx -s reload`, as
  `matches.install_key` does). Otherwise it redirects to the page with `?video=denied`, wrong keys limited to 10 a minute,
  `Cache-Control: private, no-store` so Cloudflare keeps nothing. Check that a `curl` without it gets 302 before uploading
  a video. The browser keeps the cookie a year on the site's folder: one entry opens every match.
- With the cookie, the page without the video goes on to `video/` before showing anything: its `<html>` names it
  (`data-video-page`, `web.write_data`), a script in its head leaves at once (not after `?video=denied`, nor with a
  shared link's `#key=`, which the page keeps first).
- The Site tab's "Mot de passe des vidéos" shows and changes it (`matches.set_password`, not while an upload runs): the
  server's key at once, then the app checks the new one opens each video online. The app keeps it in
  `outputs/video_password.json` (owner's rights only, `files.write_secret`; in the backups' shared files, so either
  machine uploads a video; never in a hosted folder). On the local network too once "Réseau local" opens it (the
  owner's, 19 Nov), as a first upload with the video.
- Its "Liens sans mot de passe" copy the list's or a match's address with `#key=<sha256>`: the page (`lib/videoPassword.ts`,
  `linkedKey`) takes it out of the address and keeps the cookie, so the video opens without typing the password. The key
  stays in the fragment, never sent to the server nor in a Referer. A changed password stops these links.
- Until 19 Nov each match had its own password, sealed by a master password, in `MATCH/video_password.json`: the first
  password set removes them, with `videoKey` in `publish.json`, and rewrites the server's list; a page drops a match's
  own former cookie on arrival.

## Films and voice

- The players' films ("Le match de NAME", "Mon match en vidéo" on the page) and the match's highlights ("Highlights"
  everywhere, `highlights.mp4`) (`film.py`, real footage): the review's "Créer N films de joueurs" and "Créer
  les highlights" each make those of their kind whose `plan` changed, never an apply; a player's card in "Noms" makes
  their film alone when it is out of date (a rename, `/film`). A match's first upload with the video makes those missing.
  `uv run python -m volleyball_stats.film outputs/matches/MATCH --video VIDEO --court COURT [--names A,B] [--lang en]` does the same.
- A video of any size and rate (10 Dec; 4K at 50 frames a second was assumed): the films work on a picture 2160 tall,
  the video's frames, its first pass's detections and its calibration brought to it (`ball_path.use_video`, `SCALE`), at
  the rate the video's stream names (`ball_path.rate`: 50 for the Osmo, whose films stay frame for frame what they
  were), the frame counts and moves per frame tuned at 50 scaled to it (`at_rate`, `per_frame`).
- Their words in the language the app shows when they are made (the owner, 10 Dec; no question asked): the page sends it
  with the requests that may make films (`lang`: `lib/review.ts` `FILMING`, the Site tab's upload; `app.language`,
  `matches --lang`), `film.locale` reads the page's own texts (`film`, `overlay`, `actions` in `web/src/locales/`). A
  film made keeps its language until made again; the voice speaks French only (`voice.py`), so a film in another
  language has none.
- "Arrêter" beside the review's bar stops a films step (`/stop`, `STOPPABLE`; `jobs.follow` ends its children): the
  films made are kept, the page is built with them, and an upload ends there. A film that fails stops nothing: the others
  are made, the upload goes on with them, and the review says so with ffmpeg's own last words (`filmsError`;
  `jobs.Failed`, `film.ffmpeg`), never its command; in an upload of every match it is a line of the job's log. A film
  made under a former file name stays shown until made again.
- On the page (`components/Film.tsx`): the film opens under its button at the phone's width (upright, at most 80% of
  the screen's height; the highlights 16/9), "Fermer" closes it, "Enregistrer" hands it to the phone's share sheet, else
  downloads it, as `NAME-MATCH.mp4` (`helpers/saveFile.ts`).
  A clip whose point ends on a close call (`film.line_call`, the page's rule) is followed by its bounce again at 0.3 times
  the speed (3.3 s), still and pushing in on it, with the page's "Dedans" / "Dehors" card (`Maker.call_card`).
- Only behind the page's password (the owner's rule): `web.copy_films` puts them only beside a page with the video, and
  `matches.host` refuses to upload a video outside a `video/` folder or a film that opens without the password.
  The club's teams and their players' pictures (`teams/video/`, the list's Équipes tab, docs/match-page.md) are behind it too.
- Files in `outputs/matches/MATCH/films/`, in the backup (a pull brings them; the tracking they stand on is stamped by its
  files' sizes and times to the second, `film.tracking_stamp`, so a pulled match's films stay made); a film of a name no longer on the page (a
  renamed player's) is deleted at the next page build (`web.copy_films`).
- The commentary's voice: each upload first makes the missing audio in `outputs/matches/MATCH/voice/`
  (`matches.make_voice`), the build takes it (a line no longer true of the match is left out).

## Viewers' reports

- Hosted pages are built with `--feedback` at `feedback` under the public address (`matches.feedback_address`:
  `/volleyball/feedback` here): one tap on "Signaler" reports the moment, "Préciser" then
  adds what is wrong and a comment to the same report (its `id`). Between two rallies it is about the one ending up to 8 s
  before, else the one starting up to 3 s after (`rallyReported`, as the review files it), named with the moment's time.
- The service's nginx logs each POST (2 KB, 5 a minute per visitor) to `volleyball-stats/feedback/feedback.log`.
- The app fetches it every 10 minutes while it runs (`feedback.watch`, in the list's and a match's server: a restart on
  another match waits out the 10 minutes), the review's "Charger les signalements" at once (`feedback.fetch_all`, every
  hosting the matches' publish.json name): each copied to `outputs/feedback/feedback-DATE.log` (the review reads every
  `outputs/feedback/*.log`, the last fetch's time in `fetched.json`), then emptied online. A match's reports no answer
  handled yet (`review_questions.reports_left`, app.py's `/app/reports`, read every minute) show on its card in the list
  and in the review: the other matches' counted beside "Tous les matchs" (the list shows whose; a block above every
  tab before 10 Dec), the open one's come since it loaded in a notice with "Afficher",
  and those come while a page is open in a system notification (allowed at the first click on the page); `uv run python -m volleyball_stats.feedback LOG` lists a
  log's reports.
- Test the report endpoint without writing to that log (it holds viewers' reports): a GET writes an empty line too, which
  `feedback.read` skips.

## Link previews and crawlers

- The list installs on a phone's home screen (`matches.installable`, at every build): a `manifest.webmanifest`
  (the club's name, the list as its start, `standalone`), the pages' icon on white in 192 and 512 px (the favicon's
  colours, `web.icon_colours`), their tags in `index.html`. Chrome and Edge then offer it: the list shows "Installer"
  beside its title in place of the browser's own banner (`InstallButton`, only while the browser offers); Safari
  installs from its share menu ("Sur l'écran d'accueil"). Opened from the icon, the list and its matches fill the
  screen without the browser's bars. Checked in Chrome on a computer (manifest read, installable), not on a phone.
- `matches.build` with a `url` tags the list and each match page (`og:*`) with a `preview.png` drawn there from teams,
  colours, score and date: never footage or a player.
- The service's nginx answers 403 to the user agents of its `$blocked_bot` list (search engines, AI scrapers, SEO tools;
  link previews stay) and sends `X-Robots-Tag: noindex` on all; the pages carry the same meta tag. A bot lying about its
  name gets through; the domain's `robots.txt` has no rule, Cloudflare's bot settings are the owner's. `/volleyball/social/`
  is left out of that block (`$blocked_bot` maps the URI and `$blocked_bot_agent`): an AI reads it with a token.

## Data for AIs and apps

The Site tab's "Données pour IA et applis" (`SocialCard.tsx`, `social.py`, docs/social.md), shown once a server with a public address
is saved: an endpoint where the owner's AI reads, for each match online whose review is applied, a picture (`post.jpg`,
`poster.py`) and its facts (`post.json`), and their list (`feed.json`). The AI writes the captions and posts; the app does
neither.

- On, the app puts the posts in `social/` beside the site's folder (rsync `--delete`, `social.upload`): at each upload. Off, every token is refused at once and kept
  for a turn back on. A failed push shows in the card with "Réessayer".
- A link per reader: a name, 7, 30 or 90 days or a year. The link (`<site>/social/<id>/<expires>/<signature>/feed.json`) is shown
  once: its key is only in `social_tokens.conf` on the server, the tokens' one record, so both machines see the same
  ones. nginx checks the signature (`secure_link`, the md5 of the expiry, the id and the key) and the expiry: 404 for an
  unknown or wrong one (10 a minute per visitor), 410 once expired. The JSON files' links name the token asked with
  (`sub_filter`). Each use is logged in `feedback/social.log` (the card's "utilisé le"); the tokens stay out of the access
  log, and `Cache-Control: private, no-store` keeps Cloudflare from keeping anything.
- No player is named: the facts are the match's and our team's (the owner, 17 Dec).


## Backup

`backup.py`, `sync.py`. Tested end to end against local folders (`tests/test_backup_flow.py`).

- With "Sauvegarde automatique" on, every 10 minutes a match changed here since it was last sent or brought
  (`sync.changed`: a file of the owner's work, not the review's time log, the viewers' reports nor what the app makes
  again from the rest, `backup.QUIET` and `DERIVED`: the pictures' scores, the numbers read on them, the looks guessed.
  Made again under a new code, they turned an opened match into a "changed on both sides" choice, Avia on 9 Dec) is sent, and what sits beside the matches (courts and their clicks, roster, lens, the club, the viewers'
  reports, the videos' password, the models trained on the reviewed matches: `learned/`, 660 MB; the ones a training replaced stay on their machine, `learned_previous/`) is kept in step with the server
  (`sync.keep_shared`). From the list it is the Site tab's job (`app.start_backup`, marked `auto`): the tab shows
  "Sauvegarde automatique" and its bar from the tasks, asked every 2 s while it is open (a run with nothing to send ends
  in 6 s), the tasks' pill leaves it out. Neither it nor "Sauvegarder maintenant" starts while the other runs (the
  button, clicked before the tab saw it, joins it); a match's review skips its own while that job runs. The review's
  "Sauvegarder sur le serveur" and the Site tab's "Sauvegarder maintenant" (`sync push --all`) do it at once; `uv run python -m volleyball_stats.backup outputs/matches/MATCH` goes through
  `sync.push` too.
- The choice is each machine's own (`outputs/backup.json`), on by default once a server is set.
- Copies go to `/root/backups/volleyball-stats/COPY/` on the server (outside the website, root only), one per hour
  something changed (`2026-11-10T15`; the daily ones before have no hour). Each starts as the one before, hard-linked
  (`backup_remote.py`), so it holds every match while only what changed goes up; files go in place together at the end
  (`--delay-updates`).
- A match's files replace the copy's; what sits beside the matches is merged, each file the newest of both machines and
  none removed (`--update`), the reports line by line, the roster match by match. A change there alone moves no match's
  version.
- Kept: the last 30 copies (the tab's count) and each match's newest. A copy, or an upload, measures what it sends first
  (an rsync dry run, `backup.sent_bytes`) and goes only if 1 GB stays free after it (`backup.MARGIN_GB`, `room`): the
  server also runs the owner's websites. A fixed 5 GB floor (1 Nov) stopped the hourly copies of 0.01-0.1 GB on 15 Nov,
  once an upload's video copies (5 GB a match) had taken the room.
- Each machine notes how its last copy and check went in `outputs/backup_state.json`; the list warns when copies are off,
  failing, a day behind a change, or differ. Weekly (and the tab's "Vérifier"), `sync verify` compares every match
  unchanged here with its copy byte by byte.
- The tab restores a match or what sits beside the matches from any copy (`server.restore`, this machine's set aside
  first, the restored one then sent as the newest), but the videos' password: the server opens to the one in use.
- The source video is not in it (42 GB, 18 GB free there): the owner keeps a copy elsewhere.

## Two machines

The Mac and the PC (`sync.py`): the backup is also how a match goes from one to the other, and any machine works on any
match (the owner's rule, 8 Nov: no machine holds one).

- The server keeps each match's version (`claims/MATCH.json` beside the copies, under `flock`: the version, which machine
  sent the last copy and when, and the one sending a copy now); a copy goes only from the server's version (`.sync.json` in
  the match's folder, never copied, says which this machine started from).
- Opening a match, once the machine keeps its matches there (`sync.active`: automatic copies on, a server set in the
  Site tab, or a match pushed or pulled; otherwise the review reaches the server only when asked), the review first
  brings the server's newer copy when nothing changed here (`sync.check`, 15 s at most).
- Changed on both sides (at opening, or a copy refused later), it asks which to keep, "Modifié ici et sur MACHINE": a
  card a copy, "Ici" and the machine's, each with the day and time it last changed (this machine's time: the server's
  clock is UTC) and what it holds of the review that the other lacks (the owner's call, 10 Dec: the time alone did not
  tell which to keep): the rallies checked when the counts differ, the answers and corrections ("N modifications en
  plus", but the entries an apply adds by itself) and the names (`review_answers.compared`, on the answers and names
  read from the server's copy, `sync.copy_texts`, 15 s at most; nothing said when it cannot be read). The copy that
  alone holds more is the one put forward. "Garder" under the machine's pulls it (this machine's changes kept in
  `backup-sync-<time>/`), under "Ici" sends this one, the server's
  set aside first in `aside/<time>-v<version>/` beside the dated copies (hard links), kept 30 days (`backup.ASIDE_DAYS`,
  removed by the next backup after). A backup (`sync push --all`) skips such a match without failing: the Site tab lists it, "Choisir
  la version" opening it (`sync.CONFLICT` lines in the job's log, `app.conflicts`), until it is kept or brought.
- The Site tab saved rewrites a match's `publish.json` only when it changes (`matches.update_publish`): rewritten the
  same on 21 Nov, every match looked changed here and two waited on a choice against the PC's newer copies.
- A push stopped once the server moved its version on, before this machine noted it (the review stopped or restarted
  mid-copy, 15 Nov: the PC then "changed on both sides" against itself): a `sending` mark left in `.sync.json` before
  the commit lets the next check or push take the server's version as this machine's own (`sync.settle`).
- A pull cut off (wifi, the app closed) may leave the folder part old, part new: a `pulling` mark in `.sync.json`, written
  before the copy, makes the next check or push bring it again, what the folder holds set aside, and the match never reads
  as changed here, so "Garder" under "Ici" can never send it over the server's. Until then the match does not open. Its
  files go in place together at the end (`--delay-updates`): cut off before, nothing was replaced, the mark goes and the
  match opens as it was (`sync.cut_off`), what is corrected then a change like any other.
- "Tout récupérer" closes the review of a match it brings (`Server.let_go`): it would go on with what it read before.
- One process of a machine sends or brings a match at a time, the others waiting (`sync.alone`: a lock in
  `outputs/.sync_locks/`, freed by the system when its process stops); the server tells machines apart, not processes. On
  21 Nov the review's timer and the Site tab's "Sauvegarder maintenant" sent the same matches together: one refused as
  "newer on the server, from" the PC itself, the others cut off. A push for every match skips one the other just sent.
- A copy of a match folder (a test's, one duplicated by hand) never reaches the server: `.sync.json` names the folder it
  was written for, and while that folder still holds it the copy neither sends, checks nor brings (`sync.own`). On 19 Nov a
  test review on a copy sent itself as the PC's newest, and the PC then "changed on both sides" against itself. A folder
  moved takes the state.
- The list of matches offers those only on the server ("À télécharger"), asked once the page shows
  (`/matches/remote.json`: the ssh round trip takes a second). The matches here too come after the page
  (`/matches/listed.json`, `AppList`, a loader meanwhile): reading them may take minutes when their videos' frame times are
  not kept yet (`decode.TIMES`; in `/tmp` until 12 Dec, emptied at each WSL start: the page stayed blank 1 min 30).
- A pull also brings the courts, lens, club and sponsors this machine lacks, and the roster is joined, each match's names
  from this machine where its copy is not behind the server's.
- By hand: `uv run python -m volleyball_stats.sync list | pull NAME... | pull --all | push outputs/matches/MATCH` (`pull --all`
  is "Tout récupérer"); a machine
  with no match yet first sets the server in the Site tab (the key copied there).
- The videos never go through the server: they are copied by hand between the machines.

Uploads with two machines: never an older version online.

- A match whose server copy is newer than this machine's is left as it is online (`sync.behind`: "Mettre à jour" refuses
  it, the update of every match skips it; on 8 Nov the PC's put the first match's older copy online).
- The site folder is first made what the server holds (`matches.mirror`, the video copies aside), so the pages the other
  machine put online stay; the upload sends only the video copies of the matches built again (not those renewed), and refuses if its dry run would
  delete another match's page.
- The mirror brings the films too: a match with no `films/` folder here (made on the other machine, not pulled since)
  takes those online, names from the page (`matches.adopt_films`), so its rebuild keeps them; an upload that would still
  delete them refuses (the upload of 8 Nov from the PC took them offline).

## The club

The club, sponsors and teams included, is the app's "Club" dialog (`club_settings.py`), in `outputs/club/`: off GitHub,
each machine its own, a pull bringing it to a machine that has none. The hosted pages' build reads it from this machine.
