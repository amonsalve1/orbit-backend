"""Works out which ring each friend is on and how far they've drifted."""

import datetime
import time

from flask import Blueprint

from db import db, Event, Friendship, Interaction, Question
from utils import success_response, failure_response, require_user, pair_key, accepted_friendships, friendship_error, get_json_body

orbit_bp = Blueprint("orbit", __name__)

DEFAULT_CHECK_IN_DAYS = 14

# Events that need both friends to take part. Plans and pulses are made by one
# person, so they don't count.
MEANINGFUL_EVENTS = ["verdict", "answer"]


def last_connected(friendship):
    """Returns the Unix timestamp of the most recent meaningful interaction, or None if there is none."""
    latest = None

    key = pair_key(friendship.sender_id, friendship.receiver_id)
    events = Event.query.filter(Event.pair_key == key, Event.kind.in_(MEANINGFUL_EVENTS)).all()
    for event in events:
        if event.kind == "answer":
            # One answer alone is hidden from the friend. It only counts once both have answered.
            question = Question.query.filter_by(id=event.ref_id).first()
            if question is None or len(question.answers) < 2:
                continue
        if latest is None or event.timestamp > latest:
            latest = event.timestamp

    interaction = (
        Interaction.query.filter_by(friendship_id=friendship.id)
        .order_by(Interaction.occurred_at.desc())
        .first()
    )
    if interaction is not None and (latest is None or interaction.occurred_at > latest):
        latest = interaction.occurred_at

    return latest


def connection(friendship):
    """Returns (last connected time, whether you've ever connected, days since).
    Every screen that shows a ring goes through this."""
    latest = last_connected(friendship)
    has_interacted = latest is not None
    if not has_interacted:
        # No interactions yet, so count from when the friendship started.
        latest = friendship.timestamp
    days_since = max(0, (int(time.time()) - latest) // 86400)
    return latest, has_interacted, days_since


def ring(days_since):
    """Inner for 3 days or fewer, middle for 9 or fewer, outer after that."""
    if days_since <= 3:
        return "inner"
    if days_since <= 9:
        return "middle"
    return "outer"


def orbit_entry(user, friendship):
    """One friend on the orbit, with their ring and how they're doing against the check-in goal."""
    friend = friendship.receiver if friendship.sender_id == user.id else friendship.sender
    check_in_days = friendship.check_in_days or DEFAULT_CHECK_IN_DAYS

    latest, has_interacted, days_since = connection(friendship)
    overdue_by = max(0, days_since - check_in_days)
    drift_score = days_since / check_in_days

    if days_since > check_in_days:
        status = "drifting"
    elif days_since >= 0.75 * check_in_days:
        status = "due_soon"
    else:
        status = "on_track"

    return {
        "friendship_id": friendship.id,
        "friend_id": friend.id,
        "name": friend.name,
        "username": friend.username,
        "mood": friend.mood,
        "last_connected": datetime.datetime.fromtimestamp(latest, datetime.timezone.utc).isoformat(),
        "has_interacted": has_interacted,
        "days_since": days_since,
        "ring": ring(days_since),
        "check_in_days": check_in_days,
        "overdue_by": overdue_by,
        "drift_score": round(drift_score, 2),
        "status": status,
    }


def build_orbit(user):
    """All accepted friends with their drift info, farthest away first."""
    entries = [orbit_entry(user, friendship) for friendship in accepted_friendships(user.id)]
    entries.sort(key=lambda entry: (-entry["drift_score"], entry["name"]))
    return entries


@orbit_bp.route("/api/orbit/", methods=["GET"])
@require_user
def get_orbit(user):
    """Returns everyone on your orbit, most drifted first."""
    return success_response({"friends": build_orbit(user)})


@orbit_bp.route("/api/friendships/<int:friendship_id>/", methods=["PATCH"])
@require_user
def update_check_in_goal(user, friendship_id):
    """Sets how often you want to connect with this friend, from 1 to 365 days."""
    friendship = Friendship.query.filter_by(id=friendship_id).first()
    error = friendship_error(user, friendship)
    if error is not None:
        return error
    body = get_json_body()
    if body is None:
        return failure_response("Request body must be a JSON object", 400)
    check_in_days = body.get("check_in_days")
    # bool is a subclass of int in Python, so rule out true/false explicitly.
    if not isinstance(check_in_days, int) or isinstance(check_in_days, bool):
        return failure_response("check_in_days must be a whole number from 1 to 365", 400)
    if check_in_days < 1 or check_in_days > 365:
        return failure_response("check_in_days must be a whole number from 1 to 365", 400)
    friendship.check_in_days = check_in_days
    db.session.commit()
    return success_response(friendship.serialize())
