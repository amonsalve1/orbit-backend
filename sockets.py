"""Presence and pulses over Socket.IO.

Who is here lives in memory, so gunicorn has to run a single worker."""

import time

from flask import current_app, request
from flask_socketio import SocketIO, ConnectionRefusedError, join_room

from db import db, User, Friendship
from utils import are_friends, log_event

socketio = SocketIO()

HERE_SECONDS = 45
last_seen = {}
sid_users = {}
sweeper = None


def is_here(user_id):
    """True if the user sent a heartbeat in the last 45 seconds."""
    seen = last_seen.get(user_id)
    return seen is not None and time.time() - seen < HERE_SECONDS


def friend_ids(user_id):
    """Returns the ids of the user's accepted friends."""
    friendships = Friendship.query.filter(
        db.or_(Friendship.sender_id == user_id, Friendship.receiver_id == user_id),
        Friendship.accepted == True,
    ).all()
    return [f.receiver_id if f.sender_id == user_id else f.sender_id for f in friendships]


def announce(user_id, here):
    """Tells every friend of the user whether they are here. Each user has a room named after their id."""
    for friend_id in friend_ids(user_id):
        socketio.emit("presence", {"user_id": user_id, "here": here}, to=str(friend_id))


def mark_seen(user_id):
    """Records a heartbeat. Announces the user only when they weren't already here."""
    was_here = user_id in last_seen
    last_seen[user_id] = time.time()
    if not was_here:
        announce(user_id, True)


def expire():
    """Drops anyone who has gone quiet and tells their friends they left."""
    for user_id in list(last_seen):
        if not is_here(user_id) and last_seen.pop(user_id, None) is not None:
            announce(user_id, False)


def sweep(app):
    """Background task that runs expire() every 15 seconds."""
    while True:
        socketio.sleep(15)
        with app.app_context():
            expire()


@socketio.on("connect")
def connect(auth):
    """Accepts a socket only with a valid session token, then joins the user's room.
    Starts the sweep the first time anyone connects."""
    global sweeper
    token = (auth or {}).get("token")
    user = User.query.filter_by(session_token=token).first() if token else None
    if user is None or not user.verify_session_token(token):
        raise ConnectionRefusedError("Invalid session token")
    sid_users[request.sid] = user.id
    join_room(str(user.id))
    mark_seen(user.id)
    if sweeper is None:
        sweeper = socketio.start_background_task(sweep, current_app._get_current_object())


@socketio.on("heartbeat")
def heartbeat():
    """The apps send this every so often to stay marked as here."""
    user_id = sid_users.get(request.sid)
    if user_id is not None:
        mark_seen(user_id)


@socketio.on("disconnect")
def disconnect(reason=None):
    """Marks the user gone, unless they still have another device connected."""
    user_id = sid_users.pop(request.sid, None)
    if user_id is None or user_id in sid_users.values():
        return
    if last_seen.pop(user_id, None) is not None:
        announce(user_id, False)


@socketio.on("pulse")
def pulse(data=None):
    """Sends a friend a quick "thinking of you". Logged as a pulse event, which doesn't move
    anyone closer in the orbit. Returns an error dict to the sender instead of raising."""
    user_id = sid_users[request.sid]
    to = (data or {}).get("to")
    if to is None:
        return {"error": "Missing to"}
    receiver = User.query.filter_by(id=to).first()
    if receiver is None:
        return {"error": "User not found"}
    if not are_friends(user_id, receiver.id):
        return {"error": "Not friends"}
    user = User.query.filter_by(id=user_id).first()
    log_event(user_id, receiver.id, "pulse", None)
    db.session.commit()
    socketio.emit("pulse", {"from": user.simple_serialize()}, to=str(receiver.id))
    return {"to": receiver.id}
