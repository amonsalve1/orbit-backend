import glob
import os
import random
import shutil
import sys
import time

from app import app
from db import db, User, Friendship, Interaction, Catalog, Item
from services.search import PROVIDERS, is_configured
from services.storage import UPLOAD_DIR
from utils import log_event

DAY = 86400
PASSWORD = "orbit123"
ME = "selena"
PHOTO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed_photos")

# Set ORBIT_OLD_MOODS=1 if the app still only knows good, okay, quiet and rough.
OLD_MOODS = {"hyped": "good", "okay": "okay", "cozy": "good", "calm": "quiet", "locked in": "okay",
             "nostalgic": "quiet", "proud": "good", "excited": "good"}

# (name, username, city, timezone, mood)
PEOPLE = [
    ("selena chen", "selena", "ithaca", "America/New_York", "nostalgic"),
    ("connie liu", "connie", "tokyo", "Asia/Tokyo", "hyped"),
    ("mabel qiu", "mabel", "san francisco", "America/Los_Angeles", "excited"),
    ("alyssa wang", "alyssa", "seattle", "America/Los_Angeles", "calm"),
    ("amy yang", "amy", "austin", "America/Chicago", "locked in"),
    ("chris voon", "chris", "chicago", "America/Chicago", "okay"),
    ("wyatt cox", "wyatt", "madison", "America/Chicago", "cozy"),
    ("ethan g.r. lee", "ethan", "new york", "America/New_York", "proud"),
]

# username: [(kind, title, subtitle, shelf)]. The first item of each kind is the all-time pick.
SHELVES = {
    "connie": [
        ("game", "Genshin Impact", "HoYoverse", "all-time"),
        ("game", "Honkai: Star Rail", "HoYoverse", "lately"),
        ("game", "Zenless Zone Zero", "HoYoverse", "lately"),
        ("game", "Danganronpa: Trigger Happy Havoc", "Spike Chunsoft", "all-time"),
        ("show", "Frieren: Beyond Journey's End", "series", "lately"),
        ("show", "Jujutsu Kaisen", "series", "all-time"),
        ("show", "Spy x Family", "series", "lately"),
        ("show", "Oshi no Ko", "series", "lately"),
        ("music", "Idol", "YOASOBI", "all-time"),
        ("music", "KICK BACK", "Kenshi Yonezu", "lately"),
        ("music", "Usseewa", "Ado", "lately"),
        ("music", "unravel", "TK from Ling tosite sigure", "all-time"),
        ("book", "Chainsaw Man, Vol. 1", "Tatsuki Fujimoto", "lately"),
        ("book", "Solo Leveling, Vol. 1", "Chugong", "lately"),
    ],
    "chris": [
        ("music", "Not Like Us", "Kendrick Lamar", "lately"),
        ("music", "SICKO MODE", "Travis Scott", "all-time"),
        ("music", "No Role Modelz", "J. Cole", "all-time"),
        ("music", "Passionfruit", "Drake", "lately"),
        ("game", "NBA 2K25", "2K", "all-time"),
        ("game", "Fortnite", "Epic Games", "lately"),
        ("show", "The Last Dance", "series", "all-time"),
        ("show", "Atlanta", "series", "lately"),
        ("book", "The Mamba Mentality", "Kobe Bryant", "all-time"),
        ("book", "Shoe Dog", "Phil Knight", "lately"),
    ],
    "wyatt": [
        ("music", "Something in the Orange", "Zach Bryan", "all-time"),
        ("music", "Whiskey Glasses", "Morgan Wallen", "lately"),
        ("music", "Fast Car", "Luke Combs", "lately"),
        ("music", "Tennessee Whiskey", "Chris Stapleton", "all-time"),
        ("show", "Yellowstone", "series", "all-time"),
        ("show", "Friday Night Lights", "series", "lately"),
        ("game", "Farming Simulator 25", "GIANTS Software", "all-time"),
        ("game", "theHunter: Call of the Wild", "Expansive Worlds", "lately"),
        ("game", "Madden NFL 25", "EA Sports", "lately"),
        ("book", "Hatchet", "Gary Paulsen", "all-time"),
        ("book", "Where the Crawdads Sing", "Delia Owens", "lately"),
    ],
    "alyssa": [
        ("show", "Ronja, the Robber's Daughter", "series", "all-time"),
        ("show", "Natsume's Book of Friends", "series", "all-time"),
        ("show", "Laid-Back Camp", "series", "lately"),
        ("show", "Violet Evergarden", "series", "lately"),
        ("music", "One Summer's Day", "Joe Hisaishi", "all-time"),
        ("music", "Merry-Go-Round of Life", "Joe Hisaishi", "lately"),
        ("music", "Path of the Wind", "Joe Hisaishi", "lately"),
        ("game", "Ni no Kuni: Wrath of the White Witch", "Level-5", "all-time"),
        ("game", "Animal Crossing: New Horizons", "Nintendo", "lately"),
        ("game", "Spiritfarer", "Thunder Lotus", "lately"),
        ("book", "Howl's Moving Castle", "Diana Wynne Jones", "all-time"),
        ("book", "Kiki's Delivery Service", "Eiko Kadono", "lately"),
        ("book", "The Little Prince", "Antoine de Saint-Exupery", "lately"),
    ],
    "amy": [
        ("game", "Minecraft", "Mojang", "all-time"),
        ("game", "Terraria", "Re-Logic", "lately"),
        ("game", "Stardew Valley", "ConcernedApe", "lately"),
        ("game", "Among Us", "Innersloth", "lately"),
        ("music", "Sweden", "C418", "all-time"),
        ("music", "Wet Hands", "C418", "lately"),
        ("music", "Pigstep", "Lena Raine", "lately"),
        ("show", "Cyberpunk: Edgerunners", "series", "lately"),
        ("show", "Avatar: The Last Airbender", "series", "all-time"),
        ("show", "Arcane", "series", "lately"),
        ("book", "The Art of War", "Sun Tzu", "all-time"),
        ("book", "Minecraft: The Island", "Max Brooks", "lately"),
    ],
    "selena": [
        ("music", "From the Start", "Laufey", "lately"),
        ("music", "Bags", "Clairo", "all-time"),
        ("music", "Glue Song", "beabadoobee", "lately"),
        ("show", "Gilmore Girls", "series", "all-time"),
        ("show", "Normal People", "series", "lately"),
        ("game", "Stardew Valley", "ConcernedApe", "all-time"),
        ("game", "It Takes Two", "Hazelight", "lately"),
        ("book", "Tomorrow, and Tomorrow, and Tomorrow", "Gabrielle Zevin", "all-time"),
        ("book", "Normal People", "Sally Rooney", "lately"),
        ("book", "The Secret History", "Donna Tartt", "lately"),
    ],
    "ethan": [
        ("music", "Fly Me to the Moon", "Frank Sinatra", "all-time"),
        ("music", "Get Lucky", "Daft Punk", "lately"),
        ("music", "Take Five", "The Dave Brubeck Quartet", "lately"),
        ("show", "Suits", "series", "all-time"),
        ("show", "Succession", "series", "lately"),
        ("show", "Severance", "series", "lately"),
        ("game", "Sid Meier's Civilization VI", "Firaxis", "all-time"),
        ("game", "Rocket League", "Psyonix", "lately"),
        ("book", "Dune", "Frank Herbert", "all-time"),
        ("book", "Atomic Habits", "James Clear", "lately"),
    ],
    "mabel": [
        ("music", "Espresso", "Sabrina Carpenter", "lately"),
        ("music", "Good Luck, Babe!", "Chappell Roan", "lately"),
        ("music", "Cruel Summer", "Taylor Swift", "all-time"),
        ("show", "The Great British Bake Off", "series", "all-time"),
        ("show", "Bridgerton", "series", "lately"),
        ("game", "Mario Kart 8 Deluxe", "Nintendo", "all-time"),
        ("game", "Overcooked! 2", "Team17", "lately"),
        ("game", "The Sims 4", "Maxis", "lately"),
        ("book", "The Seven Husbands of Evelyn Hugo", "Taylor Jenkins Reid", "lately"),
        ("book", "Pride and Prejudice", "Jane Austen", "all-time"),
    ],
}

# (friend, who logged it, type, days ago, note). These set the rings for the demo account.
INTERACTIONS = [
    ("connie", "selena", "facetime", 1, "she pulled a five star on the call"),
    ("mabel", "mabel", "call", 2, "birthday planning"),
    ("alyssa", "selena", "text", 5, "sent totoro stickers"),
    ("amy", "amy", "other", 7, "bedwars. we lost"),
    ("chris", "selena", "text", 8, "he replied 'bet'"),
    ("wyatt", "wyatt", "call", 12, "the packers lost. long call"),
    ("ethan", "selena", "text", 21, None),
]

art_off = set()
catalog_rows = {}


def find_catalog(kind, title, subtitle):
    """Returns a catalog row for the title, with cover art when the provider can be reached."""
    key = (kind, title.lower())
    if key in catalog_rows:
        return catalog_rows[key]
    row = None
    if os.environ.get("ORBIT_SEED_ART") != "0" and kind not in art_off and is_configured(kind):
        try:
            results = PROVIDERS[kind]("%s %s" % (title, subtitle) if kind in ("music", "book") else title)
            row = results[0] if results else None
            if kind == "music":
                time.sleep(3.2)  # the iTunes search API allows about 20 calls a minute
        except Exception as error:
            print("no cover art for %s (%s)" % (kind, error.__class__.__name__))
            db.session.rollback()
            art_off.add(kind)
    if row is None:
        row = Catalog(kind=kind, source="seed", source_id="%s-%s" % (kind, title.lower()), title=title, subtitle=subtitle)
        db.session.add(row)
    db.session.flush()
    print("%-5s %-40s -> %s" % (kind, title, row.title))
    catalog_rows[key] = row
    return row


def copy_photo(name):
    """Copies seed_photos/<name>.png (or .jpg) into uploads and returns its url, or None."""
    for path in glob.glob(os.path.join(PHOTO_DIR, name + ".*")):
        extension = os.path.splitext(path)[1].lower()
        if extension in (".png", ".jpg", ".jpeg"):
            os.makedirs(UPLOAD_DIR, exist_ok=True)
            filename = "seed-%s%s" % (name, extension)
            shutil.copyfile(path, os.path.join(UPLOAD_DIR, filename))
            return "/uploads/" + filename
    return None


def seed():
    random.seed(7)
    now = int(time.time())
    old_moods = os.environ.get("ORBIT_OLD_MOODS") == "1"
    db.drop_all()
    db.create_all()

    users = {}
    for name, username, city, timezone, mood in PEOPLE:
        user = User(name=name, username=username, password=PASSWORD, college="cornell", city=city, timezone=timezone)
        user.mood = OLD_MOODS[mood] if old_moods else mood
        user.mood_updated_at = now - random.randint(0, 2) * DAY
        user.avatar_url = copy_photo(username)
        db.session.add(user)
        users[username] = user
    guest = User(name="anatoli monsalve", username="anatoli", password=PASSWORD, college="cornell", city="ithaca", timezone="America/New_York")
    guest.avatar_url = copy_photo("anatoli")
    db.session.add(guest)
    db.session.commit()

    me = users[ME]
    names = [username for _, username, _, _, _ in PEOPLE]
    friendships = {}
    for index, first in enumerate(names):
        for second in names[index + 1:]:
            friendship = Friendship(sender_id=users[first].id, receiver_id=users[second].id)
            friendship.accepted = True
            friendship.timestamp = now - 120 * DAY
            db.session.add(friendship)
            friendships[(first, second)] = friendship
            friendships[(second, first)] = friendship
    db.session.add(Friendship(sender_id=guest.id, receiver_id=me.id))
    db.session.commit()

    for username, logger, kind, days_ago, note in INTERACTIONS:
        db.session.add(Interaction(
            friendship_id=friendships[(ME, username)].id,
            logger_id=users[logger].id,
            type=kind,
            note=note,
            occurred_at=now - days_ago * DAY,
        ))
    # Everyone else has talked to each other at some point in the last three weeks.
    for index, first in enumerate(names):
        for second in names[index + 1:]:
            if ME in (first, second):
                continue
            db.session.add(Interaction(
                friendship_id=friendships[(first, second)].id,
                logger_id=users[first].id,
                type=random.choice(["call", "text", "facetime"]),
                note=None,
                occurred_at=now - random.randint(0, 20) * DAY,
            ))
    for username in names:
        if username == ME:
            continue
        for _ in range(random.randint(1, 5)):
            actor, target = random.choice([(me, users[username]), (users[username], me)])
            log_event(actor.id, target.id, "pulse", None).timestamp = now - random.randint(0, 14 * DAY)

    items = {}
    for username, shelf in SHELVES.items():
        for position, (kind, title, subtitle, shelf_name) in enumerate(shelf):
            item = Item(user_id=users[username].id, shelf=shelf_name, catalog_id=find_catalog(kind, title, subtitle).id)
            item.timestamp = now - (position * 2 + random.randint(0, 2)) * DAY - random.randint(0, 20) * 3600
            db.session.add(item)
            items[(username, title)] = item
    db.session.flush()

    db.session.commit()
    missing = [username for username in names if users[username].avatar_url is None]
    print("seeded %d people, %d shelf items. log in as %s / %s" % (len(names), len(items), ME, PASSWORD))
    if missing:
        print("no photo found for: %s (add seed_photos/<username>.png and run again)" % ", ".join(missing))


if __name__ == "__main__":
    with app.app_context():
        db.engine.echo = False
        seed()
        sys.exit(0)
