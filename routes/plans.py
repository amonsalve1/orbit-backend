"""Plans with one friend, with or without a date."""

from flask import Blueprint

from db import db, User, Plan
from utils import success_response, failure_response, require_user, are_friends, log_event, parse_date, get_json_body, is_id

plans_bp = Blueprint("plans", __name__)


def other_person(plan, user):
    """Returns the id of the other person on the plan."""
    return plan.friend_id if plan.creator_id == user.id else plan.creator_id


def plans_for(user):
    # Plans with a date come first, soonest first; plans without a date go last.
    return (
        Plan.query.filter(db.or_(Plan.creator_id == user.id, Plan.friend_id == user.id))
        .order_by(Plan.date.is_(None), Plan.date, Plan.id)
        .all()
    )


@plans_bp.route("/api/plans/", methods=["GET"])
@require_user
def get_plans(user):
    """Returns plans you made or were added to."""
    return success_response({"plans": [plan.serialize() for plan in plans_for(user)]})


@plans_bp.route("/api/plans/", methods=["POST"])
@require_user
def create_plan(user):
    """Makes a plan with a friend. The date is optional (YYYY-MM-DD)."""
    body = get_json_body()
    if body is None:
        return failure_response("Request body must be a JSON object", 400)
    friend_id = body.get("friend_id")
    title = body.get("title")
    if not is_id(friend_id):
        return failure_response("Missing or invalid friend_id", 400)
    if not isinstance(title, str) or not title.strip():
        return failure_response("Missing title", 400)
    date = None
    if body.get("date") is not None:
        date = parse_date(body.get("date"))
        if date is None:
            return failure_response("Invalid date, use YYYY-MM-DD", 400)
    friend = User.query.filter_by(id=friend_id).first()
    if friend is None:
        return failure_response("User not found")
    if not are_friends(user.id, friend.id):
        return failure_response("Not friends", 403)
    plan = Plan(creator_id=user.id, friend_id=friend.id, title=title.strip(), date=date)
    db.session.add(plan)
    db.session.flush()
    log_event(user.id, friend.id, "plan", plan.id)
    db.session.commit()
    return success_response(plan.serialize(), 201)


@plans_bp.route("/api/plans/<int:plan_id>/", methods=["PATCH"])
@require_user
def update_plan(user, plan_id):
    """Changes a plan's title or date. Either person on the plan can. Send date as null to clear it."""
    plan = Plan.query.filter_by(id=plan_id).first()
    if plan is None:
        return failure_response("Plan not found")
    if user.id not in (plan.creator_id, plan.friend_id):
        return failure_response("Not your plan", 403)
    body = get_json_body()
    if body is None:
        return failure_response("Request body must be a JSON object", 400)
    if "title" in body:
        title = body.get("title")
        if not isinstance(title, str) or not title.strip():
            return failure_response("Invalid title", 400)
        plan.title = title.strip()
    if "date" in body:
        if body.get("date") is None:
            plan.date = None
        else:
            date = parse_date(body.get("date"))
            if date is None:
                return failure_response("Invalid date, use YYYY-MM-DD", 400)
            plan.date = date
    log_event(user.id, other_person(plan, user), "plan", plan.id)
    db.session.commit()
    return success_response(plan.serialize())


@plans_bp.route("/api/plans/<int:plan_id>/", methods=["DELETE"])
@require_user
def delete_plan(user, plan_id):
    """Deletes a plan and returns it. Either person on the plan can."""
    plan = Plan.query.filter_by(id=plan_id).first()
    if plan is None:
        return failure_response("Plan not found")
    if user.id not in (plan.creator_id, plan.friend_id):
        return failure_response("Not your plan", 403)
    data = plan.serialize()
    db.session.delete(plan)
    db.session.commit()
    return success_response(data)
