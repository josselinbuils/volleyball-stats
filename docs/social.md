# Sharing on social networks

A picture per match for the club's posts on Facebook, Instagram and TikTok, and an endpoint where the owner's AI reads it
with the match's facts, writes the caption and posts. Agreed with the owner on 16 Dec; this file holds the plan, its order
and where it stands.

## Decided

- No video is shared (the owner, 16 Dec): the films blurred, heads or a lens's bokeh around their player, looked too dirty.
  The films stay behind the password.
- A picture per match, 1080x1350 (4:5, Instagram's and Facebook's feed), in the films' look (their fonts, slanted panels,
  red and gold; the owner's pick, 17 Dec): the teams' colours meeting in a wide diagonal gradient (a black one kept black, the owner, 17 Dec), the club's logo, the date, the sets won and their points, four numbers of our team
  (attacks or blocks won, the fastest serve, the longest run of points, the longest rally); no address (the owner, 17 Dec).
  Drawn, never footage nor a player's picture: it needs no one's consent.
- No player is named nor tagged, so no consent is asked (the owner, 17 Dec): the facts are the match's and our team's
  only, the caption's rules forbid naming a player.
- The endpoint: on our own server only (Netlify and the export cannot check a token), behind time-limited tokens. Per match
  `post.jpg` and `post.json` (the facts in words, the caption rules; `result` is "won", "lost", "draw" or "derby", null without a
  score); `feed.json`, newest first. Read through nginx's `secure_link` (signature and expiry checked by the server) and a list of the allowed tokens
  the app writes (revoked at once), served `private, no-store`.
- The captions and the posting are the owner's AI's, through the endpoint (the owner, 16 Dec): the app neither writes nor
  posts.
- Only matches whose review is applied (the facts must be right). Two machines uploading: a match the one uploading does not
  have keeps its post.

## Steps

1. Consent: the switch, its dates and the handles in "Équipes". Done 16 Dec, removed 17 Dec (no player named).
2. The picture: its design chosen (`poster.draw`, 17 Dec); drawn by the endpoint's push and, in the review's "..."
   menu, "Image du match" with "Télécharger" (`PosterDialog.tsx`, drawn on asking from the page as it stands). Done.
3. The endpoint: `post.json`, `feed.json`, the tokens (`social.py`, docs/hosting.md#data-for-ais-and-apps). Done.
4. The Site tab's "Données pour IA et applis" section (named "Réseaux sociaux" until 17 Dec): on/off (off refuses every token), the tokens (a name, 7, 30 or 90 days or a year, the
   link shown once, expiry, last use, revoke) (`SocialCard.tsx`). Done.

## Log

- 16 Dec: plan agreed, for videos then. Step 1 done: the switch, its dated changes (`roster.py` `social`, `agreed`) and the
  handles (`handles`, without the @) in a player's dialog; they never go online (`matches.write_teams` copies the card only).
- 16 Dec: blurred films tried and dropped. The heads to blur were found on the 4K frame around the film's view by a pose
  model and YuNet (5.5% of 934 labelled player heads missed, 23.6% on the film frame); blurred, they looked very dirty. A
  lens's bokeh keeping only the film's player sharp (SAM 2.1 large, Depth Anything V2, 0.3 s a frame) still did. `faces.py`,
  its benchmark (596 heads labelled on 21 frames of 7 matches) and YuNet's download were removed: commit 1499280a holds them.
- 16 Dec: the owner chose a picture per match, like the link's preview, and kept the endpoint; a first sample drawn.
- 17 Dec: the picture's "RÉSULTAT"/"DERBY" became "MATCH", its address removed, its sets' panel aligned; four designs
  drawn for the owner to pick (broadcast, split, scoreboard, court).
- 17 Dec: the owner picked "broadcast". Its two colours met in a plain mix, dark halfway (red and green: a brown at OKLab
  lightness 0.50 between ends at 0.64); they now meet in OKLCH (`poster.ramp`, the middle as light as the ends) over a band
  five times wider. A clean cut, stripes along it and a fade to dark were drawn too, and not kept.
- 17 Dec: steps 3 and 4. The tokens live only in `social_tokens.conf` on the server (both machines see the same ones, a
  key never kept here); the link is shown once. The posts are pushed at each upload while on;
  a failed push shows in the card. The owner's nginx: the social block and the crawler block's exemption for
  `/volleyball/social/`.
- 17 Dec: no player named nor tagged (the owner): `post.json` lost its `players` (names, handles, their best numbers),
  the roster its consent switch and handles (`social`, `handles`), the Site tab its count of players who agreed. The
  facts stay the match's and our team's.
- 17 Dec: step 2. The review's "..." menu shows the picture ("Image du match", 0.26 s to draw) with its download,
  named after the match.
