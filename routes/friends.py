import json

from flask import Blueprint, request

from db import db, User, Friendship
from utils import success_response, failure_response, require_user

friends_bp = Blueprint("friends", __name__)


def find_friendship(user_a_id, user_b_id):
    return Friendship.query.filter(
        db.or_(
            db.and_(Friendship.sender_id == user_a_id, Friendship.receiver_id == user_b_id),
            db.and_(Friendship.sender_id == user_b_id, Friendship.receiver_id == user_a_id),
        ),
        Friendship.accepted.isnot(False),
    ).first()


@friends_bp.route("/api/friends/", methods=["POST"])
@require_user
def send_friend_request(user):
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
    friendship = find_friendship(user.id, friend_id)
    if friendship is None or not friendship.accepted:
        return failure_response("Friend not found")
    data = friendship.serialize()
    db.session.delete(friendship)
    db.session.commit()
    return success_response(data)
