"""Replying to something on a friend's shelf."""

import json

from flask import Blueprint, request

from db import db, Item, Reply
from utils import success_response, failure_response, require_user, are_friends, log_event

replies_bp = Blueprint("replies", __name__)


@replies_bp.route("/api/shelf/<int:item_id>/replies/", methods=["POST"])
@require_user
def reply_to_item(user, item_id):
    """Replies to something on a friend's shelf. You can't reply to your own."""
    item = Item.query.filter_by(id=item_id).first()
    if item is None:
        return failure_response("Shelf item not found")
    if item.user_id == user.id:
        return failure_response("Your own item", 403)
    if not are_friends(user.id, item.user_id):
        return failure_response("Not friends", 403)
    body = json.loads(request.data)
    text = body.get("text")
    if text is None:
        return failure_response("Missing text", 400)
    reply = Reply(item_id=item.id, sender_id=user.id, text=text)
    db.session.add(reply)
    db.session.flush()
    log_event(user.id, item.user_id, "reply", reply.id)
    db.session.commit()
    return success_response(reply.serialize(), 201)
