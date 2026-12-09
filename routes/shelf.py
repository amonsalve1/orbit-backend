"""Your shelf of songs, books, games and shows."""

from flask import Blueprint

from db import db, Catalog, Item
from utils import success_response, failure_response, require_user, get_json_body, is_id

shelf_bp = Blueprint("shelf", __name__)


@shelf_bp.route("/api/shelf/", methods=["GET"])
@require_user
def get_shelf(user):
    """Returns your shelf, newest first."""
    items = Item.query.filter_by(user_id=user.id).order_by(Item.timestamp.desc()).all()
    return success_response({"items": [item.serialize() for item in items]})


@shelf_bp.route("/api/shelf/", methods=["POST"])
@require_user
def add_to_shelf(user):
    """Puts a catalog row on your shelf. 409 if it's already there."""
    body = get_json_body()
    if body is None:
        return failure_response("Request body must be a JSON object", 400)
    catalog_id = body.get("catalog_id")
    shelf = body.get("shelf")
    if not is_id(catalog_id):
        return failure_response("Missing or invalid catalog_id", 400)
    if not isinstance(shelf, str) or not shelf.strip():
        return failure_response("Missing shelf", 400)
    catalog = Catalog.query.filter_by(id=catalog_id).first()
    if catalog is None:
        return failure_response("Catalog item not found")
    if Item.query.filter_by(user_id=user.id, catalog_id=catalog.id).first() is not None:
        return failure_response("Already on your shelf", 409)
    item = Item(user_id=user.id, shelf=shelf.strip(), catalog_id=catalog.id)
    db.session.add(item)
    db.session.commit()
    return success_response(item.serialize(), 201)


@shelf_bp.route("/api/shelf/<int:item_id>/", methods=["PATCH"])
@require_user
def update_shelf_item(user, item_id):
    """Moves an item to a different shelf."""
    item = Item.query.filter_by(id=item_id).first()
    if item is None:
        return failure_response("Shelf item not found")
    if item.user_id != user.id:
        return failure_response("Not your shelf item", 403)
    body = get_json_body()
    if body is None:
        return failure_response("Request body must be a JSON object", 400)
    shelf = body.get("shelf")
    if not isinstance(shelf, str) or not shelf.strip():
        return failure_response("Missing shelf", 400)
    item.shelf = shelf.strip()
    db.session.commit()
    return success_response(item.serialize())


@shelf_bp.route("/api/shelf/<int:item_id>/", methods=["DELETE"])
@require_user
def remove_from_shelf(user, item_id):
    """Removes an item from your shelf and returns it."""
    item = Item.query.filter_by(id=item_id).first()
    if item is None:
        return failure_response("Shelf item not found")
    if item.user_id != user.id:
        return failure_response("Not your shelf item", 403)
    data = item.serialize()
    db.session.delete(item)
    db.session.commit()
    return success_response(data)
