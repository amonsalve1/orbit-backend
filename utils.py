"""Helpers shared by the routes: responses, auth, friendships, events and dates."""

import datetime
import json
from functools import wraps

from flask import request

from db import db, User, Event, Friendship


def success_response(data, code=200):
    """Returns data as JSON with a status code."""
    return json.dumps(data), code


def failure_response(message, code=404):
    """Returns {"error": message} with a status code, 404 by default."""
    return json.dumps({"error": message}), code


def get_json_body():
    """Returns the request body as a dict, or None if it is not a JSON object like {"key": "value"}."""
    try:
        body = json.loads(request.data)
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    return body


def is_id(value):
    """True if value is a whole number that could be a database id. True/False don't count,
    and neither do numbers too big for SQLite to store."""
    return isinstance(value, int) and not isinstance(value, bool) and 0 < value < 2**63


def extract_token(request):
    """Returns the token from an "Authorization: Bearer <token>" header, or None."""
    auth_header = request.headers.get("Authorization")
    if auth_header is None:
        return None
    token = auth_header.replace("Bearer", "").strip()
    if not token:
        return None
    return token


def require_user(route):
    """Decorator for routes that need you logged in. Looks up the session token and passes the
    user in as the first argument, or returns 401 before the route runs."""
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
    """Returns a key for two users that is the same either way round, like "3:7"."""
    return "%d:%d" % (min(user_a_id, user_b_id), max(user_a_id, user_b_id))


def log_event(actor_id, target_id, kind, ref_id):
    """Adds an event for two users to the session. The caller commits."""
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
    """Returns the friendship between two users in either direction, pending or accepted.
    Declined requests are ignored."""
    return Friendship.query.filter(
        db.or_(
            db.and_(Friendship.sender_id == user_a_id, Friendship.receiver_id == user_b_id),
            db.and_(Friendship.sender_id == user_b_id, Friendship.receiver_id == user_a_id),
        ),
        Friendship.accepted.isnot(False),
    ).first()


def are_friends(user_a_id, user_b_id):
    """True if two users have an accepted friendship."""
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


def parse_timestamp(value):
    """Turns an ISO 8601 string like "2026-12-03T10:00:00" into a Unix timestamp, or None if it is not valid.
    Times without a timezone are treated as UTC."""
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.datetime.fromisoformat(value)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return int(moment.timestamp())


def accepted_friendships(user_id):
    """Returns every accepted friendship the user is part of."""
    return Friendship.query.filter(
        db.or_(Friendship.sender_id == user_id, Friendship.receiver_id == user_id),
        Friendship.accepted == True,
    ).all()


def friendship_error(user, friendship):
    """Returns an error response if the user can't use this friendship, otherwise None."""
    if friendship is None:
        return failure_response("Friendship not found")
    if user.id not in (friendship.sender_id, friendship.receiver_id):
        return failure_response("Not your friendship", 403)
    if friendship.accepted is not True:
        return failure_response("Friendship not accepted", 403)
    return None


def overlap(user_a, user_b):
    """Returns the soonest upcoming window when both users are home, or None."""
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
