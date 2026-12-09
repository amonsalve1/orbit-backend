"""Every table in the app. Each model has serialize(), and models nested inside others use simple_serialize()."""

import datetime
import hashlib
import os
import time

import bcrypt
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

memberships = db.Table(
    "memberships",
    db.Model.metadata,
    db.Column("group_id", db.Integer, db.ForeignKey("groups.id")),
    db.Column("user_id", db.Integer, db.ForeignKey("users.id")),
)


class User(db.Model):
    """Someone with an account. Holds their profile, password digest and session tokens."""
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String, nullable=False)
    username = db.Column(db.String, nullable=False, unique=True)
    password_digest = db.Column(db.String, nullable=False)
    college = db.Column(db.String)
    city = db.Column(db.String)
    timezone = db.Column(db.String)
    mood = db.Column(db.String)
    mood_updated_at = db.Column(db.Integer)
    avatar_url = db.Column(db.String)
    session_token = db.Column(db.String, unique=True)
    session_expiration = db.Column(db.DateTime)
    refresh_token = db.Column(db.String, unique=True)
    push_token = db.Column(db.String)
    last_feed_at = db.Column(db.Integer)
    items = db.relationship("Item", cascade="delete")
    home_dates = db.relationship("HomeDate", cascade="delete")
    groups = db.relationship("Group", secondary=memberships, back_populates="members")

    def __init__(self, **kwargs):
        self.name = kwargs.get("name")
        self.username = kwargs.get("username")
        self.password_digest = bcrypt.hashpw(kwargs.get("password").encode("utf8"), bcrypt.gensalt(rounds=13)).decode("utf8")
        self.college = kwargs.get("college")
        self.city = kwargs.get("city")
        self.timezone = kwargs.get("timezone")
        self.renew_session()

    def _urlsafe_base_64(self):
        return hashlib.sha1(os.urandom(64)).hexdigest()

    def renew_session(self):
        """Gives the user a new session token that lasts a day, and a new refresh token."""
        self.session_token = self._urlsafe_base_64()
        self.session_expiration = datetime.datetime.now() + datetime.timedelta(days=1)
        self.refresh_token = self._urlsafe_base_64()

    def verify_password(self, password):
        return bcrypt.checkpw(password.encode("utf8"), self.password_digest.encode("utf8"))

    def verify_session_token(self, session_token):
        """True if the token matches and hasn't expired."""
        return session_token == self.session_token and datetime.datetime.now() < self.session_expiration

    def verify_refresh_token(self, refresh_token):
        return refresh_token == self.refresh_token

    def session_serialize(self):
        """The user plus their tokens. Returned when you sign up, log in or refresh."""
        return {
            "user": self.serialize(),
            "session_token": self.session_token,
            "session_expiration": int(self.session_expiration.timestamp()),
            "refresh_token": self.refresh_token,
        }

    def serialize(self):
        return {
            "id": self.id,
            "name": self.name,
            "username": self.username,
            "college": self.college,
            "city": self.city,
            "timezone": self.timezone,
            "mood": self.mood,
            "avatar_url": self.avatar_url,
        }

    def simple_serialize(self):
        return {
            "id": self.id,
            "name": self.name,
            "username": self.username,
            "avatar_url": self.avatar_url,
        }


class Friendship(db.Model):
    """A friend request between two users. accepted is None while pending, then True or False.
    check_in_days is the goal for how often to connect, None means the default of 14."""
    __tablename__ = "friendships"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    accepted = db.Column(db.Boolean)
    timestamp = db.Column(db.Integer, nullable=False)
    check_in_days = db.Column(db.Integer)
    sender = db.relationship("User", foreign_keys=[sender_id])
    receiver = db.relationship("User", foreign_keys=[receiver_id])
    interactions = db.relationship("Interaction", cascade="delete")

    def __init__(self, **kwargs):
        self.sender_id = kwargs.get("sender_id")
        self.receiver_id = kwargs.get("receiver_id")
        self.timestamp = int(time.time())

    def serialize(self):
        return {
            "id": self.id,
            "sender": self.sender.simple_serialize(),
            "receiver": self.receiver.simple_serialize(),
            "accepted": self.accepted,
            "timestamp": self.timestamp,
            "check_in_days": self.check_in_days,
        }


class Interaction(db.Model):
    """A call, text or hangout one friend logged. Counts as connecting for both of you."""
    __tablename__ = "interactions"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    friendship_id = db.Column(db.Integer, db.ForeignKey("friendships.id"), nullable=False)
    logger_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    type = db.Column(db.String, nullable=False)
    note = db.Column(db.String)
    occurred_at = db.Column(db.Integer, nullable=False)
    logger = db.relationship("User")

    def __init__(self, **kwargs):
        self.friendship_id = kwargs.get("friendship_id")
        self.logger_id = kwargs.get("logger_id")
        self.type = kwargs.get("type")
        self.note = kwargs.get("note")
        self.occurred_at = kwargs.get("occurred_at")

    def serialize(self):
        occurred = datetime.datetime.fromtimestamp(self.occurred_at, datetime.timezone.utc)
        return {
            "id": self.id,
            "friendship_id": self.friendship_id,
            "logger": self.logger.simple_serialize(),
            "type": self.type,
            "note": self.note,
            "occurred_at": occurred.isoformat(),
        }


class Event(db.Model):
    """A log of something one friend did with another, keyed by pair_key.
    The orbit reads verdict and answer events to find when you last connected."""
    __tablename__ = "events"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    target_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    pair_key = db.Column(db.String, nullable=False, index=True)
    kind = db.Column(db.String, nullable=False)
    ref_id = db.Column(db.Integer)
    timestamp = db.Column(db.Integer, nullable=False)

    def __init__(self, **kwargs):
        self.actor_id = kwargs.get("actor_id")
        self.target_id = kwargs.get("target_id")
        self.pair_key = kwargs.get("pair_key")
        self.kind = kwargs.get("kind")
        self.ref_id = kwargs.get("ref_id")
        self.timestamp = int(time.time())

    def serialize(self):
        return {
            "id": self.id,
            "actor_id": self.actor_id,
            "target_id": self.target_id,
            "kind": self.kind,
            "ref_id": self.ref_id,
            "timestamp": self.timestamp,
        }


class HomeDate(db.Model):
    """A date range when a user is home."""
    __tablename__ = "home_dates"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)

    def __init__(self, **kwargs):
        self.user_id = kwargs.get("user_id")
        self.start_date = kwargs.get("start_date")
        self.end_date = kwargs.get("end_date")

    def serialize(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
        }


class Plan(db.Model):
    """A plan between the person who made it and one friend. The date is optional."""
    __tablename__ = "plans"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    creator_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    friend_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String, nullable=False)
    date = db.Column(db.Date)
    creator = db.relationship("User", foreign_keys=[creator_id])
    friend = db.relationship("User", foreign_keys=[friend_id])

    def __init__(self, **kwargs):
        self.creator_id = kwargs.get("creator_id")
        self.friend_id = kwargs.get("friend_id")
        self.title = kwargs.get("title")
        self.date = kwargs.get("date")

    def serialize(self):
        return {
            "id": self.id,
            "creator": self.creator.simple_serialize(),
            "friend": self.friend.simple_serialize(),
            "title": self.title,
            "date": self.date.isoformat() if self.date else None,
        }


class Catalog(db.Model):
    """One song, book, game or show from an outside catalog, shared by everyone.
    Unique on source and source_id, so the same song found twice is one row."""
    __tablename__ = "catalog"
    __table_args__ = (db.UniqueConstraint("source", "source_id"),)
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    kind = db.Column(db.String, nullable=False)
    source = db.Column(db.String, nullable=False)
    source_id = db.Column(db.String, nullable=False)
    title = db.Column(db.String, nullable=False)
    subtitle = db.Column(db.String)
    image_url = db.Column(db.String)

    def __init__(self, **kwargs):
        self.kind = kwargs.get("kind")
        self.source = kwargs.get("source")
        self.source_id = kwargs.get("source_id")
        self.title = kwargs.get("title")
        self.subtitle = kwargs.get("subtitle")
        self.image_url = kwargs.get("image_url")

    def serialize(self):
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "subtitle": self.subtitle,
            "image_url": self.image_url,
        }


class SearchCache(db.Model):
    """Remembers which catalog rows a search returned, by kind and normalised query."""
    __tablename__ = "search_cache"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    kind = db.Column(db.String, nullable=False)
    query = db.Column(db.String, nullable=False)
    result_ids = db.Column(db.JSON, nullable=False)
    fetched_at = db.Column(db.Integer, nullable=False)

    def __init__(self, **kwargs):
        self.kind = kwargs.get("kind")
        self.query = kwargs.get("query")
        self.result_ids = kwargs.get("result_ids")
        self.fetched_at = int(time.time())

    def serialize(self):
        return {
            "id": self.id,
            "kind": self.kind,
            "query": self.query,
            "result_ids": self.result_ids,
            "fetched_at": self.fetched_at,
        }


class Item(db.Model):
    """A catalog row on someone's shelf."""
    __tablename__ = "items"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    shelf = db.Column(db.String, nullable=False)
    catalog_id = db.Column(db.Integer, db.ForeignKey("catalog.id"), nullable=False)
    timestamp = db.Column(db.Integer, nullable=False)
    catalog = db.relationship("Catalog")
    replies = db.relationship("Reply", cascade="delete")

    def __init__(self, **kwargs):
        self.user_id = kwargs.get("user_id")
        self.shelf = kwargs.get("shelf")
        self.catalog_id = kwargs.get("catalog_id")
        self.timestamp = int(time.time())

    def serialize(self):
        return {
            "id": self.id,
            "shelf": self.shelf,
            "item": self.catalog.serialize(),
            "timestamp": self.timestamp,
        }


class Reply(db.Model):
    """A friend's reply to an item on your shelf."""
    __tablename__ = "replies"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    item_id = db.Column(db.Integer, db.ForeignKey("items.id"), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    text = db.Column(db.String, nullable=False)
    timestamp = db.Column(db.Integer, nullable=False)
    sender = db.relationship("User")

    def __init__(self, **kwargs):
        self.item_id = kwargs.get("item_id")
        self.sender_id = kwargs.get("sender_id")
        self.text = kwargs.get("text")
        self.timestamp = int(time.time())

    def serialize(self):
        return {
            "id": self.id,
            "item_id": self.item_id,
            "sender": self.sender.simple_serialize(),
            "text": self.text,
            "timestamp": self.timestamp,
        }


class Send(db.Model):
    """A capsule: a catalog row sent to a friend with a note. verdict is None until they react."""
    __tablename__ = "sends"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    catalog_id = db.Column(db.Integer, db.ForeignKey("catalog.id"), nullable=False)
    note = db.Column(db.String)
    verdict = db.Column(db.String)
    timestamp = db.Column(db.Integer, nullable=False)
    sender = db.relationship("User", foreign_keys=[sender_id])
    receiver = db.relationship("User", foreign_keys=[receiver_id])
    catalog = db.relationship("Catalog")

    def __init__(self, **kwargs):
        self.sender_id = kwargs.get("sender_id")
        self.receiver_id = kwargs.get("receiver_id")
        self.catalog_id = kwargs.get("catalog_id")
        self.note = kwargs.get("note")
        self.timestamp = int(time.time())

    def serialize(self, viewer_id):
        """Hides the note from the receiver until they give a verdict. The sender always sees it."""
        locked = viewer_id != self.sender_id and self.verdict is None
        return {
            "id": self.id,
            "sender": self.sender.simple_serialize(),
            "receiver": self.receiver.simple_serialize(),
            "item": self.catalog.serialize(),
            "note": None if locked else self.note,
            "locked": locked,
            "verdict": self.verdict,
            "timestamp": self.timestamp,
        }


class Question(db.Model):
    """A question for one pair of friends, with up to two answers."""
    __tablename__ = "questions"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    pair_key = db.Column(db.String, nullable=False, index=True)
    text = db.Column(db.String, nullable=False)
    answers = db.relationship("QuestionAnswer", cascade="delete")

    def __init__(self, **kwargs):
        self.pair_key = kwargs.get("pair_key")
        self.text = kwargs.get("text")

    def serialize(self, viewer_id):
        """Your answer is mine, theirs stays None until you've answered too."""
        mine = None
        theirs = None
        for answer in self.answers:
            if answer.user_id == viewer_id:
                mine = answer.text
            else:
                theirs = answer.text
        return {
            "id": self.id,
            "text": self.text,
            "mine": mine,
            "theirs": theirs if mine is not None else None,
        }


class QuestionAnswer(db.Model):
    """One person's answer to a pair question."""
    __tablename__ = "question_answers"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    question_id = db.Column(db.Integer, db.ForeignKey("questions.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    text = db.Column(db.String, nullable=False)

    def __init__(self, **kwargs):
        self.question_id = kwargs.get("question_id")
        self.user_id = kwargs.get("user_id")
        self.text = kwargs.get("text")

    def serialize(self):
        return {
            "id": self.id,
            "question_id": self.question_id,
            "user_id": self.user_id,
            "text": self.text,
        }


class Group(db.Model):
    """A group of friends. Members are linked through the memberships table."""
    __tablename__ = "groups"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String, nullable=False)
    timezone = db.Column(db.String)
    members = db.relationship("User", secondary=memberships, back_populates="groups")
    prompts = db.relationship("Prompt", cascade="delete")

    def __init__(self, **kwargs):
        self.name = kwargs.get("name")
        self.timezone = kwargs.get("timezone")

    def serialize(self):
        return {
            "id": self.id,
            "name": self.name,
            "timezone": self.timezone,
            "members": [m.simple_serialize() for m in self.members],
        }


class Prompt(db.Model):
    """A group's prompt for one week. week_start is the Monday of that week."""
    __tablename__ = "prompts"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    group_id = db.Column(db.Integer, db.ForeignKey("groups.id"), nullable=False)
    text = db.Column(db.String, nullable=False)
    week_start = db.Column(db.Date, nullable=False)
    answers = db.relationship("Answer", cascade="delete")
    episode = db.relationship("Episode", uselist=False, cascade="delete")

    def __init__(self, **kwargs):
        self.group_id = kwargs.get("group_id")
        self.text = kwargs.get("text")
        self.week_start = kwargs.get("week_start")

    def serialize(self):
        return {
            "id": self.id,
            "group_id": self.group_id,
            "text": self.text,
            "week_start": self.week_start.isoformat(),
            "answers": [a.serialize() for a in self.answers],
        }


class Answer(db.Model):
    """One member's photo and/or voice answer to a prompt. One per person per prompt."""
    __tablename__ = "answers"
    __table_args__ = (db.UniqueConstraint("prompt_id", "user_id"),)
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    prompt_id = db.Column(db.Integer, db.ForeignKey("prompts.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    photo_url = db.Column(db.String)
    audio_url = db.Column(db.String)
    timestamp = db.Column(db.Integer, nullable=False)
    user = db.relationship("User")

    def __init__(self, **kwargs):
        self.prompt_id = kwargs.get("prompt_id")
        self.user_id = kwargs.get("user_id")
        self.photo_url = kwargs.get("photo_url")
        self.audio_url = kwargs.get("audio_url")
        self.timestamp = int(time.time())

    def serialize(self):
        return {
            "id": self.id,
            "prompt_id": self.prompt_id,
            "user": self.user.simple_serialize(),
            "photo_url": self.photo_url,
            "audio_url": self.audio_url,
            "timestamp": self.timestamp,
        }


class Episode(db.Model):
    """The stitched audio for a past week's prompt."""
    __tablename__ = "episodes"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    prompt_id = db.Column(db.Integer, db.ForeignKey("prompts.id"), nullable=False, unique=True)
    audio_url = db.Column(db.String, nullable=False)
    duration = db.Column(db.Integer)

    def __init__(self, **kwargs):
        self.prompt_id = kwargs.get("prompt_id")
        self.audio_url = kwargs.get("audio_url")
        self.duration = kwargs.get("duration")

    def serialize(self):
        return {
            "id": self.id,
            "prompt_id": self.prompt_id,
            "audio_url": self.audio_url,
            "duration": self.duration,
        }
