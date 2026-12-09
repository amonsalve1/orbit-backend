<p align="center">
  <img src="docs/readme/banner.jpg" width="100%" alt="Overall winner of the Cornell AppDev Hack Challenge. orbit backend: who do you want to keep in your orbit? Next to it, the app's orbit: mood planets with little faces on three rings around you.">
</p>

<h2 align="center">Overall winner of the Cornell AppDev Hack Challenge</h2>

<p align="center">
  <sub>Fall 2026</sub>
</p>

The Flask API behind [Orbit](https://github.com/amonsalve1/orbit), an app for
the friends who moved away. Orbit counts the days since you last connected with
each friend, and the iOS and Android apps draw it: everyone you add sits on a
ring around you, and the longer it's been, the further out they drift.

This repo is the backend on its own, with its history. The apps, the design and
the full README live in [amonsalve1/orbit](https://github.com/amonsalve1/orbit).
Watch the [demo](https://youtu.be/PAwnbKKsxuQ).

- **Live:** https://104-196-152-120.sslip.io
- **API spec:** [docs/api.md](docs/api.md), every route with a request and a response
- **Size:** 46 routes, 18 tables, 102 tests

## Architecture

<p align="center">
  <img src="docs/readme/architecture.jpg" width="100%" alt="The iOS and Android apps reach Caddy over HTTPS. Caddy proxies to the Flask app on port 8000, run by gunicorn with one worker. The app uses Postgres 17 and an uploads volume, and calls iTunes, Open Library, RAWG and TMDB for search.">
</p>

Both apps talk to one Flask app. Caddy sits in front and handles HTTPS, Flask
handles every route and the sockets, Postgres holds the data, and photos and
voice memos go to a volume on disk. Search is the only thing that leaves the
server.

The apps don't decide which ring a friend is on. The server does, from what the
two of you have done, so iOS and Android always agree.

## How a request goes through

1. **Caddy** takes the HTTPS request and passes it to the app on port 8000.
2. **`require_user`** in [`utils.py`](utils.py) reads `Authorization: Bearer
   <token>`, finds the user and checks the token hasn't expired. Anything wrong
   is a `401` before the route runs.
3. **The route** in [`routes/`](routes) checks in the same order every time:
   the record exists (`404`), you're allowed (`403`), the body has what it
   needs (`400`). Then it changes state and commits.
4. **The response** goes through `success_response` or `failure_response`.
   Success is the data as JSON. Failure is `{"error": "..."}`.

## Layout

```
app.py           creates the app, registers 18 blueprints, creates tables
db.py            every model and its serialize()
utils.py         responses, require_user, friendship and date helpers
sockets.py       presence and pulses
routes/          one blueprint per area
  auth.py          register, log in, refresh
  profile.py       me, mood, photo, one-tap check-ins
  friends.py       requests and the friends list
  orbit.py         the rings, drift and the check-in goal
  interactions.py  logged calls, texts and hangouts
  pages.py         everything on a friend's page in one call
  search.py        one search route for four catalogs
  shelf.py         your shelf
  replies.py       replying to a friend's shelf item
  sends.py         capsules and verdicts
  questions.py     pair questions
  plans.py         plans with one friend
  home_dates.py    when you're home, and overlaps with friends
  dashboard.py     the home screen in one call
  feed.py          catch up
  groups.py        groups and weekly prompts
  answers.py       photo and voice answers, and serving uploads
  episodes.py      past weeks with their voice clips
services/
  search.py        the four providers and the search cache
  storage.py       saves uploads under a random name
tests/           102 tests on an in-memory database
seed.py          sample data, log in as sam
seed_demo.py     the demo account, log in as selena
```

## Data model

18 tables in [`db.py`](db.py). Every model has a `serialize()`, and anything
nested inside another object uses a smaller `simple_serialize()` so responses
never loop.

<p align="center">
  <img src="docs/readme/tables.jpg" width="100%" alt="All eighteen tables with their columns. Foreign keys are marked, unique constraints are marked, and arrows show links between tables other than users.">
</p>

| Area | Tables | How they connect |
| --- | --- | --- |
| People | `users`, `friendships` | A friendship has a `sender` and a `receiver`. `accepted` is `null` while pending, then `true` or `false`. Each one has its own check-in goal. |
| Connecting | `interactions`, `events` | Interactions are calls and hangouts you log, tied to a friendship. Events are a log of what two people did together, keyed by the pair. |
| Catalog | `catalog`, `search_cache` | One shared row per song, book, game or show, unique on its source and source id. The cache maps a search to the rows it returned. |
| Shelves | `items`, `replies` | An item puts a catalog row on your shelf. Replies hang off an item. |
| Capsules | `sends` | One catalog row from a sender to a receiver, with a note and a verdict. |
| Questions | `questions`, `question_answers` | One current question per pair of friends, with up to two answers. |
| Plans | `plans`, `home_dates` | A plan is between a creator and one friend. Home dates are your own date ranges. |
| Groups | `groups`, `memberships`, `prompts`, `answers`, `episodes` | Groups and users are many-to-many through `memberships`. A group has one prompt a week, each prompt has answers (one per person), and a past week can have an episode. |

## How the rings work

<p align="center">
  <img src="docs/readme/rings.jpg" width="100%" alt="Selena in the middle with Connie and Mabel on the inner ring, Alyssa, Amy and Chris on the middle ring, and Wyatt and Ethan on the outer ring.">
</p>

The server counts the days since you and a friend last connected and names the
ring. Three days or fewer is the inner ring, nine or fewer is the middle, ten
or more is the outside.

Only things you both took part in count as connecting.

| What happens | Does it move a friend closer? |
| --- | --- |
| You send a pulse | No. It's one-sided |
| You make a plan | No, not on its own |
| They give a verdict on a capsule you sent | Yes |
| You both answer your pair question | Yes |
| You log a call or a hangout | Yes |

Whenever something happens between two friends, the route writes a row to
`events` with the pair's key (the two user ids, smallest first). To place a
friend, [`routes/orbit.py`](routes/orbit.py) takes the latest verdict or
answer event for the pair, skipping questions only one of you has answered,
and compares it with the latest logged interaction. Whichever is newer is when
you last connected. If you never have, it counts from when you became friends.

<p align="center">
  <img src="docs/readme/ring-logic.jpg" width="100%" alt="Flow of connection(friendship): it takes verdict and answer events for the pair, skipping questions only one person answered, and the latest logged interaction. The newest timestamp, or the friendship date if there is none, gives days_since, which picks inner (3 or less), middle (9 or less) or outer. Status compares days_since with the check-in goal.">
</p>

The orbit, the friends list and a friend's page all call that same function,
so the number never disagrees between screens.

Each friendship also has a check-in goal, 14 days unless you change it. Past
three quarters of it the friend is marked due soon, and past all of it,
drifting. The orbit is sorted by `days_since / check_in_days`, most drifted
first.

## Hidden until you take part

Sealed things are hidden by the server, not the phone.

- **Capsules.** A send's `serialize()` takes who is asking. If you're the
  receiver and haven't given a verdict, `note` comes back `null` and `locked`
  is `true`.

- **Pair questions.** Your friend's answer comes back `null` until you've
  answered too.

## Real time

Presence and pulses go over Socket.IO in [`sockets.py`](sockets.py), on the
same address as the API.

- Connecting needs a valid session token. Each user joins a room named after
  their id, so the server can reach all their devices at once.
- The phone sends a heartbeat. You count as here for 45 seconds after the last
  one, and a background task sweeps every 15 seconds and tells your friends
  when you leave.
- A pulse checks you're friends, logs a `pulse` event and sends it to the
  friend's room.

<p align="center">
  <img src="docs/readme/presence.jpg" width="100%" alt="Sequence over Socket.IO: Selena connects with her token and joins her room, Ethan gets presence here true, heartbeats update last_seen, a pulse is checked, logged and sent to Ethan's room, and a sweep every 15 seconds sends here false after 45 seconds of quiet.">
</p>

Presence is kept in memory, which is why gunicorn runs one worker with 100
threads instead of several workers.

## Search

[`services/search.py`](services/search.py) has one function per provider:
music from the iTunes Search API, books from Open Library, games from RAWG and
TV shows from TMDB. Each result is upserted into `catalog`, so the same song
found twice is one row and shelves, capsules and moons all point at it.

The search itself is cached in `search_cache` under the kind and the lowercased
query, so a repeat search makes no outside call. If a provider fails the route
returns `502`, and if a kind has no API key set it returns `503`.

## Sessions

Passwords are stored as bcrypt digests. Logging in returns a session token
that lasts a day and a refresh token. `POST /api/session/` trades the refresh
token for new ones, which is what the apps do when a call comes back `401`.

## Uploads

Profile photos, prompt photos and voice memos come in as `multipart/form-data`.
The extension is checked against an allowed list, the file is saved under a
random name, and the route stores the path `/uploads/<name>`, which the app
serves back.

## Tests

102 tests in [`tests/`](tests), run with unittest or pytest. Each test gets a
fresh in-memory SQLite database with a few users already set up, and the
upload tests save to a temporary folder, so nothing touches real data.

## Run it

```bash
pip install -r requirements.txt
python3 seed.py                       # sample data, log in as sam / orbit123
python3 app.py                        # http://localhost:8000
python3 -m unittest discover tests    # 102 tests
```

Locally it uses SQLite. Set `DATABASE_URL` to use Postgres instead. Games and
shows in search need a free `RAWG_API_KEY` and `TMDB_TOKEN`. Copy
`.env.example` to `.env` for the full list.

## Deploy

```bash
docker compose up -d --build
```

That starts three containers from [`docker-compose.yml`](docker-compose.yml):
Postgres 17 with a health check, the app (which waits for Postgres), and Caddy,
which gets an HTTPS certificate for whatever `DOMAIN` you set. The database,
uploads and certificates each live in their own volume, so rebuilding the app
keeps them.

## What doesn't work yet

- **Uploads live on the server's disk.** Fine for a demo, wrong for anything
  bigger.
- **The search cache never expires.** A search returns the same results until
  the row is cleared.
- **No notifications.** Nothing reaches you while the app is closed.

## Credits

Built for the Cornell AppDev Hack Challenge by Anatoli Monsalve and Vivian Kahm.
Catalog data comes from the iTunes Search API, Open Library, RAWG and TMDB.
This product uses the TMDB API but is not endorsed or certified by TMDB.
