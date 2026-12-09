"""When you're home, and when that overlaps with your friends."""

from flask import Blueprint

from db import db, User, HomeDate
from utils import success_response, failure_response, require_user, parse_date, overlap, accepted_friendships, get_json_body

home_dates_bp = Blueprint("home_dates", __name__)


@home_dates_bp.route("/api/home-dates/", methods=["GET"])
@require_user
def get_home_dates(user):
    """Returns your home dates, earliest first."""
    home_dates = HomeDate.query.filter_by(user_id=user.id).order_by(HomeDate.start_date).all()
    return success_response({"home_dates": [h.serialize() for h in home_dates]})


@home_dates_bp.route("/api/home-dates/", methods=["POST"])
@require_user
def create_home_date(user):
    """Adds a range when you're home. 409 if you already have the same range."""
    body = get_json_body()
    if body is None:
        return failure_response("Request body must be a JSON object", 400)
    if body.get("start_date") is None:
        return failure_response("Missing start_date", 400)
    if body.get("end_date") is None:
        return failure_response("Missing end_date", 400)
    start_date = parse_date(body.get("start_date"))
    end_date = parse_date(body.get("end_date"))
    if start_date is None or end_date is None:
        return failure_response("Invalid date, use YYYY-MM-DD", 400)
    if start_date > end_date:
        return failure_response("start_date must be on or before end_date", 400)
    existing = HomeDate.query.filter_by(user_id=user.id, start_date=start_date, end_date=end_date).first()
    if existing is not None:
        return failure_response("Home date already exists", 409)
    home_date = HomeDate(user_id=user.id, start_date=start_date, end_date=end_date)
    db.session.add(home_date)
    db.session.commit()
    return success_response(home_date.serialize(), 201)


@home_dates_bp.route("/api/home-dates/<int:home_date_id>/", methods=["PATCH"])
@require_user
def update_home_date(user, home_date_id):
    """Changes the start or end of a home date."""
    home_date = HomeDate.query.filter_by(id=home_date_id).first()
    if home_date is None:
        return failure_response("Home date not found")
    if home_date.user_id != user.id:
        return failure_response("Not your home date", 403)
    body = get_json_body()
    if body is None:
        return failure_response("Request body must be a JSON object", 400)
    # Start from the current dates and replace whichever ones were sent.
    start_date = home_date.start_date
    end_date = home_date.end_date
    if "start_date" in body:
        start_date = parse_date(body.get("start_date"))
    if "end_date" in body:
        end_date = parse_date(body.get("end_date"))
    if start_date is None or end_date is None:
        return failure_response("Invalid date, use YYYY-MM-DD", 400)
    if start_date > end_date:
        return failure_response("start_date must be on or before end_date", 400)
    home_date.start_date = start_date
    home_date.end_date = end_date
    db.session.commit()
    return success_response(home_date.serialize())


@home_dates_bp.route("/api/home-dates/<int:home_date_id>/", methods=["DELETE"])
@require_user
def delete_home_date(user, home_date_id):
    """Deletes a home date and returns it."""
    home_date = HomeDate.query.filter_by(id=home_date_id).first()
    if home_date is None:
        return failure_response("Home date not found")
    if home_date.user_id != user.id:
        return failure_response("Not your home date", 403)
    data = home_date.serialize()
    db.session.delete(home_date)
    db.session.commit()
    return success_response(data)


def friend_overlaps(user):
    """The soonest upcoming home-date overlap with each accepted friend, soonest first."""
    friendships = accepted_friendships(user.id)
    friend_ids = [f.receiver_id if f.sender_id == user.id else f.sender_id for f in friendships]
    friends = User.query.filter(User.id.in_(friend_ids)).all()

    overlaps = []
    for friend in friends:
        # overlap() finds the soonest upcoming window when you are both home
        result = overlap(user, friend)
        if result is not None:
            overlaps.append({
                "friend": friend.simple_serialize(),
                "start_date": result["start"],
                "end_date": result["end"],
                "days": result["days"],
            })
    overlaps.sort(key=lambda o: o["start_date"])
    return overlaps


@home_dates_bp.route("/api/overlaps/", methods=["GET"])
@require_user
def get_overlaps(user):
    """Returns the friends you'll be home at the same time as."""
    return success_response({"overlaps": friend_overlaps(user)})
