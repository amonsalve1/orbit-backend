"""Groups and their weekly prompts."""

import datetime
import json

from flask import Blueprint, request

from db import db, User, Group, Prompt
from utils import success_response, failure_response, require_user, are_friends

groups_bp = Blueprint("groups", __name__)


def this_week():
    """Returns the Monday of the current week. Prompts are grouped by it."""
    today = datetime.date.today()
    return today - datetime.timedelta(days=today.weekday())


@groups_bp.route("/api/groups/", methods=["POST"])
@require_user
def create_group(user):
    """Makes a group with you as the first member."""
    body = json.loads(request.data)
    name = body.get("name")
    if name is None:
        return failure_response("Missing name", 400)
    group = Group(name=name, timezone=body.get("timezone"))
    group.members.append(user)
    db.session.add(group)
    db.session.commit()
    return success_response(group.serialize(), 201)


@groups_bp.route("/api/groups/", methods=["GET"])
@require_user
def get_groups(user):
    """Returns the groups you're in."""
    return success_response({"groups": [group.serialize() for group in user.groups]})


@groups_bp.route("/api/groups/<int:group_id>/members/", methods=["POST"])
@require_user
def add_member(user, group_id):
    """Adds one of your friends to a group you're in, by username."""
    group = Group.query.filter_by(id=group_id).first()
    if group is None:
        return failure_response("Group not found")
    if user not in group.members:
        return failure_response("Not your group", 403)
    body = json.loads(request.data)
    username = body.get("username")
    if username is None:
        return failure_response("Missing username", 400)
    member = User.query.filter_by(username=username).first()
    if member is None:
        return failure_response("User not found")
    if member in group.members:
        return failure_response("Already a member", 403)
    if not are_friends(user.id, member.id):
        return failure_response("Not friends", 403)
    group.members.append(member)
    db.session.commit()
    return success_response(group.serialize(), 201)


@groups_bp.route("/api/groups/<int:group_id>/prompts/", methods=["POST"])
@require_user
def create_prompt(user, group_id):
    """Sets this week's prompt for the group. One per week."""
    group = Group.query.filter_by(id=group_id).first()
    if group is None:
        return failure_response("Group not found")
    if user not in group.members:
        return failure_response("Not your group", 403)
    body = json.loads(request.data)
    text = body.get("text")
    if text is None:
        return failure_response("Missing text", 400)
    week_start = this_week()
    if Prompt.query.filter_by(group_id=group.id, week_start=week_start).first() is not None:
        return failure_response("Prompt already set this week", 403)
    prompt = Prompt(group_id=group.id, text=text, week_start=week_start)
    db.session.add(prompt)
    db.session.commit()
    return success_response(prompt.serialize(), 201)


@groups_bp.route("/api/groups/<int:group_id>/prompts/", methods=["GET"])
@require_user
def get_prompts(user, group_id):
    """Returns every prompt in the group with its answers, newest week first.
    All answers come back; the apps blur them until you've answered."""
    group = Group.query.filter_by(id=group_id).first()
    if group is None:
        return failure_response("Group not found")
    if user not in group.members:
        return failure_response("Not your group", 403)
    prompts = Prompt.query.filter_by(group_id=group.id).order_by(Prompt.week_start.desc()).all()
    return success_response({"prompts": [prompt.serialize() for prompt in prompts]})
