import datetime
import math
import os
import random
import struct
import time
import wave

from app import app
from db import db, User, Friendship, Interaction, Plan, HomeDate, Catalog, Item, Reply, Send, Group, Prompt, Answer
from routes.groups import this_week
from services.storage import UPLOAD_DIR
from utils import log_event

DAY = 86400

FRIENDS = [
    ("dani okafor", "dani", "columbia", "new york", "America/New_York", "rough"),
    ("maya chen", "maya", "berkeley", "berkeley", "America/Los_Angeles", "good"),
    ("jordan reyes", "jordan", "ut austin", "austin", "America/Chicago", "okay"),
    ("priya nair", "priya", "michigan", "ann arbor", "America/Detroit", "quiet"),
    ("theo laurent", "theo", "mcgill", "montreal", "America/Toronto", "good"),
    ("sofia rossi", "sofia", "ucla", "los angeles", "America/Los_Angeles", "okay"),
    ("kenji sato", "kenji", "northeastern", "boston", "America/New_York", "rough"),
    ("ava brooks", "ava", "colorado", "boulder", "America/Denver", "good"),
]

# All dates are relative to today so the demo keeps working.
# With the default 14-day goal: under 10.5 days is on_track, up to 14 is due_soon, over 14 is drifting.
INTERACTIONS = [
    ("dani", "sam", "call", 2, "Caught up about finals"),          # on_track (close)
    ("dani", "dani", "visit", 40, "Thanksgiving dinner"),          # older, doesn't change dani's 2 days
    ("theo", "theo", "text", 5, None),                             # on_track
    ("sofia", "sam", "other", 8, "Played online chess"),           # on_track
    ("maya", "maya", "facetime", 11, None),                        # due_soon (approaching goal)
    ("kenji", "sam", "call", 25, None),                            # due_soon (30-day goal)
    ("jordan", "sam", "text", 21, "Sent the road trip playlist"),  # drifting
    ("priya", "priya", "visit", 35, "Visited over fall break"),    # drifting (far)
    # ava: no interactions
]

# (creator, friend, title, days from today or None for no date)
PLANS = [
    ("sam", "dani", "dinner at the diner", 5),
    ("maya", "sam", "movie night", None),
    ("sam", "priya", "coffee catch-up", -10),  # already passed, hidden from the dashboard
]

# (user, first day home, last day home), in days from today
HOME_DATES = [
    ("sam", 14, 30),
    ("dani", 18, 25),    # overlaps sam for 8 days
    ("jordan", 28, 40),  # overlaps sam for 3 days
    ("maya", 40, 50),    # no overlap
    ("zach", 15, 20),    # overlaps, but zach's request is still pending
]

CATALOG = [
    ("music", "blonde", "frank ocean"),
    ("music", "SOS", "sza"),
    ("book", "tomorrow, and tomorrow, and tomorrow", "gabrielle zevin"),
    ("book", "normal people", "sally rooney"),
    ("game", "hades", "supergiant games"),
    ("game", "stardew valley", "concernedape"),
    ("show", "the bear", "fx"),
    ("show", "severance", "apple tv+"),
]

SHELF = [
    ("sam", 0, "lately", 3),
    ("sam", 4, "all-time", 60),
    ("dani", 1, "lately", 1),
    ("maya", 2, "lately", 2),
    ("theo", 5, "lately", 4),
    ("sofia", 6, "lately", 1),
    ("jordan", 7, "all-time", 10),
    ("priya", 3, "lately", 6),
]

REPLIES = [
    ("dani", "sam", 0, "this album got me through finals", 1),
    ("maya", "sam", 0, "pink + white forever", 0),
    ("sam", "dani", 1, "kill bill on repeat", 0),
]

SENDS = [
    ("theo", "sam", 4, "you'd love this", 1),
    ("sofia", "sam", 6, "watch episode 7", 2),
    ("sam", "dani", 2, "read this over break", 5),
]

GROUP = ("the group chat", ["sam", "dani", "maya", "theo", "sofia"])

PROMPTS = [
    ("what are you listening to this week", 0, ["dani", "maya"]),
    ("describe your room right now", 1, ["sam", "dani", "theo", "sofia"]),
    ("what did you eat today", 2, ["maya", "theo", "sam"]),
    ("best thing that happened this month", 3, ["dani", "sofia", "maya"]),
]

PITCHES = {"sam": 262, "dani": 330, "maya": 392, "theo": 440, "sofia": 523}


def write_clip(name, pitch):
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    rate = 8000
    frames = b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * pitch * i / rate))) for i in range(rate * 3))
    with wave.open(os.path.join(UPLOAD_DIR, name), "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(rate)
        clip.writeframes(frames)
    return "/uploads/" + name


def seed_content(users, now):
    catalog = []
    for index, (kind, title, subtitle) in enumerate(CATALOG):
        row = Catalog(kind=kind, source="seed", source_id=str(index), title=title, subtitle=subtitle)
        db.session.add(row)
        catalog.append(row)
    db.session.flush()

    items = {}
    for username, index, shelf, days_ago in SHELF:
        item = Item(user_id=users[username].id, shelf=shelf, catalog_id=catalog[index].id)
        item.timestamp = now - days_ago * DAY
        db.session.add(item)
        items[(username, index)] = item
    db.session.flush()

    for sender, owner, index, text, days_ago in REPLIES:
        reply = Reply(item_id=items[(owner, index)].id, sender_id=users[sender].id, text=text)
        reply.timestamp = now - days_ago * DAY - 3600
        db.session.add(reply)
        db.session.flush()
        log_event(users[sender].id, users[owner].id, "reply", reply.id).timestamp = reply.timestamp

    for sender, receiver, index, note, days_ago in SENDS:
        send = Send(sender_id=users[sender].id, receiver_id=users[receiver].id, catalog_id=catalog[index].id, note=note)
        send.timestamp = now - days_ago * DAY
        db.session.add(send)

    name, members = GROUP
    group = Group(name=name, timezone="America/New_York")
    group.members.extend(users[username] for username in members)
    db.session.add(group)
    db.session.flush()

    for text, weeks_ago, answerers in PROMPTS:
        prompt = Prompt(group_id=group.id, text=text, week_start=this_week() - datetime.timedelta(weeks=weeks_ago))
        db.session.add(prompt)
        db.session.flush()
        for order, username in enumerate(answerers):
            answer = Answer(
                prompt_id=prompt.id,
                user_id=users[username].id,
                audio_url=write_clip("seed-%d-%s.wav" % (prompt.id, username), PITCHES[username]),
            )
            answer.timestamp = now - weeks_ago * 7 * DAY - (len(answerers) - order) * 3600
            db.session.add(answer)


def seed():
    random.seed(7)
    now = int(time.time())
    db.drop_all()
    db.create_all()

    me = User(name="sam rivera", username="sam", password="orbit123", college="cornell", city="ithaca", timezone="America/New_York")
    me.mood = "okay"
    me.mood_updated_at = now
    db.session.add(me)

    friends = []
    for name, username, college, city, timezone, mood in FRIENDS:
        friend = User(name=name, username=username, password="orbit123", college=college, city=city, timezone=timezone)
        friend.mood = mood
        friend.mood_updated_at = now - random.randint(0, 3) * 86400
        friends.append(friend)
    zach = User(name="zach lam", username="zach", password="orbit123", college="nyu", city="new york", timezone="America/New_York")
    db.session.add_all(friends + [zach])
    db.session.commit()

    friendships = {}
    for friend in friends:
        friendship = Friendship(sender_id=me.id, receiver_id=friend.id)
        friendship.accepted = True
        friendship.timestamp = now - 120 * DAY
        db.session.add(friendship)
        friendships[friend.username] = friendship
    # ava is a new friend with no interactions yet.
    friendships["ava"].timestamp = now - 3 * DAY
    # kenji has a longer check-in goal.
    friendships["kenji"].check_in_days = 30
    db.session.add(Friendship(sender_id=zach.id, receiver_id=me.id))

    for friend in friends[:7]:
        for _ in range(random.randint(1, 6)):
            actor, target = random.choice([(me, friend), (friend, me)])
            event = log_event(actor.id, target.id, "pulse", None)
            event.timestamp = now - random.randint(0, 14 * 86400)
    db.session.commit()

    users = {user.username: user for user in friends + [me, zach]}

    # (friend, who logged it, type, days ago, note). Only these count toward orbit,
    # since the seed has no verdicts or pair-question answers.
    for username, logger, interaction_type, days_ago, note in INTERACTIONS:
        db.session.add(Interaction(
            friendship_id=friendships[username].id,
            logger_id=users[logger].id,
            type=interaction_type,
            note=note,
            occurred_at=now - days_ago * DAY,
        ))

    today = datetime.date.today()
    for creator, friend, title, days_away in PLANS:
        date = today + datetime.timedelta(days=days_away) if days_away is not None else None
        plan = Plan(creator_id=users[creator].id, friend_id=users[friend].id, title=title, date=date)
        db.session.add(plan)
        db.session.flush()
        log_event(users[creator].id, users[friend].id, "plan", plan.id)

    for username, start, end in HOME_DATES:
        db.session.add(HomeDate(
            user_id=users[username].id,
            start_date=today + datetime.timedelta(days=start),
            end_date=today + datetime.timedelta(days=end),
        ))

    seed_content(users, now)
    db.session.commit()


if __name__ == "__main__":
    with app.app_context():
        seed()
