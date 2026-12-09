"""Friend requests and the friends list."""

import json

from flask import Blueprint, request

from db import db, User, Friendship, Item, Reply, Send
from routes.orbit import connection, ring
from sockets import is_here
from utils import success_response, failure_response, require_user, find_friendship

friends_bp = Blueprint("friends", __name__)


@friends_bp.route("/api/friends/", methods=["GET"])
@require_user
def get_friends(user):
    """Returns your friends and the requests waiting for you.
    Each friend has their ring, whether they're here now, and has_new if they've done something
    since you last opened the feed."""
    friendships = Friendship.query.filter(
        db.or_(Friendship.sender_id == user.id, Friendship.receiver_id == user.id),
        Friendship.accepted == True,
    ).all()
    friend_ids = [f.receiver_id if f.sender_id == user.id else f.sender_id for f in friendships]
    friends = User.query.filter(User.id.in_(friend_ids)).all()

    friendship_by_friend = {f.receiver_id if f.sender_id == user.id else f.sender_id: f for f in friendships}

    since = user.last_feed_at or 0
    new_items = db.session.query(Item.user_id).filter(Item.user_id.in_(friend_ids), Item.timestamp > since)
    new_sends = db.session.query(Send.sender_id).filter(Send.receiver_id == user.id, Send.timestamp > since)
    new_replies = (
        db.session.query(Reply.sender_id)
        .join(Item, Reply.item_id == Item.id)
        .filter(Item.user_id == user.id, Reply.sender_id.in_(friend_ids), Reply.timestamp > since)
    )
    has_new = {row[0] for row in new_items.union(new_sends, new_replies).all()}

    friends_data = []
    for friend in friends:
        _, _, signal_days = connection(friendship_by_friend[friend.id])
        friends_data.append({
            "id": friend.id,
            "name": friend.name,
            "username": friend.username,
            "city": friend.city,
            "timezone": friend.timezone,
            "mood": friend.mood,
            "avatar_url": friend.avatar_url,
            "signal_days": signal_days,
            "ring": ring(signal_days),
            "here_now": is_here(friend.id),
            "has_new": friend.id in has_new,
        })

    requests = Friendship.query.filter_by(receiver_id=user.id, accepted=None).all()
    requests_data = [{"id": r.id, "sender": r.sender.simple_serialize()} for r in requests]
    return success_response({"friends": friends_data, "requests": requests_data})


@friends_bp.route("/api/friends/", methods=["POST"])
@require_user
def send_friend_request(user):
    """Sends a friend request by username. 403 for yourself or if a request already exists."""
    body = json.loads(request.data)
    username = body.get("username")
    if username is None:
        return failure_response("Missing username", 400)
    receiver = User.query.filter_by(username=username).first()
    if receiver is None:
        return failure_response("User not found")
    if receiver.id == user.id:
        return failure_response("Cannot friend yourself", 403)
    if find_friendship(user.id, receiver.id) is not None:
        return failure_response("Request already exists", 403)
    friendship = Friendship(sender_id=user.id, receiver_id=receiver.id)
    db.session.add(friendship)
    db.session.commit()
    return success_response(friendship.serialize(), 201)


@friends_bp.route("/api/friends/<int:friendship_id>/", methods=["POST"])
@require_user
def answer_friend_request(user, friendship_id):
    """Accepts or declines a request sent to you. It can only be answered once."""
    friendship = Friendship.query.filter_by(id=friendship_id).first()
    if friendship is None:
        return failure_response("Friend request not found")
    if friendship.receiver_id != user.id:
        return failure_response("Not your request", 403)
    if friendship.accepted is not None:
        return failure_response("Request already answered", 403)
    body = json.loads(request.data)
    accepted = body.get("accepted")
    if accepted is None:
        return failure_response("Missing accepted", 400)
    friendship.accepted = accepted
    db.session.commit()
    return success_response(friendship.serialize())


@friends_bp.route("/api/friends/<int:friend_id>/", methods=["DELETE"])
@require_user
def remove_friend(user, friend_id):
    """Removes a friend by their user id and returns the deleted friendship."""
    friendship = find_friendship(user.id, friend_id)
    if friendship is None or not friendship.accepted:
        return failure_response("Friend not found")
    data = friendship.serialize()
    db.session.delete(friendship)
    db.session.commit()
    return success_response(data)
