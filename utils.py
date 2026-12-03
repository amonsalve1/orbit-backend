import datetime
import json
from functools import wraps

from flask import request

from db import db, User, Event, Friendship


def success_response(data, code=200):
    return json.dumps(data), code


def failure_response(message, code=404):
    return json.dumps({"error": message}), code


def extract_token(request):
    auth_header = request.headers.get("Authorization")
    if auth_header is None:
        return None
    token = auth_header.replace("Bearer", "").strip()
    if not token:
        return None
    return token


def require_user(route):
    @wraps(route)
    def wrapper(*args, **kwargs):
        session_token = extract_token(request)
        if session_token is None:
            return failure_response("Missing session token", 401)
        user = User.query.filter_by(session_token=session_token).first()
        if user is None or not user.verify_session_token(session_token):
            return failure_response("Invalid session token", 401)
        return route(user, *args, **kwargs)

    return wrapper


def pair_key(user_a_id, user_b_id):
    return "%d:%d" % (min(user_a_id, user_b_id), max(user_a_id, user_b_id))


def log_event(actor_id, target_id, kind, ref_id):
    event = Event(
        actor_id=actor_id,
        target_id=target_id,
        pair_key=pair_key(actor_id, target_id),
        kind=kind,
        ref_id=ref_id,
    )
    db.session.add(event)
    return event


def find_friendship(user_a_id, user_b_id):
    return Friendship.query.filter(
        db.or_(
            db.and_(Friendship.sender_id == user_a_id, Friendship.receiver_id == user_b_id),
            db.and_(Friendship.sender_id == user_b_id, Friendship.receiver_id == user_a_id),
        ),
        Friendship.accepted.isnot(False),
    ).first()


def are_friends(user_a_id, user_b_id):
    friendship = find_friendship(user_a_id, user_b_id)
    return friendship is not None and friendship.accepted is True


def parse_date(value):
    """Turns an ISO 8601 string like "2026-12-20" into a date, or None if it is not valid."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        return None


def overlap(user_a, user_b):
    today = datetime.date.today()
    best = None
    for a in user_a.home_dates:
        for b in user_b.home_dates:
            start = max(a.start_date, b.start_date)
            end = min(a.end_date, b.end_date)
            if start <= end and end >= today and (best is None or start < best[0]):
                best = (start, end)
    if best is None:
        return None
    return {
        "start": best[0].isoformat(),
        "end": best[1].isoformat(),
        "days": (best[1] - best[0]).days + 1,
    }
