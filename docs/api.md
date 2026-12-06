# Orbit API

Every route the server has, with a request and a response for each. The base address is wherever the server runs, for example `http://localhost:8000`.

## Conventions

- **Auth:** every endpoint except register, log in and refresh needs `Authorization: Bearer <session_token>`. You get the token from `POST /api/login/` or `POST /api/register/`. A missing or expired token returns `401`.
- **Bodies:** request and response bodies are JSON objects (`{...}`). On the shelf, plan, home date, orbit and interaction routes, an empty or malformed body, or one that's a list, string or number, returns `400`.
- **IDs:** `catalog_id` on the shelf and `friend_id` on plans must be positive whole numbers. `true`, `"1"` and `1.0` are rejected with `400`.
- **Dates:** ISO 8601 `YYYY-MM-DD` strings, for example `"2026-12-20"`.
- **Success:** the response body is the data itself, with no wrapper.
- **Uploads:** photo and voice routes take `multipart/form-data`. Photos can be `.jpg`, `.jpeg`, `.png` or `.heic`. Audio can be `.m4a`, `.mp3`, `.wav` or `.aac`. Saved files come back as paths like `/uploads/<name>`; put the server address in front to load them.
- **Errors:** every error looks like `{"error": "<message>"}`.

| Code | Meaning |
|---|---|
| 200 | Success (GET, PATCH, DELETE) |
| 201 | Created |
| 400 | Missing or invalid input |
| 401 | Missing or invalid session token |
| 403 | Not allowed (not your resource, or not friends) |
| 404 | Resource not found |
| 409 | Duplicate |

[Account](#account) · [Friends](#friends) · [Orbit](#orbit-drifting-friends) · [Interactions](#interactions-manual-check-ins) · [Friend page](#friend-page) · [Profile](#profile) · [Search](#search) · [Shelf](#shelf) · [Replies](#replies) · [Capsules](#capsules) · [Pair questions](#pair-questions) · [Plans](#plans) · [Home dates](#home-dates) · [Dashboard](#dashboard) · [Feed](#feed-catch-up) · [Groups](#groups) · [Sockets](#sockets)

---

## Account

### Register
`POST /api/register/`. No token needed.

```json
{ "name": "selena chen", "username": "selena", "password": "orbit123", "college": "cornell", "city": "ithaca", "timezone": "America/New_York" }
```

`college`, `city` and `timezone` are optional. Response `201`: the same shape as log in.
Errors: `400` missing `name`, `username` or `password` · `403` username taken.

### Log in
`POST /api/login/`. No token needed.

```json
{ "username": "selena", "password": "orbit123" }
```

```json
{
  "user": { "id": 1, "name": "selena chen", "username": "selena", "college": "cornell", "city": "ithaca", "timezone": "America/New_York", "mood": "nostalgic", "avatar_url": "/uploads/seed-selena.png" },
  "session_token": "331fa46f...",
  "session_expiration": 1796513555,
  "refresh_token": "b972ac71..."
}
```

Errors: `400` missing `username` or `password` · `401` invalid username or password.

### Refresh the session
`POST /api/session/` with `Authorization: Bearer <refresh_token>`. A session token lasts one day.

Response `200`: the same shape as log in, with new tokens.
Errors: `401` missing or invalid refresh token.

---

## Friends

### Get my friends
`GET /api/friends/`. Accepted friends, plus requests waiting on you.

```json
{
  "friends": [
    { "id": 2, "name": "connie liu", "username": "connie", "city": "tokyo", "timezone": "Asia/Tokyo", "mood": "hyped", "avatar_url": "/uploads/seed-connie.png", "signal_days": 1, "ring": "inner", "here_now": false, "has_new": true }
  ],
  "requests": [
    { "id": 29, "sender": { "id": 9, "name": "anatoli monsalve", "username": "anatoli", "avatar_url": null } }
  ]
}
```

`signal_days` is the same count as `days_since` in the orbit, and `ring` is `inner` (0 to 3 days), `middle` (4 to 9) or `outer` (10 or more). `here_now` is true while the friend has the app open. `has_new` is true if they have added, sent or replied since you last opened catch up.

### Send a friend request
`POST /api/friends/`

```json
{ "username": "connie" }
```

Response `201`: the request.
Errors: `400` missing `username` · `403` that is you, or a request already exists · `404` user not found.

### Answer a friend request
`POST /api/friends/<friendship_id>/`

```json
{ "accepted": true }
```

```json
{ "id": 29, "sender": { "id": 9, "name": "anatoli monsalve", "username": "anatoli", "avatar_url": null }, "receiver": { "id": 1, "name": "selena chen", "username": "selena", "avatar_url": "/uploads/seed-selena.png" }, "accepted": true, "timestamp": 1796427153, "check_in_days": null }
```

Errors: `400` missing `accepted` · `403` not your request, or already answered · `404` request not found.

### Remove a friend
`DELETE /api/friends/<friend_id>/`. `friend_id` is the friend's user id.

Response `200`: the removed friendship. Errors: `404` friend not found.

---

## Orbit (drifting friends)

Each accepted friend gets a "how long since we really connected" score. The app uses it to place friends closer or farther away.

**What counts as connecting:**
- A manually logged interaction (see below).
- A friend giving a verdict on something one of you sent.
- A pair question that **both** of you have answered.

Creating or editing plans, pulses and being online don't count. The friends list and the friend page use the same count, as `signal_days`.

**How it's calculated** (whole days):
- `days_since = (now - last_connected) // 1 day`
- `ring` is `inner` at 0 to 3 days, `middle` at 4 to 9, `outer` at 10 or more
- `overdue_by = max(0, days_since - check_in_days)`
- `drift_score = days_since / check_in_days`, rounded to 2 decimals

**Status** (default goal is 14 days):

| Status | When |
|---|---|
| `on_track` | Less than 75% of the goal has passed |
| `due_soon` | 75% to 100% of the goal has passed |
| `drifting` | More than the goal has passed |

If you've never connected, `has_interacted` is `false` and `last_connected` is when the friend request was sent. Timestamps are returned in UTC.

### Get my orbit
`GET /api/orbit/`. Accepted friends only, sorted by `drift_score` with the most drifted first.

```json
{
  "friends": [
    {
      "friendship_id": 4,
      "friend_id": 3,
      "name": "maya chen",
      "username": "maya",
      "mood": "good",
      "last_connected": "2026-11-26T12:00:00+00:00",
      "has_interacted": true,
      "days_since": 7,
      "ring": "middle",
      "check_in_days": 14,
      "overdue_by": 0,
      "drift_score": 0.5,
      "status": "on_track"
    }
  ]
}
```

### Set the check-in goal
`PATCH /api/friendships/<friendship_id>/`. The goal is shared, so either friend can change it for both. Use `friendship_id` from `/api/orbit/`.

```json
{ "check_in_days": 7 }
```

Response `200`:

```json
{ "id": 4, "sender": { "id": 1, "name": "sam rivera", "username": "sam", "avatar_url": null }, "receiver": { "id": 3, "name": "maya chen", "username": "maya", "avatar_url": null }, "accepted": true, "timestamp": 1764000000, "check_in_days": 7 }
```

Errors: `400` not a whole number from 1 to 365 · `403` not your friendship, or not accepted yet · `404` not found.

---

## Interactions (manual check-ins)

Log things that happened outside the app. `type` must be `call`, `text`, `facetime`, `visit` or `other`.

### Log an interaction
`POST /api/friendships/<friendship_id>/interactions/`. `note` is optional.

`occurred_at` is an optional ISO 8601 date and time. Leave it out to use "now". A time with no timezone is read as UTC, so send an offset like `-05:00` for local time. Times in the future are rejected.

```json
{ "type": "call", "note": "Caught up about finals", "occurred_at": "2026-12-03T10:00:00-05:00" }
```

Response `201`:

```json
{
  "id": 12,
  "friendship_id": 4,
  "logger": { "id": 1, "name": "sam rivera", "username": "sam", "avatar_url": null },
  "type": "call",
  "note": "Caught up about finals",
  "occurred_at": "2026-12-03T15:00:00+00:00"
}
```

Errors: `400` invalid `type`, `note` or `occurred_at`, or a time in the future · `403` not your friendship, or not accepted yet · `404` friendship not found.

### Get interaction history
`GET /api/friendships/<friendship_id>/interactions/`. Both friends' logs, newest first. Shape: `{"interactions": [ ... ]}`.

Errors: `403` not your friendship, or not accepted yet · `404` not found.

### Delete an interaction
`DELETE /api/interactions/<interaction_id>/`. Only the person who logged it can delete it. The friend's orbit numbers update right away.

Response `200`: the deleted interaction.
Errors: `403` someone else logged it · `404` not found.

---

## Friend page

### Get a friend's page
`GET /api/users/<user_id>/`. Everything one friend's page shows, in one call.

```json
{
  "id": 2, "name": "connie liu", "city": "tokyo", "timezone": "Asia/Tokyo", "mood": "hyped",
  "avatar_url": "/uploads/seed-connie.png",
  "signal_days": 1,
  "ring": "inner",
  "here_now": false,
  "overlap": { "start": "2026-12-20", "end": "2027-01-01", "days": 13 },
  "shelf": [
    { "id": 1, "shelf": "all-time", "item": { "id": 1, "kind": "game", "title": "Genshin Impact", "subtitle": "HoYoverse", "image_url": "https://..." }, "timestamp": 1796376748, "you_both": false }
  ],
  "sends": [
    { "id": 1, "sender": { "id": 2, "name": "connie liu", "username": "connie", "avatar_url": "/uploads/seed-connie.png" }, "receiver": { "id": 1, "name": "selena chen", "username": "selena", "avatar_url": "/uploads/seed-selena.png" }, "item": { "id": 9, "kind": "music", "title": "Idol", "subtitle": "YOASOBI", "image_url": "https://..." }, "note": null, "locked": true, "verdict": null, "timestamp": 1796340748 }
  ],
  "question": { "id": 1, "text": "What book would you hand me without saying why?", "mine": null, "theirs": null },
  "moons": [ { "kind": "game", "title": "Stardew Valley", "timestamp": 1796300000 } ]
}
```

`you_both` marks items on both your shelves. A capsule you received has `"locked": true` and `"note": null` until you give a verdict. `theirs` stays `null` until you have answered the question too. `moons` are the things you share, newest first: items on both your shelves (with the item's `kind`), plus capsule verdicts, pair questions you've both answered and plans (`kind` is `verdict`, `answer` or `plan`).
Errors: `403` not friends · `404` user not found.

---

## Profile

### Get my profile
`GET /api/me/`

```json
{ "id": 1, "name": "selena chen", "username": "selena", "college": "cornell", "city": "ithaca", "timezone": "America/New_York", "mood": "nostalgic", "avatar_url": "/uploads/seed-selena.png" }
```

### Update my profile
`POST /api/me/`. Send any of `name`, `city`, `timezone`.

```json
{ "city": "new york", "timezone": "America/New_York" }
```

Response `200`: the updated profile. Errors: `400` none of the three fields given.

### Set my mood
`POST /api/me/mood/`

```json
{ "mood": "hyped" }
```

Response `200`: the updated profile. Errors: `400` missing `mood`.

### Set my photo
`POST /api/me/photo/` as `multipart/form-data` with one file field, `photo`.

Response `200`: the updated profile, with the new `avatar_url`.
Errors: `400` missing photo, or a file type that is not a photo.

### Check in with a friend
`POST /api/checkins/`. The one-tap version of logging an interaction. `how` is one of `call`, `facetime`, `in person`, `other`, `text`, `visit`.

```json
{ "friend_id": 2, "how": "call" }
```

```json
{ "friend_id": 2, "signal_days": 0 }
```

Response `201`. Errors: `400` missing `friend_id`, or missing or unknown `how` · `403` not friends · `404` user not found.

---

## Search

### Search the catalog
`GET /api/search/?kind=music&q=low`. `kind` is one of `music`, `book`, `game`, `show`. Music comes from iTunes, books from Open Library, games from RAWG and shows from TMDB (TV only, no films). Results are saved in the shared catalog and cached, so the same search again makes no outside call.

```json
{
  "results": [
    { "id": 12, "kind": "music", "title": "Low", "subtitle": "SZA", "image_url": "https://..." }
  ]
}
```

Errors: `400` missing `kind` or `q`, or an unknown `kind` · `502` the provider did not answer · `503` that kind has no API key set on the server.

---

## Shelf

A shelf item links you to a row in the shared catalog. Find catalog items with `GET /api/search/?kind=music&q=...` and use the `id` from the results as `catalog_id`. `shelf` is a free-text label, for example `"now"` or `"favorites"`. Each catalog item can appear on your shelf only once.

### Get my shelf
`GET /api/shelf/`. Newest first.

```json
{
  "items": [
    {
      "id": 4,
      "shelf": "now",
      "item": { "id": 12, "kind": "music", "title": "Pink + White", "subtitle": "Frank Ocean", "image_url": "https://..." },
      "timestamp": 1764790000
    }
  ]
}
```

### Add to my shelf
`POST /api/shelf/`

```json
{ "catalog_id": 12, "shelf": "now" }
```

Response `201`: the shelf item, in the same shape as above.
Errors: `400` missing or invalid `catalog_id`, or missing `shelf` · `404` catalog item not found · `409` already on your shelf.

### Move a shelf item
`PATCH /api/shelf/<item_id>/`

```json
{ "shelf": "favorites" }
```

Response `200`: the updated shelf item.
Errors: `400` missing `shelf` · `403` not your item · `404` not found.

### Remove a shelf item
`DELETE /api/shelf/<item_id>/`

Response `200`: the deleted shelf item.
Errors: `403` not your item · `404` not found.

---

## Replies

### Reply to a friend's shelf item
`POST /api/shelf/<item_id>/replies/`

```json
{ "text": "marry sebastian" }
```

```json
{ "id": 5, "item_id": 1, "sender": { "id": 1, "name": "selena chen", "username": "selena", "avatar_url": "/uploads/seed-selena.png" }, "text": "marry sebastian", "timestamp": 1796427155 }
```

Response `201`. Errors: `400` missing `text` · `403` not friends, or it is your own item · `404` shelf item not found.

---

## Capsules

A capsule is one catalog item sent to one friend with a note. The receiver cannot read the note until they give a verdict.

### Send a capsule
`POST /api/sends/`

```json
{ "receiver_id": 2, "catalog_id": 12, "note": "listen to this then call me" }
```

```json
{ "id": 6, "sender": { "id": 1, "name": "selena chen", "username": "selena", "avatar_url": "/uploads/seed-selena.png" }, "receiver": { "id": 2, "name": "connie liu", "username": "connie", "avatar_url": "/uploads/seed-connie.png" }, "item": { "id": 12, "kind": "music", "title": "Low", "subtitle": "SZA", "image_url": "https://..." }, "note": "listen to this then call me", "locked": false, "verdict": null, "timestamp": 1796427155 }
```

Response `201`. Errors: `400` missing `receiver_id`, `catalog_id` or `note` · `403` not friends · `404` user or catalog item not found.

### Give a verdict
`POST /api/sends/<send_id>/verdict/`. Only the receiver can call this, and only once. It unlocks the note and counts as connecting with the sender.

```json
{ "verdict": "loved it" }
```

Response `200`: the capsule, now with `"locked": false` and the note.
Errors: `400` missing `verdict` · `403` you are not the receiver, or a verdict is already set · `404` capsule not found.

---

## Pair questions

Each pair of friends has one current question. It arrives with the friend page.

### Answer the question
`POST /api/questions/<question_id>/answer/`

```json
{ "text": "the secret history" }
```

```json
{ "id": 1, "text": "What book would you hand me without saying why?", "mine": "the secret history", "theirs": null }
```

`theirs` is `null` until your friend has answered. Once both have, it counts as connecting.
Response `201`. Errors: `400` missing `text` · `403` not your question, or already answered · `404` question not found.

---

## Plans

A plan is shared between you and one accepted friend. Either person can view, edit or delete it. Creating or editing a plan also adds a `"plan"` moon to the friend page.

### Get my plans
`GET /api/plans/`. Plans you created or were invited to. Dated plans come first, soonest first. Plans without a date come last.

```json
{
  "plans": [
    {
      "id": 1,
      "creator": { "id": 1, "name": "sam rivera", "username": "sam", "avatar_url": null },
      "friend": { "id": 2, "name": "dani okafor", "username": "dani", "avatar_url": null },
      "title": "dinner at the diner",
      "date": "2026-12-22"
    }
  ]
}
```

### Create a plan
`POST /api/plans/`. `date` is optional.

```json
{ "friend_id": 2, "title": "dinner at the diner", "date": "2026-12-22" }
```

Response `201`: the plan.
Errors: `400` missing or invalid `friend_id`, missing `title`, or an invalid `date` · `403` not accepted friends · `404` user not found.

### Update a plan
`PATCH /api/plans/<plan_id>/`. Send only the fields you want to change. `"date": null` clears the date.

```json
{ "title": "brunch instead", "date": "2026-12-23" }
```

Response `200`: the updated plan.
Errors: `400` empty `title` or invalid `date` · `403` not your plan · `404` not found.

### Delete a plan
`DELETE /api/plans/<plan_id>/`

Response `200`: the deleted plan.
Errors: `403` not your plan · `404` not found.

---

## Home dates

The date ranges when you'll be home. Both dates are inclusive, so a one-day visit has the same `start_date` and `end_date`.

### Get my home dates
`GET /api/home-dates/`. Sorted by `start_date`.

```json
{
  "home_dates": [
    { "id": 3, "user_id": 1, "start_date": "2026-12-18", "end_date": "2027-01-10" }
  ]
}
```

### Add a home date
`POST /api/home-dates/`

```json
{ "start_date": "2026-12-18", "end_date": "2027-01-10" }
```

Response `201`: the home date.
Errors: `400` missing or invalid dates, or `start_date` after `end_date` · `409` you already added that exact range.

### Update a home date
`PATCH /api/home-dates/<home_date_id>/`. Send either date or both.

```json
{ "end_date": "2027-01-12" }
```

Response `200`: the updated home date.
Errors: `400` invalid date, or start after end · `403` not yours · `404` not found.

### Delete a home date
`DELETE /api/home-dates/<home_date_id>/`

Response `200`: the deleted home date.
Errors: `403` not yours · `404` not found.

### Get overlaps with friends
`GET /api/overlaps/`. For each accepted friend, this returns the soonest upcoming window when you're both home. Overlaps that have already ended are skipped. `days` counts both the first and last day. Sorted by `start_date`. The friend page (`GET /api/users/<id>/`) shows the same window in its `overlap` field.

```json
{
  "overlaps": [
    {
      "friend": { "id": 2, "name": "dani okafor", "username": "dani", "avatar_url": null },
      "start_date": "2026-12-20",
      "end_date": "2026-12-28",
      "days": 9
    }
  ]
}
```

How it's calculated: for each pair of ranges, `start = max(my_start, their_start)` and `end = min(my_end, their_end)`. The ranges overlap when `start <= end`, and `days = (end - start).days + 1`.

---

## Dashboard

### Get the home screen
`GET /api/dashboard/`. Everything the home screen needs in one request. Each list is empty (`[]`) when there's nothing to show.

| Key | Contents | Same as |
|---|---|---|
| `orbit` | Every accepted friend with drift info | `GET /api/orbit/` → `friends` |
| `drifting` | Only friends whose status is `drifting`, most drifted first | |
| `overlaps` | Upcoming home-date overlaps | `GET /api/overlaps/` → `overlaps` |
| `upcoming_plans` | Plans dated today or later, soonest first, then plans with no date | `GET /api/plans/` minus past plans |
| `pending_requests` | Friend requests sent to you | `GET /api/friends/` → `requests` |

```json
{
  "orbit": [ { "friendship_id": 4, "friend_id": 3, "name": "maya chen", "status": "drifting", "...": "..." } ],
  "drifting": [ { "friendship_id": 4, "friend_id": 3, "name": "maya chen", "status": "drifting", "...": "..." } ],
  "overlaps": [ { "friend": { "id": 2, "name": "dani okafor", "username": "dani", "avatar_url": null }, "start_date": "2026-12-20", "end_date": "2026-12-28", "days": 9 } ],
  "upcoming_plans": [ { "id": 1, "creator": { "...": "..." }, "friend": { "...": "..." }, "title": "coffee", "date": "2026-12-21" } ],
  "pending_requests": [ { "id": 10, "sender": { "id": 10, "name": "zach lam", "username": "zach", "avatar_url": null } } ]
}
```

---

## Feed (catch up)

### Get my feed
`GET /api/feed/`. What friends have added to their shelves, sent you, or replied to since you last marked the feed as seen, newest first.

```json
{
  "last_feed_at": null,
  "feed": [
    { "kind": "item", "timestamp": 1796416348, "user": { "id": 5, "name": "amy yang", "username": "amy", "avatar_url": "/uploads/seed-amy.png" }, "item": { "id": 49, "shelf": "all-time", "item": { "id": 49, "kind": "game", "title": "Minecraft", "subtitle": "Mojang", "image_url": "https://..." }, "timestamp": 1796416348 } }
  ]
}
```

`kind` is `item`, `send` or `reply`. An `item` entry has `user` and `item`. A `send` entry has `send`, the capsule. A `reply` entry has `reply` and the shelf `item` it was on.

### Mark the feed as seen
`POST /api/feed/seen/`. No body.

```json
{ "last_feed_at": 1796427155 }
```

---

## Groups

A group gets one prompt a week. Members answer with a photo, a voice memo, or both.

### Get my groups
`GET /api/groups/`

```json
{
  "groups": [
    { "id": 1, "name": "appdev fa26", "timezone": "America/New_York", "members": [ { "id": 1, "name": "selena chen", "username": "selena", "avatar_url": "/uploads/seed-selena.png" } ] }
  ]
}
```

### Create a group
`POST /api/groups/`. `timezone` is optional. Weeks start on Monday.

```json
{ "name": "home crew", "timezone": "America/New_York" }
```

Response `201`: the group, with you as its first member. Errors: `400` missing `name`.

### Add a member
`POST /api/groups/<group_id>/members/`

```json
{ "username": "connie" }
```

Response `201`: the group. Errors: `400` missing `username` · `403` not your group, not friends, or already a member · `404` group or user not found.

### Set this week's prompt
`POST /api/groups/<group_id>/prompts/`

```json
{ "text": "show us your desk during finals" }
```

Response `201`: the prompt. Errors: `400` missing `text` · `403` not your group, or this week already has a prompt · `404` group not found.

### Get a group's prompts
`GET /api/groups/<group_id>/prompts/`. Newest week first, with everyone's answers. The apps keep this week's answers blurred until you've answered.

```json
{
  "prompts": [
    { "id": 1, "group_id": 1, "text": "show us your desk during finals", "week_start": "2026-11-30",
      "answers": [
        { "id": 1, "prompt_id": 1, "user": { "id": 2, "name": "connie liu", "username": "connie", "avatar_url": "/uploads/seed-connie.png" }, "photo_url": "/uploads/a1b2.jpg", "audio_url": "/uploads/c3d4.m4a", "timestamp": 1796416348 }
      ] }
  ]
}
```

Errors: `403` not your group · `404` group not found.

### Answer a prompt
`POST /api/prompts/<prompt_id>/answers/` as `multipart/form-data` with `photo`, `audio`, or both.

Response `201`: the answer. Errors: `400` neither file given, or a bad file type · `403` not your group, already answered, or the week has closed · `404` prompt not found.

### Get a group's episodes
`GET /api/groups/<group_id>/episodes/`. Past weeks, each with its voice clips in the order they were sent. Weeks with no voice memos are left out.

```json
{
  "episodes": [
    { "prompt_id": 2, "text": "what are you listening to this week", "week_start": "2026-11-23", "audio_url": null,
      "clips": [ { "user": { "id": 1, "name": "selena chen", "username": "selena", "avatar_url": "/uploads/seed-selena.png" }, "audio_url": "/uploads/e5f6.m4a", "photo_url": null, "timestamp": 1795804348 } ] }
  ]
}
```

Errors: `403` not your group · `404` group not found.

---

## Sockets

Presence and pulses use Socket.IO on the same address as the API.

| Event | Direction | Payload | What it does |
|---|---|---|---|
| `connect` | client to server | auth `{ "token": "<session_token>" }` | Refused without a valid token. Marks you as here. |
| `heartbeat` | client to server | none | Keeps you marked as here. You drop off 45 seconds after the last one. |
| `presence` | server to client | `{ "user_id": 2, "here": true }` | Sent to your friends when you arrive or leave. |
| `pulse` | client to server | `{ "to": 2 }` | Sends a pulse to a friend. The acknowledgement is `{ "to": 2 }`, or `{ "error": "..." }` if `to` is missing, the user doesn't exist, or they are not a friend. |
| `pulse` | server to client | `{ "from": { "id": 1, "name": "selena chen", "username": "selena", "avatar_url": "..." } }` | Arrives on the friend's device. |

---

## Example Postman flow

This uses the demo users from `seed.py`, which deletes everything first, so run it against a database you don't need. Book search uses Open Library and needs no API key.

1. `POST http://localhost:8000/api/login/` with body `{"username": "sam", "password": "orbit123"}`. Copy `session_token` from the response.
2. In Postman's **Authorization** tab, choose **Bearer Token** and paste the token.
3. `GET /api/search/?kind=book&q=dune`, then copy a result's `id`.
4. `POST /api/shelf/` with `{"catalog_id": <id>, "shelf": "now"}`.
5. `POST /api/plans/` with `{"friend_id": 2, "title": "coffee", "date": "2026-12-21"}`.
6. `POST /api/home-dates/` with `{"start_date": "2026-12-18", "end_date": "2027-01-05"}`. Log in as `dani` (also password `orbit123`) and add an overlapping range, then call `GET /api/overlaps/` as either user.
7. `GET /api/orbit/` and copy a `friendship_id`. Then `POST /api/friendships/<friendship_id>/interactions/` with `{"type": "call", "occurred_at": "2026-11-10T18:00:00"}` and check `GET /api/orbit/` again.
8. `GET /api/dashboard/` to see everything at once.
