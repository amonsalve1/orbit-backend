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
    seen = last_seen.get(user_id)
    return seen is not None and time.time() - seen < HERE_SECONDS


def friend_ids(user_id):
    friendships = Friendship.query.filter(
        db.or_(Friendship.sender_id == user_id, Friendship.receiver_id == user_id),
        Friendship.accepted == True,
    ).all()
    return [f.receiver_id if f.sender_id == user_id else f.sender_id for f in friendships]


def announce(user_id, here):
    for friend_id in friend_ids(user_id):
        socketio.emit("presence", {"user_id": user_id, "here": here}, to=str(friend_id))


def mark_seen(user_id):
    was_here = user_id in last_seen
    last_seen[user_id] = time.time()
    if not was_here:
        announce(user_id, True)


def expire():
    for user_id in list(last_seen):
        if not is_here(user_id) and last_seen.pop(user_id, None) is not None:
            announce(user_id, False)


def sweep(app):
    while True:
        socketio.sleep(15)
        with app.app_context():
            expire()


@socketio.on("connect")
def connect(auth):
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
    user_id = sid_users.get(request.sid)
    if user_id is not None:
        mark_seen(user_id)


@socketio.on("disconnect")
def disconnect(reason=None):
    user_id = sid_users.pop(request.sid, None)
    if user_id is None or user_id in sid_users.values():
        return
    if last_seen.pop(user_id, None) is not None:
        announce(user_id, False)


@socketio.on("pulse")
def pulse(data=None):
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
