"""Photo and voice answers to a group prompt, and serving uploaded files."""

import os

from flask import Blueprint, request, send_from_directory

from db import db, Group, Prompt, Answer
from routes.groups import this_week
from services.storage import UPLOAD_DIR, save
from utils import success_response, failure_response, require_user

answers_bp = Blueprint("answers", __name__)

PHOTO_TYPES = [".jpg", ".jpeg", ".png", ".heic"]
AUDIO_TYPES = [".m4a", ".mp3", ".wav", ".aac"]


def extension(file, allowed):
    """Returns the file's extension if it's allowed, otherwise None."""
    ext = os.path.splitext(file.filename or "")[1].lower()
    return ext if ext in allowed else None


@answers_bp.route("/api/prompts/<int:prompt_id>/answers/", methods=["POST"])
@require_user
def answer_prompt(user, prompt_id):
    """Answers this week's prompt with a photo, a voice memo or both, as multipart form data.
    Past weeks are closed, and you can answer once."""
    prompt = Prompt.query.filter_by(id=prompt_id).first()
    if prompt is None:
        return failure_response("Prompt not found")
    group = Group.query.filter_by(id=prompt.group_id).first()
    if user not in group.members:
        return failure_response("Not your group", 403)
    if prompt.week_start != this_week():
        return failure_response("Prompt closed", 403)
    if Answer.query.filter_by(prompt_id=prompt.id, user_id=user.id).first() is not None:
        return failure_response("Already answered", 403)
    photo = request.files.get("photo")
    audio = request.files.get("audio")
    if photo is None and audio is None:
        return failure_response("Missing photo or audio", 400)
    photo_ext = extension(photo, PHOTO_TYPES) if photo is not None else None
    audio_ext = extension(audio, AUDIO_TYPES) if audio is not None else None
    if photo is not None and photo_ext is None:
        return failure_response("Bad photo type", 400)
    if audio is not None and audio_ext is None:
        return failure_response("Bad audio type", 400)
    answer = Answer(
        prompt_id=prompt.id,
        user_id=user.id,
        photo_url=save(photo, photo_ext) if photo is not None else None,
        audio_url=save(audio, audio_ext) if audio is not None else None,
    )
    db.session.add(answer)
    db.session.commit()
    return success_response(answer.serialize(), 201)


@answers_bp.route("/uploads/<name>")
def get_upload(name):
    """Serves an uploaded file."""
    return send_from_directory(UPLOAD_DIR, name)
