"""The home screen in one call."""

import datetime

from flask import Blueprint

from db import Friendship
from routes.home_dates import friend_overlaps
from routes.orbit import build_orbit
from routes.plans import plans_for
from utils import success_response, require_user

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/api/dashboard/", methods=["GET"])
@require_user
def get_dashboard(user):
    """Returns the home screen: the orbit, who's drifting, overlaps, upcoming plans and requests."""
    orbit = build_orbit(user)
    # orbit is already sorted by drift score, so drifting stays sorted too.
    drifting = [entry for entry in orbit if entry["status"] == "drifting"]

    # Plans dated today or later, then plans with no date yet. Plans that have passed are left out.
    today = datetime.date.today()
    upcoming_plans = [plan.serialize() for plan in plans_for(user) if plan.date is None or plan.date >= today]

    requests = Friendship.query.filter_by(receiver_id=user.id, accepted=None).all()
    pending_requests = [{"id": r.id, "sender": r.sender.simple_serialize()} for r in requests]

    return success_response({
        "orbit": orbit,
        "drifting": drifting,
        "overlaps": friend_overlaps(user),
        "upcoming_plans": upcoming_plans,
        "pending_requests": pending_requests,
    })
