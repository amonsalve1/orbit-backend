import json
from functools import wraps

from flask import request

from db import User


def success_response(data, code=200):
    return json.dumps(data), code


def failure_response(message, code=404):
    return json.dumps({"error": message}), code


def extract_token(request):
    auth_header = request.headers.get("Authorization")
    if auth_header is None:
        return None
    token = auth_header.replace("Bearer", "").strip()
    if not token:
        return None
    return token


def require_user(route):
    @wraps(route)
    def wrapper(*args, **kwargs):
        session_token = extract_token(request)
        if session_token is None:
            return failure_response("Missing session token", 401)
        user = User.query.filter_by(session_token=session_token).first()
        if user is None or not user.verify_session_token(session_token):
            return failure_response("Invalid session token", 401)
        return route(user, *args, **kwargs)

    return wrapper
