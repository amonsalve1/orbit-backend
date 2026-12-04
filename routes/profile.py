import json
import time

from flask import Blueprint, request

from db import db, User, Interaction
from routes.answers import PHOTO_TYPES, extension
from services.storage import save
from utils import success_response, failure_response, require_user, find_friendship, log_event

profile_bp = Blueprint("profile", __name__)

CHECKIN_METHODS = ["call", "facetime", "in person", "other", "text", "visit"]


@profile_bp.route("/api/me/", methods=["GET"])
@require_user
def get_me(user):
    return success_response(user.serialize())


@profile_bp.route("/api/me/", methods=["POST"])
@require_user
def update_me(user):
    body = json.loads(request.data)
    fields = ["name", "city", "timezone"]
    if all(body.get(field) is None for field in fields):
        return failure_response("Missing name, city or timezone", 400)
    for field in fields:
        if body.get(field) is not None:
            setattr(user, field, body.get(field))
    db.session.commit()
    return success_response(user.serialize())


@profile_bp.route("/api/me/mood/", methods=["POST"])
@require_user
def update_mood(user):
    body = json.loads(request.data)
    mood = body.get("mood")
    if mood is None:
        return failure_response("Missing mood", 400)
    user.mood = mood
    user.mood_updated_at = int(time.time())
    db.session.commit()
    return success_response(user.serialize())


@profile_bp.route("/api/me/photo/", methods=["POST"])
@require_user
def update_photo(user):
    photo = request.files.get("photo")
    if photo is None:
        return failure_response("Missing photo", 400)
    photo_ext = extension(photo, PHOTO_TYPES)
    if photo_ext is None:
        return failure_response("Bad photo type", 400)
    user.avatar_url = save(photo, photo_ext)
    db.session.commit()
    return success_response(user.serialize())


@profile_bp.route("/api/checkins/", methods=["POST"])
@require_user
def check_in(user):
    body = json.loads(request.data)
    friend_id = body.get("friend_id")
    if friend_id is None:
        return failure_response("Missing friend_id", 400)
    friend = User.query.filter_by(id=friend_id).first()
    if friend is None:
        return failure_response("User not found")
    friendship = find_friendship(user.id, friend.id)
    if friendship is None or not friendship.accepted:
        return failure_response("Not friends", 403)
    how = body.get("how")
    if how is None:
        return failure_response("Missing how", 400)
    if how not in CHECKIN_METHODS:
        return failure_response("Bad how", 400)
    interaction = Interaction(friendship_id=friendship.id, logger_id=user.id, type=how, occurred_at=int(time.time()))
    db.session.add(interaction)
    db.session.flush()
    log_event(user.id, friend.id, "checkin", interaction.id)
    db.session.commit()
    return success_response({"friend_id": friend.id, "signal_days": 0}, 201)
