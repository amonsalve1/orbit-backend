"""Capsules: something you send a friend with a note they can't read until they react."""

import json

from flask import Blueprint, request

from db import db, User, Catalog, Send
from utils import success_response, failure_response, require_user, are_friends, log_event

sends_bp = Blueprint("sends", __name__)


@sends_bp.route("/api/sends/", methods=["POST"])
@require_user
def create_send(user):
    """Sends a friend a catalog row with a note. The note stays hidden from them until they react."""
    body = json.loads(request.data)
    receiver_id = body.get("receiver_id")
    catalog_id = body.get("catalog_id")
    if receiver_id is None:
        return failure_response("Missing receiver_id", 400)
    if catalog_id is None:
        return failure_response("Missing catalog_id", 400)
    receiver = User.query.filter_by(id=receiver_id).first()
    if receiver is None:
        return failure_response("User not found")
    catalog = Catalog.query.filter_by(id=catalog_id).first()
    if catalog is None:
        return failure_response("Catalog item not found")
    if not are_friends(user.id, receiver.id):
        return failure_response("Not friends", 403)
    note = body.get("note")
    if note is None:
        return failure_response("Missing note", 400)
    send = Send(sender_id=user.id, receiver_id=receiver.id, catalog_id=catalog.id, note=note)
    db.session.add(send)
    db.session.commit()
    return success_response(send.serialize(user.id), 201)


@sends_bp.route("/api/sends/<int:send_id>/verdict/", methods=["POST"])
@require_user
def set_verdict(user, send_id):
    """The receiver reacts to a capsule, once. This unlocks the note and counts as connecting."""
    send = Send.query.filter_by(id=send_id).first()
    if send is None:
        return failure_response("Send not found")
    if send.receiver_id != user.id:
        return failure_response("Only the receiver can set a verdict", 403)
    if send.verdict is not None:
        return failure_response("Verdict already set", 403)
    body = json.loads(request.data)
    verdict = body.get("verdict")
    if verdict is None:
        return failure_response("Missing verdict", 400)
    send.verdict = verdict
    log_event(user.id, send.sender_id, "verdict", send.id)
    db.session.commit()
    return success_response(send.serialize(user.id))
