"""Tests for shelf, plans, home dates and overlaps.

Run from the backend folder:
    python -m unittest discover tests -v
"""
import datetime
import json
import os
import unittest

# Use a throwaway in-memory database so tests never touch orbit.db.
# This has to be set before app.py is imported.
os.environ["DATABASE_URL"] = "sqlite://"

from app import app
from db import db, User, Friendship, Catalog, Event
from routes.questions import QUESTIONS


def days_from_now(n):
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()


class OrbitTestCase(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.ctx = app.app_context()
        self.ctx.push()
        db.engine.echo = False
        db.drop_all()
        db.create_all()

        # sam and dani are friends, zach has only sent sam a request, eve is a stranger.
        self.sam = User(name="sam", username="sam", password="pw")
        self.dani = User(name="dani", username="dani", password="pw")
        self.zach = User(name="zach", username="zach", password="pw")
        self.eve = User(name="eve", username="eve", password="pw")
        db.session.add_all([self.sam, self.dani, self.zach, self.eve])
        db.session.commit()

        friendship = Friendship(sender_id=self.sam.id, receiver_id=self.dani.id)
        friendship.accepted = True
        db.session.add(friendship)
        db.session.add(Friendship(sender_id=self.zach.id, receiver_id=self.sam.id))

        self.song = Catalog(kind="music", source="itunes", source_id="1", title="Song", subtitle="Artist")
        self.book = Catalog(kind="book", source="openlibrary", source_id="2", title="Book")
        db.session.add_all([self.song, self.book])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def request(self, method, path, user=None, body=None):
        headers = {}
        if user is not None:
            headers["Authorization"] = "Bearer " + user.session_token
        data = json.dumps(body) if body is not None else None
        response = self.client.open(path, method=method, headers=headers, data=data)
        return response.status_code, json.loads(response.data)


class ShelfTests(OrbitTestCase):
    def test_add_get_update_delete(self):
        code, item = self.request("POST", "/api/shelf/", self.sam, {"catalog_id": self.song.id, "shelf": "now"})
        self.assertEqual(code, 201)
        self.assertEqual(item["shelf"], "now")
        self.assertEqual(item["item"]["title"], "Song")

        code, data = self.request("GET", "/api/shelf/", self.sam)
        self.assertEqual(code, 200)
        self.assertEqual([i["id"] for i in data["items"]], [item["id"]])

        code, updated = self.request("PATCH", "/api/shelf/%d/" % item["id"], self.sam, {"shelf": "favorites"})
        self.assertEqual(code, 200)
        self.assertEqual(updated["shelf"], "favorites")

        code, deleted = self.request("DELETE", "/api/shelf/%d/" % item["id"], self.sam)
        self.assertEqual(code, 200)
        self.assertEqual(deleted["id"], item["id"])
        code, data = self.request("GET", "/api/shelf/", self.sam)
        self.assertEqual(data["items"], [])

    def test_requires_login(self):
        code, _ = self.request("GET", "/api/shelf/")
        self.assertEqual(code, 401)

    def test_invalid_input(self):
        code, _ = self.request("POST", "/api/shelf/", self.sam, {"shelf": "now"})
        self.assertEqual(code, 400)
        code, _ = self.request("POST", "/api/shelf/", self.sam, {"catalog_id": self.song.id})
        self.assertEqual(code, 400)
        code, _ = self.request("POST", "/api/shelf/", self.sam, {"catalog_id": self.song.id, "shelf": "  "})
        self.assertEqual(code, 400)

    def test_missing_catalog_item(self):
        code, _ = self.request("POST", "/api/shelf/", self.sam, {"catalog_id": 999, "shelf": "now"})
        self.assertEqual(code, 404)

    def test_duplicate(self):
        self.request("POST", "/api/shelf/", self.sam, {"catalog_id": self.song.id, "shelf": "now"})
        code, _ = self.request("POST", "/api/shelf/", self.sam, {"catalog_id": self.song.id, "shelf": "favorites"})
        self.assertEqual(code, 409)
        # A different user can still add the same catalog item.
        code, _ = self.request("POST", "/api/shelf/", self.dani, {"catalog_id": self.song.id, "shelf": "now"})
        self.assertEqual(code, 201)

    def test_cannot_touch_someone_elses_item(self):
        _, item = self.request("POST", "/api/shelf/", self.sam, {"catalog_id": self.song.id, "shelf": "now"})
        code, _ = self.request("PATCH", "/api/shelf/%d/" % item["id"], self.dani, {"shelf": "mine now"})
        self.assertEqual(code, 403)
        code, _ = self.request("DELETE", "/api/shelf/%d/" % item["id"], self.dani)
        self.assertEqual(code, 403)

    def test_nonexistent_item(self):
        code, _ = self.request("PATCH", "/api/shelf/999/", self.sam, {"shelf": "now"})
        self.assertEqual(code, 404)
        code, _ = self.request("DELETE", "/api/shelf/999/", self.sam)
        self.assertEqual(code, 404)

    def test_items_show_on_friend_page_and_questions(self):
        self.request("POST", "/api/shelf/", self.sam, {"catalog_id": self.song.id, "shelf": "now"})
        self.request("POST", "/api/shelf/", self.dani, {"catalog_id": self.song.id, "shelf": "now"})
        code, page = self.request("GET", "/api/users/%d/" % self.dani.id, self.sam)
        self.assertEqual(code, 200)
        self.assertEqual(page["shelf"][0]["item"]["title"], "Song")
        self.assertTrue(page["shelf"][0]["you_both"])
        # Both have a music item, so the first pair question comes from the music list.
        self.assertIn(page["question"]["text"], QUESTIONS["music"])
        # Shared items also show up as a moon.
        self.assertIn("Song", [moon["title"] for moon in page["moons"]])


class PlanTests(OrbitTestCase):
    def test_create_get_update_delete(self):
        code, plan = self.request("POST", "/api/plans/", self.sam, {
            "friend_id": self.dani.id, "title": "dinner", "date": days_from_now(5),
        })
        self.assertEqual(code, 201)
        self.assertEqual(plan["title"], "dinner")
        self.assertEqual(plan["creator"]["id"], self.sam.id)
        self.assertEqual(plan["friend"]["id"], self.dani.id)

        # Both people in the plan can see it.
        _, sams = self.request("GET", "/api/plans/", self.sam)
        _, danis = self.request("GET", "/api/plans/", self.dani)
        self.assertEqual(len(sams["plans"]), 1)
        self.assertEqual(len(danis["plans"]), 1)

        # The friend can edit it too.
        code, updated = self.request("PATCH", "/api/plans/%d/" % plan["id"], self.dani, {"title": "lunch"})
        self.assertEqual(code, 200)
        self.assertEqual(updated["title"], "lunch")
        self.assertEqual(updated["date"], plan["date"])

        code, updated = self.request("PATCH", "/api/plans/%d/" % plan["id"], self.sam, {"date": None})
        self.assertEqual(code, 200)
        self.assertIsNone(updated["date"])

        code, _ = self.request("DELETE", "/api/plans/%d/" % plan["id"], self.sam)
        self.assertEqual(code, 200)
        _, sams = self.request("GET", "/api/plans/", self.sam)
        self.assertEqual(sams["plans"], [])

    def test_chronological_order(self):
        self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "someday"})
        self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "later", "date": days_from_now(20)})
        self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "soon", "date": days_from_now(2)})
        _, data = self.request("GET", "/api/plans/", self.sam)
        self.assertEqual([p["title"] for p in data["plans"]], ["soon", "later", "someday"])

    def test_invalid_input(self):
        code, _ = self.request("POST", "/api/plans/", self.sam, {"title": "dinner"})
        self.assertEqual(code, 400)
        code, _ = self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id})
        self.assertEqual(code, 400)
        code, _ = self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "x", "date": "12/25/2026"})
        self.assertEqual(code, 400)
        _, plan = self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "x"})
        code, _ = self.request("PATCH", "/api/plans/%d/" % plan["id"], self.sam, {"title": ""})
        self.assertEqual(code, 400)
        code, _ = self.request("PATCH", "/api/plans/%d/" % plan["id"], self.sam, {"date": "tomorrow"})
        self.assertEqual(code, 400)

    def test_must_be_accepted_friends(self):
        code, _ = self.request("POST", "/api/plans/", self.sam, {"friend_id": self.zach.id, "title": "x"})
        self.assertEqual(code, 403)
        code, _ = self.request("POST", "/api/plans/", self.sam, {"friend_id": self.eve.id, "title": "x"})
        self.assertEqual(code, 403)
        code, _ = self.request("POST", "/api/plans/", self.sam, {"friend_id": 999, "title": "x"})
        self.assertEqual(code, 404)

    def test_outsider_cannot_touch_plan(self):
        _, plan = self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "x"})
        code, _ = self.request("PATCH", "/api/plans/%d/" % plan["id"], self.eve, {"title": "hacked"})
        self.assertEqual(code, 403)
        code, _ = self.request("DELETE", "/api/plans/%d/" % plan["id"], self.eve)
        self.assertEqual(code, 403)
        _, eves = self.request("GET", "/api/plans/", self.eve)
        self.assertEqual(eves["plans"], [])

    def test_nonexistent_plan(self):
        code, _ = self.request("PATCH", "/api/plans/999/", self.sam, {"title": "x"})
        self.assertEqual(code, 404)
        code, _ = self.request("DELETE", "/api/plans/999/", self.sam)
        self.assertEqual(code, 404)

    def test_plan_shows_as_moon_on_friend_page(self):
        _, plan = self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "dinner"})
        self.assertEqual(Event.query.filter_by(kind="plan", ref_id=plan["id"]).count(), 1)
        _, page = self.request("GET", "/api/users/%d/" % self.sam.id, self.dani)
        self.assertIn({"kind": "plan", "title": "dinner"}, [{"kind": m["kind"], "title": m["title"]} for m in page["moons"]])
        # After deleting, the moon goes away instead of crashing the page.
        self.request("DELETE", "/api/plans/%d/" % plan["id"], self.sam)
        code, page = self.request("GET", "/api/users/%d/" % self.sam.id, self.dani)
        self.assertEqual(code, 200)
        self.assertNotIn("plan", [m["kind"] for m in page["moons"]])


class HomeDateTests(OrbitTestCase):
    def add(self, user, start, end):
        return self.request("POST", "/api/home-dates/", user, {
            "start_date": days_from_now(start), "end_date": days_from_now(end),
        })

    def test_create_get_update_delete(self):
        code, home = self.add(self.sam, 10, 15)
        self.assertEqual(code, 201)
        self.assertEqual(home["start_date"], days_from_now(10))
        self.add(self.sam, 1, 3)

        code, data = self.request("GET", "/api/home-dates/", self.sam)
        self.assertEqual(code, 200)
        self.assertEqual([h["start_date"] for h in data["home_dates"]], [days_from_now(1), days_from_now(10)])

        code, updated = self.request("PATCH", "/api/home-dates/%d/" % home["id"], self.sam, {"end_date": days_from_now(20)})
        self.assertEqual(code, 200)
        self.assertEqual(updated["start_date"], days_from_now(10))
        self.assertEqual(updated["end_date"], days_from_now(20))

        code, _ = self.request("DELETE", "/api/home-dates/%d/" % home["id"], self.sam)
        self.assertEqual(code, 200)
        _, data = self.request("GET", "/api/home-dates/", self.sam)
        self.assertEqual(len(data["home_dates"]), 1)

    def test_single_day_range_is_allowed(self):
        code, _ = self.add(self.sam, 5, 5)
        self.assertEqual(code, 201)

    def test_invalid_input(self):
        code, _ = self.request("POST", "/api/home-dates/", self.sam, {"start_date": days_from_now(1)})
        self.assertEqual(code, 400)
        code, _ = self.request("POST", "/api/home-dates/", self.sam, {"start_date": "soon", "end_date": days_from_now(1)})
        self.assertEqual(code, 400)
        code, _ = self.add(self.sam, 10, 5)
        self.assertEqual(code, 400)
        _, home = self.add(self.sam, 5, 10)
        code, _ = self.request("PATCH", "/api/home-dates/%d/" % home["id"], self.sam, {"start_date": days_from_now(11)})
        self.assertEqual(code, 400)
        code, _ = self.request("PATCH", "/api/home-dates/%d/" % home["id"], self.sam, {"end_date": None})
        self.assertEqual(code, 400)

    def test_duplicate(self):
        self.add(self.sam, 5, 10)
        code, _ = self.add(self.sam, 5, 10)
        self.assertEqual(code, 409)

    def test_cannot_touch_someone_elses_home_date(self):
        _, home = self.add(self.sam, 5, 10)
        code, _ = self.request("PATCH", "/api/home-dates/%d/" % home["id"], self.dani, {"end_date": days_from_now(12)})
        self.assertEqual(code, 403)
        code, _ = self.request("DELETE", "/api/home-dates/%d/" % home["id"], self.dani)
        self.assertEqual(code, 403)

    def test_nonexistent_home_date(self):
        code, _ = self.request("PATCH", "/api/home-dates/999/", self.sam, {"end_date": days_from_now(1)})
        self.assertEqual(code, 404)
        code, _ = self.request("DELETE", "/api/home-dates/999/", self.sam)
        self.assertEqual(code, 404)


class OverlapTests(OrbitTestCase):
    def add(self, user, start, end):
        self.request("POST", "/api/home-dates/", user, {
            "start_date": days_from_now(start), "end_date": days_from_now(end),
        })

    def overlaps(self):
        code, data = self.request("GET", "/api/overlaps/", self.sam)
        self.assertEqual(code, 200)
        return data["overlaps"]

    def test_no_overlap(self):
        self.add(self.sam, 10, 12)
        self.add(self.dani, 20, 25)
        self.assertEqual(self.overlaps(), [])

    def test_partial_overlap(self):
        self.add(self.sam, 10, 20)
        self.add(self.dani, 15, 25)
        [o] = self.overlaps()
        self.assertEqual(o["friend"]["id"], self.dani.id)
        self.assertEqual(o["start_date"], days_from_now(15))
        self.assertEqual(o["end_date"], days_from_now(20))
        self.assertEqual(o["days"], 6)

    def test_complete_overlap(self):
        self.add(self.sam, 10, 30)
        self.add(self.dani, 15, 20)
        [o] = self.overlaps()
        self.assertEqual(o["start_date"], days_from_now(15))
        self.assertEqual(o["end_date"], days_from_now(20))
        self.assertEqual(o["days"], 6)

    def test_single_day_overlap(self):
        self.add(self.sam, 10, 15)
        self.add(self.dani, 15, 20)
        [o] = self.overlaps()
        self.assertEqual(o["start_date"], days_from_now(15))
        self.assertEqual(o["end_date"], days_from_now(15))
        self.assertEqual(o["days"], 1)

    def test_only_accepted_friends(self):
        self.add(self.sam, 10, 20)
        self.add(self.zach, 10, 20)  # pending request
        self.add(self.eve, 10, 20)  # stranger
        self.assertEqual(self.overlaps(), [])

    def test_soonest_upcoming_overlap_per_friend(self):
        self.add(self.sam, 30, 40)
        self.add(self.sam, 5, 8)
        self.add(self.dani, 35, 50)
        self.add(self.dani, 1, 6)
        [o] = self.overlaps()
        self.assertEqual(o["start_date"], days_from_now(5))
        self.assertEqual(o["end_date"], days_from_now(6))

    def test_past_overlaps_are_ignored(self):
        self.add(self.sam, -10, -5)
        self.add(self.dani, -8, -2)
        self.assertEqual(self.overlaps(), [])

    def test_matches_friend_page(self):
        self.add(self.sam, 10, 20)
        self.add(self.dani, 15, 25)
        _, page = self.request("GET", "/api/users/%d/" % self.dani.id, self.sam)
        self.assertEqual(page["overlap"], {"start": days_from_now(15), "end": days_from_now(20), "days": 6})

    def test_requires_login(self):
        code, _ = self.request("GET", "/api/overlaps/")
        self.assertEqual(code, 401)


class ExistingEndpointTests(OrbitTestCase):
    def test_login_and_friends_still_work(self):
        response = self.client.post("/api/login/", data=json.dumps({"username": "sam", "password": "pw"}))
        self.assertEqual(response.status_code, 200)
        self.sam = User.query.filter_by(username="sam").first()
        code, data = self.request("GET", "/api/friends/", self.sam)
        self.assertEqual(code, 200)
        self.assertEqual([f["username"] for f in data["friends"]], ["dani"])
        self.assertEqual([r["sender"]["username"] for r in data["requests"]], ["zach"])

    def test_sends_still_work(self):
        code, send = self.request("POST", "/api/sends/", self.sam, {
            "receiver_id": self.dani.id, "catalog_id": self.book.id, "note": "read this",
        })
        self.assertEqual(code, 201)
        code, _ = self.request("POST", "/api/sends/%d/verdict/" % send["id"], self.dani, {"verdict": "loved"})
        self.assertEqual(code, 200)

    def test_friend_page_without_new_data(self):
        code, page = self.request("GET", "/api/users/%d/" % self.dani.id, self.sam)
        self.assertEqual(code, 200)
        self.assertEqual(page["shelf"], [])
        self.assertIsNone(page["overlap"])


if __name__ == "__main__":
    unittest.main()
