import random
import time

from app import app
from db import db, User, Friendship
from utils import log_event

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

    for friend in friends:
        friendship = Friendship(sender_id=me.id, receiver_id=friend.id)
        friendship.accepted = True
        db.session.add(friendship)
    db.session.add(Friendship(sender_id=zach.id, receiver_id=me.id))

    for friend in friends[:7]:
        for _ in range(random.randint(1, 6)):
            actor, target = random.choice([(me, friend), (friend, me)])
            event = log_event(actor.id, target.id, "pulse", None)
            event.timestamp = now - random.randint(0, 14 * 86400)
    db.session.commit()


if __name__ == "__main__":
    with app.app_context():
        seed()
