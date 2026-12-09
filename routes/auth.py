"""Signing up, logging in and refreshing a session."""

import json

from flask import Blueprint, request

from db import db, User
from utils import success_response, failure_response, extract_token

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/api/register/", methods=["POST"])
def register():
    """Creates an account and logs you in. 403 if the username is taken."""
    body = json.loads(request.data)
    name = body.get("name")
    username = body.get("username")
    password = body.get("password")
    if name is None:
        return failure_response("Missing name", 400)
    if username is None:
        return failure_response("Missing username", 400)
    if password is None:
        return failure_response("Missing password", 400)
    if User.query.filter_by(username=username).first() is not None:
        return failure_response("Username taken", 403)
    user = User(
        name=name,
        username=username,
        password=password,
        college=body.get("college"),
        city=body.get("city"),
        timezone=body.get("timezone"),
    )
    db.session.add(user)
    db.session.commit()
    return success_response(user.session_serialize(), 201)


@auth_bp.route("/api/login/", methods=["POST"])
def login():
    """Logs you in with a username and password and returns fresh tokens."""
    body = json.loads(request.data)
    username = body.get("username")
    password = body.get("password")
    if username is None:
        return failure_response("Missing username", 400)
    if password is None:
        return failure_response("Missing password", 400)
    user = User.query.filter_by(username=username).first()
    if user is None or not user.verify_password(password):
        return failure_response("Invalid username or password", 401)
    user.renew_session()
    db.session.commit()
    return success_response(user.session_serialize())


@auth_bp.route("/api/session/", methods=["POST"])
def update_session():
    """Trades a refresh token (sent as the Bearer token) for new session and refresh tokens.
    The apps call this when a request comes back 401."""
    refresh_token = extract_token(request)
    if refresh_token is None:
        return failure_response("Missing refresh token", 401)
    user = User.query.filter_by(refresh_token=refresh_token).first()
    if user is None or not user.verify_refresh_token(refresh_token):
        return failure_response("Invalid refresh token", 401)
    user.renew_session()
    db.session.commit()
    return success_response(user.session_serialize())
