import time

from flask import Blueprint

from db import db, User, Event, Item, Send, Plan, Question
from routes.questions import current_question
from sockets import is_here
from utils import success_response, failure_response, require_user, pair_key, are_friends, overlap

pages_bp = Blueprint("pages", __name__)


def build_moons(user, friend, my_items, their_items):
    moons = []
    mine = {}
    for item in my_items:
        mine[item.catalog_id] = max(mine.get(item.catalog_id, 0), item.timestamp)
    shared = {}
    for item in their_items:
        if item.catalog_id in mine:
            timestamp = max(mine[item.catalog_id], item.timestamp)
            if item.catalog_id not in shared or timestamp > shared[item.catalog_id][1]:
                shared[item.catalog_id] = (item.catalog, timestamp)
    for catalog, timestamp in shared.values():
        moons.append({"kind": catalog.kind, "title": catalog.title, "timestamp": timestamp})

    events = (
        Event.query.filter(
            Event.pair_key == pair_key(user.id, friend.id),
            Event.kind.in_(["verdict", "answer", "plan"]),
        )
        .order_by(Event.timestamp)
        .all()
    )
    latest = {}
    for event in events:
        latest[(event.kind, event.ref_id)] = event.timestamp
    for (kind, ref_id), timestamp in latest.items():
        title = None
        if kind == "verdict":
            send = Send.query.filter_by(id=ref_id).first()
            if send is not None:
                title = send.catalog.title
        elif kind == "answer":
            question = Question.query.filter_by(id=ref_id).first()
            if question is not None:
                title = question.text
        else:
            plan = Plan.query.filter_by(id=ref_id).first()
            if plan is not None:
                title = plan.title
        if title is not None:
            moons.append({"kind": kind, "title": title, "timestamp": timestamp})

    moons.sort(key=lambda moon: moon["timestamp"], reverse=True)
    return moons


@pages_bp.route("/api/users/<int:user_id>/", methods=["GET"])
@require_user
def get_friend_page(user, user_id):
    friend = User.query.filter_by(id=user_id).first()
    if friend is None:
        return failure_response("User not found")
    if not are_friends(user.id, friend.id):
        return failure_response("Not friends", 403)

    last = (
        db.session.query(db.func.max(Event.timestamp))
        .filter(Event.pair_key == pair_key(user.id, friend.id))
        .scalar()
    )
    signal_days = (int(time.time()) - last) // 86400 if last is not None else None

    my_items = Item.query.filter_by(user_id=user.id).all()
    their_items = Item.query.filter_by(user_id=friend.id).order_by(Item.timestamp.desc()).all()
    my_catalog_ids = {item.catalog_id for item in my_items}
    shelf = []
    for item in their_items:
        data = item.serialize()
        data["you_both"] = item.catalog_id in my_catalog_ids
        shelf.append(data)

    sends = (
        Send.query.filter(
            db.or_(
                db.and_(Send.sender_id == user.id, Send.receiver_id == friend.id),
                db.and_(Send.sender_id == friend.id, Send.receiver_id == user.id),
            )
        )
        .order_by(Send.timestamp.desc())
        .all()
    )

    question = current_question(user.id, friend.id)
    db.session.commit()

    return success_response({
        "id": friend.id,
        "name": friend.name,
        "city": friend.city,
        "timezone": friend.timezone,
        "mood": friend.mood,
        "avatar_url": friend.avatar_url,
        "signal_days": signal_days,
        "here_now": is_here(friend.id),
        "overlap": overlap(user, friend),
        "shelf": shelf,
        "sends": [send.serialize(user.id) for send in sends],
        "question": question.serialize(user.id),
        "moons": build_moons(user, friend, my_items, their_items),
    })
