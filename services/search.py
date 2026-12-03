import os

import requests

from db import db, Catalog, SearchCache


def upsert_catalog(kind, source, source_id, title, subtitle, image_url):
    row = Catalog.query.filter_by(source=source, source_id=source_id).first()
    if row is None:
        row = Catalog(kind=kind, source=source, source_id=source_id, title=title, subtitle=subtitle, image_url=image_url)
        db.session.add(row)
    else:
        row.title = title
        row.subtitle = subtitle
        row.image_url = image_url
    return row


def search_music(query):
    response = requests.get(
        "https://itunes.apple.com/search",
        params={"term": query, "media": "music", "entity": "song", "limit": 20},
        timeout=10,
    )
    response.raise_for_status()
    rows = []
    for result in response.json()["results"]:
        rows.append(upsert_catalog(
            "music",
            "itunes",
            str(result["trackId"]),
            result["trackName"],
            result["artistName"],
            result.get("artworkUrl100"),
        ))
    return rows


def search_books(query):
    response = requests.get(
        "https://openlibrary.org/search.json",
        params={"q": query, "limit": 20, "fields": "key,title,author_name,cover_i"},
        timeout=10,
    )
    response.raise_for_status()
    rows = []
    for result in response.json()["docs"]:
        cover_id = result.get("cover_i")
        rows.append(upsert_catalog(
            "book",
            "openlibrary",
            result["key"],
            result["title"],
            ", ".join(dict.fromkeys(result.get("author_name", []))) or None,
            "https://covers.openlibrary.org/b/id/%d-M.jpg" % cover_id if cover_id else None,
        ))
    return rows


def search_games(query):
    response = requests.get(
        "https://api.rawg.io/api/games",
        params={"key": os.environ.get("RAWG_API_KEY"), "search": query, "page_size": 20},
        timeout=10,
    )
    response.raise_for_status()
    rows = []
    for result in response.json()["results"]:
        rows.append(upsert_catalog(
            "game",
            "rawg",
            str(result["id"]),
            result["name"],
            (result.get("released") or "")[:4] or None,
            result.get("background_image"),
        ))
    return rows


def search_shows(query):
    response = requests.get(
        "https://api.themoviedb.org/3/search/tv",
        params={"query": query},
        headers={"Authorization": "Bearer %s" % os.environ.get("TMDB_TOKEN")},
        timeout=10,
    )
    response.raise_for_status()
    rows = []
    for result in response.json()["results"]:
        poster_path = result.get("poster_path")
        rows.append(upsert_catalog(
            "show",
            "tmdb",
            str(result["id"]),
            result["name"],
            (result.get("first_air_date") or "")[:4] or None,
            "https://image.tmdb.org/t/p/w500%s" % poster_path if poster_path else None,
        ))
    return rows


PROVIDERS = {"music": search_music, "book": search_books, "game": search_games, "show": search_shows}
API_KEYS = {"game": "RAWG_API_KEY", "show": "TMDB_TOKEN"}


def is_configured(kind):
    return kind not in API_KEYS or bool(os.environ.get(API_KEYS[kind]))


def normalise(query):
    return " ".join(query.lower().split())


def search(kind, query):
    query = normalise(query)
    cache = db.session.query(SearchCache).filter_by(kind=kind, query=query).first()
    if cache is not None:
        rows = Catalog.query.filter(Catalog.id.in_(cache.result_ids)).all()
        rows_by_id = {row.id: row for row in rows}
        return [rows_by_id[row_id] for row_id in cache.result_ids if row_id in rows_by_id]
    rows = PROVIDERS[kind](query)
    db.session.flush()
    db.session.add(SearchCache(kind=kind, query=query, result_ids=[row.id for row in rows]))
    db.session.commit()
    return rows
