"""Calls, texts and hangouts you log with a friend."""

import time

from flask import Blueprint

from db import db, Friendship, Interaction
from utils import success_response, failure_response, require_user, friendship_error, parse_timestamp, get_json_body

interactions_bp = Blueprint("interactions", __name__)

INTERACTION_TYPES = ["call", "text", "facetime", "visit", "other"]


@interactions_bp.route("/api/friendships/<int:friendship_id>/interactions/", methods=["POST"])
@require_user
def log_interaction(user, friendship_id):
    """Logs a call, text, facetime, visit or other with a friend. occurred_at defaults to now
    and can't be in the future."""
    friendship = Friendship.query.filter_by(id=friendship_id).first()
    error = friendship_error(user, friendship)
    if error is not None:
        return error
    body = get_json_body()
    if body is None:
        return failure_response("Request body must be a JSON object", 400)
    interaction_type = body.get("type")
    note = body.get("note")
    if interaction_type not in INTERACTION_TYPES:
        return failure_response("type must be one of: " + ", ".join(INTERACTION_TYPES), 400)
    if note is not None and not isinstance(note, str):
        return failure_response("note must be a string", 400)

    now = int(time.time())
    occurred_at = now
    if body.get("occurred_at") is not None:
        occurred_at = parse_timestamp(body.get("occurred_at"))
        if occurred_at is None:
            return failure_response("Invalid occurred_at, use an ISO 8601 date and time", 400)
        if occurred_at > now:
            return failure_response("occurred_at cannot be in the future", 400)

    interaction = Interaction(
        friendship_id=friendship.id,
        logger_id=user.id,
        type=interaction_type,
        note=note,
        occurred_at=occurred_at,
    )
    db.session.add(interaction)
    db.session.commit()
    return success_response(interaction.serialize(), 201)


@interactions_bp.route("/api/friendships/<int:friendship_id>/interactions/", methods=["GET"])
@require_user
def get_interactions(user, friendship_id):
    """Returns everything logged for this friendship, newest first."""
    friendship = Friendship.query.filter_by(id=friendship_id).first()
    error = friendship_error(user, friendship)
    if error is not None:
        return error
    interactions = (
        Interaction.query.filter_by(friendship_id=friendship.id)
        .order_by(Interaction.occurred_at.desc(), Interaction.id.desc())
        .all()
    )
    return success_response({"interactions": [i.serialize() for i in interactions]})


@interactions_bp.route("/api/interactions/<int:interaction_id>/", methods=["DELETE"])
@require_user
def delete_interaction(user, interaction_id):
    """Deletes an interaction. Only the person who logged it can."""
    interaction = Interaction.query.filter_by(id=interaction_id).first()
    if interaction is None:
        return failure_response("Interaction not found")
    if interaction.logger_id != user.id:
        return failure_response("Only the person who logged this can delete it", 403)
    data = interaction.serialize()
    db.session.delete(interaction)
    db.session.commit()
    return success_response(data)
