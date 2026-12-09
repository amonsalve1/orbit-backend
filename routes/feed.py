"""Catch up: what your friends did since you last looked."""

import time

from flask import Blueprint

from db import db, User, Item, Reply, Send
from utils import success_response, require_user, accepted_friendships

feed_bp = Blueprint("feed", __name__)


@feed_bp.route("/api/feed/", methods=["GET"])
@require_user
def get_feed(user):
    """Returns what happened since you last marked the feed seen, newest first: new shelf items
    from friends, replies to your items, and capsules sent to you."""
    since = user.last_feed_at or 0
    friend_ids = [f.receiver_id if f.sender_id == user.id else f.sender_id for f in accepted_friendships(user.id)]
    friends = {friend.id: friend for friend in User.query.filter(User.id.in_(friend_ids)).all()}

    feed = []
    items = Item.query.filter(Item.user_id.in_(friend_ids), Item.timestamp > since).all()
    for item in items:
        feed.append({
            "kind": "item",
            "timestamp": item.timestamp,
            "user": friends[item.user_id].simple_serialize(),
            "item": item.serialize(),
        })

    replies = (
        Reply.query.join(Item, Reply.item_id == Item.id)
        .filter(Item.user_id == user.id, Reply.sender_id.in_(friend_ids), Reply.timestamp > since)
        .all()
    )
    for reply in replies:
        feed.append({
            "kind": "reply",
            "timestamp": reply.timestamp,
            "reply": reply.serialize(),
            "item": Item.query.filter_by(id=reply.item_id).first().serialize(),
        })

    sends = Send.query.filter(Send.receiver_id == user.id, Send.timestamp > since).all()
    for send in sends:
        feed.append({"kind": "send", "timestamp": send.timestamp, "send": send.serialize(user.id)})

    feed.sort(key=lambda entry: entry["timestamp"], reverse=True)
    return success_response({"last_feed_at": user.last_feed_at, "feed": feed})


@feed_bp.route("/api/feed/seen/", methods=["POST"])
@require_user
def mark_feed_seen(user):
    """Marks the feed as seen now, which also clears has_new on the friends list."""
    user.last_feed_at = int(time.time())
    db.session.commit()
    return success_response({"last_feed_at": user.last_feed_at})
