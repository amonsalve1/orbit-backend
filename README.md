# orbit backend

The Flask API behind [Orbit](https://github.com/amonsalve1/orbit), an app for
the friends who moved away. Orbit counts the days since you last connected with
each friend, and the iOS and Android apps draw it: everyone you add sits on a
ring around you, and the longer it's been, the further out they drift.

This repo is the backend on its own, with its history. The apps, the design and
the full README live in [amonsalve1/orbit](https://github.com/amonsalve1/orbit).
Watch the [demo](https://youtu.be/PAwnbKKsxuQ).

## How the rings work

<p align="center">
  <img src="https://raw.githubusercontent.com/amonsalve1/orbit/main/docs/readme/rings.jpg" width="100%" alt="Selena in the middle with Connie and Mabel on the inner ring, Alyssa, Amy and Chris on the middle ring, and Wyatt and Ethan on the outer ring.">
</p>

The server counts the days since you and a friend last connected and names the
ring. Three days or fewer is the inner ring, nine or fewer is the middle, ten
or more is the outside. The apps draw what the server returns.

Only things you both took part in count as connecting.

| What happens | Does it move a friend closer? |
| --- | --- |
| You send a pulse | No. It's one-sided |
| You make a plan | No, not on its own |
| They give a verdict on a capsule you sent | Yes |
| You both answer your pair question | Yes |
| You log a call or a hangout | Yes |

Each friendship also has a check-in goal, 14 days unless you change it. Past
three quarters of it the friend is marked due soon, and past all of it,
drifting.

## What's here

Flask and SQLAlchemy. 46 routes (15 GET, 22 POST, 4 PATCH, 5 DELETE) in
[`routes`](routes), 18 related tables in [`db.py`](db.py), 102 tests, and a
spec for every route in [`docs/api.md`](docs/api.md). Deployed with Docker,
Postgres 17 and Caddy from [`docker-compose.yml`](docker-compose.yml).

- **Rings.** A capsule verdict and a pair question both land in one `events`
  table. The server reads it back with your logged check-ins to place every
  friend, and the orbit, the friends list and a friend's page all use the same
  count.
- **Presence and pulses.** Both go over Socket.IO. You count as here for 45
  seconds after your phone's last heartbeat.
- **Search.** Music from iTunes, books from Open Library, games from RAWG,
  shows from TMDB, behind one route, with results cached in Postgres.
- **Hidden content.** Sealed notes and unanswered questions are not filtered
  on the phone. The API doesn't send them.
- **Sessions.** Passwords are bcrypt digests. A session token lasts a day and
  comes with a refresh token.

## Run it

```bash
pip install -r requirements.txt
python3 seed.py                       # sample data, log in as sam / orbit123
python3 app.py                        # http://localhost:8000
python3 -m unittest discover tests    # 102 tests
```

Games and shows in search need a free `RAWG_API_KEY` and `TMDB_TOKEN`.

For a server, `docker compose up` starts the API with Postgres 17 behind Caddy,
which handles HTTPS for whatever `DOMAIN` you set.

## Credits

Built for the Cornell AppDev Hack Challenge by Anatoli Monsalve and Vivian Kahm.
Catalog data comes from the iTunes Search API, Open Library, RAWG and TMDB.
This product uses the TMDB API but is not endorsed or certified by TMDB.
