import datetime
import random
import time

from app import app
from db import db, User, Friendship, Interaction, Plan, HomeDate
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
    db.session.commit()


if __name__ == "__main__":
    with app.app_context():
        seed()
