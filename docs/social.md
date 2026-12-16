# Sharing on social networks

Match clips posted on Facebook, Instagram and TikTok with every face blurred but those of the club's players who agreed
(GDPR), with no one checking them once made. Agreed with the owner on 16 Dec; this file holds the plan, its order and where
it stands.

## Decided

- Only the shared copies are blurred: the pages and films behind the password stay as they are. A shared copy is its own file.
- Blurred by default: opponents, referee, bench, public, any player the tracking is unsure of; never a club player whose
  "D'accord pour les réseaux sociaux" is on. Opponents have no such switch.
- The consent is the person's, not a match's: one switch per player in the app's "Équipes" (a player of two of the club's
  teams is one person), the dates it was turned on and off kept (the club must be able to show when it was given), with their
  Instagram and TikTok handles beside it. Turned off, their shared clips leave the outbox and their posts are deleted.
- The head is blurred, not the body: the whole head with a margin, hair included, pixelated then softly blurred (not undone
  by sharpening). Taken from the person's box (tracked, or a person detector), refined by pose keypoints: as reliable as the
  person's detection. A blurred face lowers how identifiable someone is, it does not remove it (number, club, date): the
  consent stays the clean answer, the blur covers the people who cannot be asked.
- No one checks a clip: it goes out only when every check passes (below), else the app holds it and says why.
- Shared copies are made from the films already made: `film.py` keeps a map of each film frame (the video frame shown, its
  crop and zoom, the opaque overlays); one pass over the 720x1280 film blurs, checks and encodes. The heads are found on
  the 4K frame around the film frame's view, not on the film frame (benchmarks/faces: 24% of the heads missed on the film
  frame, 5.5% so), so the pass reads the video at the frames the map names: about 0.1 s a film frame on the 5080, 1.5 min
  for a 20 s clip at 50 fps, less if heads found every other frame hold (to measure); the Mac unmeasured. +120 MB a
  match at most; a consent changed costs the blur and the encoding only, the heads kept.
- A consent changed marks the shared clips it touches (those where that player's head is) as out of date, only those: the
  app lists them with a button to make each again, and one for them all (the owner, 16 Dec). Turned off, they leave the
  outbox at once all the same.
- A club reel per match (a derby of two club teams included): 30-60 s of our team's best points, framed on our half, with
  the commentary voice; a player who did not agree is never named, on screen or aloud.
- An outbox (the AI endpoint): on our own server only (Netlify and the export cannot check a token), behind time-limited
  tokens. Its own section in the Site tab, "Réseaux sociaux": on/off (off refuses every token), the tokens (a name, 7, 30 or
  90 days, the link shown once, expiry, last use, revoke), the accounts connected, the clips held and why, how many players
  agreed.
- Posting: Facebook Page and Instagram Reels fully automatic through a Meta app the owner owns (no review for accounts they
  manage; Instagram needs a professional account); TikTok only to the club's drafts (posting public needs TikTok's audit).
  A button per clip and per platform, and an optional "Publier automatiquement" per platform. Only in the local app.

## Checks before a clip goes out

1. `benchmarks/faces/`: heads labelled by hand (near, far, from behind, bench, public) on frames of several matches; the
   automatic mode stays off until it misses no head.
2. Per clip: every person detected on every frame has their head blurred unless a consented player; a second face detector
   run on the finished clip finds no face outside them; its caption, `clip.json` and voice name only consented players.
3. Only matches whose review is applied (the caption's facts must be right).

## Steps

1. Consent: the switch, its dates and the handles in "Équipes" (`roster.py`, `PlayerDialog.tsx`).
2. `faces.py` (the heads of a film's frames, who is blurred) and `benchmarks/faces/`.
   Before going on, the owner judges blurred films beside the same films unblurred (16 Dec): a blur that makes them look
   dirty stops the plan here, or changes it. Verdict (16 Dec): the heads blurred look very dirty on a player's film; the
   highlights may keep them. A player's film tries a lens's bokeh instead: only its player sharp, everything else out of
   focus (samples waiting on the owner).
3. Shared copies of the films and highlights: `film.py`'s map, the blur pass, the checks, the clips held in the app, the
   clips a consent changed made again by hand.
4. The outbox: per clip `clip.mp4`, `clip.json` (the facts in words, consented names and handles, the caption rules), key
   frames; `feed.json` (newest first, the withdrawn ones listed). Read through nginx's `secure_link` (signature and expiry
   checked by the server, the app off too) and a list of the allowed tokens the app writes (revoked at once), served
   `private, no-store`.
5. The Site tab's "Réseaux sociaux" section.
6. Posting: accounts connected (OAuth, as Netlify's), the buttons, the automatic switch.
7. The club reel.

Open: who writes the captions, the app through the Claude API (proposed; the endpoint then optional) or the owner's
external AI through the endpoint. For other clubs, later: their own Meta app, or ours through Meta's review once.

## Log

- 16 Dec: plan agreed. Step 1 done: the switch, its dated changes (`roster.py` `social`, `agreed`) and the handles
  (`handles`, without the @) in a player's dialog; they never go online (`matches.write_teams` copies the card only).
- 16 Dec: step 2. `faces.py` and [benchmarks/faces](../benchmarks/faces/README.md) (596 heads labelled on 21 frames of
  7 matches, cut into 189 views as the films frame them). Found on the film frame: 23.6% of the heads from 12 px missed;
  on the 4K frame around the view at 1.5x the film's scale: 5.5% (16 of 934 player heads), 91 ms a view, blur where no
  head is 0.36% of the picture. What is left is mostly heads from behind or from above and heads 70-80% covered. YuNet
  (MIT) joins the models Diagnostics fetches.
- 16 Dec: blurred samples for the owner (a player's film, the highlights). They showed faces found on a body (red shorts,
  a jersey's number in a replay's zoom) and a missed head held 0.2 s grown 3x: both fixed (the same heads, blur where no
  head is 0.31% down to 0.22%; a held head grows linearly, 1.6x at most).
- 16 Dec: the owner found the heads blurred very dirty on a player's film and asked for a bokeh keeping only its player
  sharp, made with the best models. Sample: the player cut by SAM 2.1 large (Apache 2.0) from the box the film's YOLO
  cut-out finds (or where a person stands at their feet), its edges by a guided filter on the frame; the rest through a
  lens's disc in linear light, without the player's own pixels, its radius 0.15 m at the player's distance (a face is
  gone), up to twice that with Depth Anything V2 base's depth (CC BY-NC 4.0) away from the player's; the camera's grain
  put back. About 0.3 s a frame on the 5080 (SAM 122 ms, the lens 127 ms, depth 24 ms): 8 min for a 35 s film, against
  1.5 min unblurred. The ball stays out of focus: a sharp disc where the ball is thought to be could show a face.
