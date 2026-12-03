import requests

from db import db, Catalog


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


PROVIDERS = {"music": search_music, "book": search_books}


def search(kind, query):
    rows = PROVIDERS[kind](query)
    db.session.commit()
    return rows
