"""One search route for music, books, games and shows."""

import requests
from flask import Blueprint, request

from services.search import PROVIDERS, search, is_configured
from utils import success_response, failure_response, require_user

search_bp = Blueprint("search", __name__)


@search_bp.route("/api/search/", methods=["GET"])
@require_user
def search_catalog(user):
    """Searches one catalog with ?kind=music|book|game|show&q=...
    503 if that kind has no API key on the server, 502 if the provider fails."""
    kind = request.args.get("kind")
    query = request.args.get("q")
    if kind is None:
        return failure_response("Missing kind", 400)
    if query is None or not query.strip():
        return failure_response("Missing q", 400)
    if kind not in PROVIDERS:
        return failure_response("Invalid kind", 400)
    if not is_configured(kind):
        return failure_response("%s search not configured" % kind.capitalize(), 503)
    try:
        rows = search(kind, query)
    except requests.RequestException:
        return failure_response("Search provider failed", 502)
    return success_response({"results": [row.serialize() for row in rows]})
