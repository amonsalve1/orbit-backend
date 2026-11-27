import time

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(db.Model):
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
    session_token = db.Column(db.String, unique=True)
    session_expiration = db.Column(db.DateTime)
    refresh_token = db.Column(db.String, unique=True)
    push_token = db.Column(db.String)
    last_feed_at = db.Column(db.Integer)

    def __init__(self, **kwargs):
        self.name = kwargs.get("name")
        self.username = kwargs.get("username")
        self.password_digest = kwargs.get("password_digest")
        self.college = kwargs.get("college")
        self.city = kwargs.get("city")
        self.timezone = kwargs.get("timezone")

    def serialize(self):
        return {
            "id": self.id,
            "name": self.name,
            "username": self.username,
            "college": self.college,
            "city": self.city,
            "timezone": self.timezone,
            "mood": self.mood,
        }

    def simple_serialize(self):
        return {
            "id": self.id,
            "name": self.name,
            "username": self.username,
        }


class Friendship(db.Model):
    __tablename__ = "friendships"
    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    accepted = db.Column(db.Boolean)
    timestamp = db.Column(db.Integer, nullable=False)
    sender = db.relationship("User", foreign_keys=[sender_id])
    receiver = db.relationship("User", foreign_keys=[receiver_id])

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
        }


class Event(db.Model):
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
