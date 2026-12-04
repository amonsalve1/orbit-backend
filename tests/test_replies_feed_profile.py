import io
import json
import shutil
import tempfile
import time

import routes.answers
import services.storage
from test_new_features import OrbitTestCase
from db import db, Item, Send, Event, Interaction


class ReplyFeedBase(OrbitTestCase):
    def add_item(self, user, catalog, seconds_ago):
        item = Item(user_id=user.id, shelf="lately", catalog_id=catalog.id)
        item.timestamp = int(time.time()) - seconds_ago
        db.session.add(item)
        db.session.commit()
        return item


class ReplyTests(ReplyFeedBase):
    def test_reply(self):
        item = self.add_item(self.dani, self.song, 60)
        code, reply = self.request("POST", "/api/shelf/%d/replies/" % item.id, self.sam, {"text": "love this"})
        self.assertEqual(code, 201)
        self.assertEqual(reply["sender"]["id"], self.sam.id)
        self.assertEqual(reply["text"], "love this")
        event = Event.query.filter_by(kind="reply").first()
        self.assertEqual((event.actor_id, event.target_id, event.ref_id), (self.sam.id, self.dani.id, reply["id"]))

    def test_reply_failures(self):
        item = self.add_item(self.dani, self.song, 60)
        path = "/api/shelf/%d/replies/" % item.id
        code, data = self.request("POST", "/api/shelf/999/replies/", self.sam, {"text": "hi"})
        self.assertEqual((code, data["error"]), (404, "Shelf item not found"))
        code, data = self.request("POST", path, self.dani, {"text": "hi"})
        self.assertEqual((code, data["error"]), (403, "Your own item"))
        code, data = self.request("POST", path, self.eve, {"text": "hi"})
        self.assertEqual((code, data["error"]), (403, "Not friends"))
        code, data = self.request("POST", path, self.sam, {})
        self.assertEqual((code, data["error"]), (400, "Missing text"))


class FeedTests(ReplyFeedBase):
    def test_feed_and_mark_seen(self):
        self.add_item(self.dani, self.song, 300)
        self.add_item(self.eve, self.song, 200)
        mine = self.add_item(self.sam, self.book, 1000)
        self.request("POST", "/api/shelf/%d/replies/" % mine.id, self.dani, {"text": "good book"})
        send = Send(sender_id=self.dani.id, receiver_id=self.sam.id, catalog_id=self.book.id, note="read it")
        send.timestamp = int(time.time()) - 100
        db.session.add(send)
        db.session.commit()

        code, data = self.request("GET", "/api/feed/", self.sam)
        self.assertEqual(code, 200)
        self.assertIsNone(data["last_feed_at"])
        self.assertEqual([entry["kind"] for entry in data["feed"]], ["reply", "send", "item"])
        self.assertEqual(data["feed"][0]["item"]["id"], mine.id)
        self.assertEqual(data["feed"][2]["user"]["id"], self.dani.id)
        self.assertIsNone(data["feed"][1]["send"]["note"])

        code, seen = self.request("POST", "/api/feed/seen/", self.sam)
        self.assertEqual(code, 200)
        self.assertIsNotNone(seen["last_feed_at"])
        _, data = self.request("GET", "/api/feed/", self.sam)
        self.assertEqual(data["feed"], [])
        self.assertEqual(data["last_feed_at"], seen["last_feed_at"])

    def test_feed_requires_login(self):
        code, _ = self.request("GET", "/api/feed/")
        self.assertEqual(code, 401)
        code, _ = self.request("POST", "/api/feed/seen/")
        self.assertEqual(code, 401)


class ProfileTests(OrbitTestCase):
    def setUp(self):
        super().setUp()
        self.upload_dir = tempfile.mkdtemp()
        services.storage.UPLOAD_DIR = self.upload_dir
        routes.answers.UPLOAD_DIR = self.upload_dir

    def tearDown(self):
        shutil.rmtree(self.upload_dir)
        super().tearDown()

    def upload_photo(self, user, filename=None):
        data = {"photo": (io.BytesIO(b"data"), filename)} if filename is not None else {}
        headers = {"Authorization": "Bearer " + user.session_token}
        response = self.client.post("/api/me/photo/", headers=headers, data=data, content_type="multipart/form-data")
        return response.status_code, json.loads(response.data)

    def test_get_and_update_me(self):
        code, me = self.request("GET", "/api/me/", self.sam)
        self.assertEqual((code, me["id"]), (200, self.sam.id))
        code, me = self.request("POST", "/api/me/", self.sam, {"city": "ithaca", "timezone": "America/New_York"})
        self.assertEqual((code, me["city"], me["timezone"]), (200, "ithaca", "America/New_York"))
        code, me = self.request("POST", "/api/me/", self.sam, {"name": "sam r"})
        self.assertEqual((me["name"], me["city"]), ("sam r", "ithaca"))
        code, data = self.request("POST", "/api/me/", self.sam, {})
        self.assertEqual((code, data["error"]), (400, "Missing name, city or timezone"))

    def test_mood(self):
        code, me = self.request("POST", "/api/me/mood/", self.sam, {"mood": "finals week"})
        self.assertEqual((code, me["mood"]), (200, "finals week"))
        self.assertIsNotNone(self.sam.mood_updated_at)
        _, data = self.request("GET", "/api/friends/", self.dani)
        self.assertEqual(data["friends"][0]["mood"], "finals week")
        code, data = self.request("POST", "/api/me/mood/", self.sam, {})
        self.assertEqual((code, data["error"]), (400, "Missing mood"))

    def test_photo(self):
        code, me = self.upload_photo(self.sam, "me.png")
        self.assertEqual(code, 200)
        self.assertTrue(me["avatar_url"].endswith(".png"))
        self.assertEqual(self.client.get(me["avatar_url"]).status_code, 200)
        _, data = self.request("GET", "/api/friends/", self.dani)
        self.assertEqual(data["friends"][0]["avatar_url"], me["avatar_url"])
        code, data = self.upload_photo(self.sam)
        self.assertEqual((code, data["error"]), (400, "Missing photo"))
        code, data = self.upload_photo(self.sam, "me.gif")
        self.assertEqual((code, data["error"]), (400, "Bad photo type"))

    def test_check_in(self):
        code, data = self.request("POST", "/api/checkins/", self.sam, {"friend_id": self.dani.id, "how": "in person"})
        self.assertEqual(code, 201)
        self.assertEqual(data, {"friend_id": self.dani.id, "signal_days": 0})
        interaction = Interaction.query.first()
        self.assertEqual((interaction.logger_id, interaction.type), (self.sam.id, "in person"))
        event = Event.query.filter_by(kind="checkin").first()
        self.assertEqual((event.target_id, event.ref_id), (self.dani.id, interaction.id))
        _, data = self.request("GET", "/api/friends/", self.dani)
        self.assertEqual(data["friends"][0]["signal_days"], 0)

    def test_check_in_failures(self):
        code, data = self.request("POST", "/api/checkins/", self.sam, {"how": "call"})
        self.assertEqual((code, data["error"]), (400, "Missing friend_id"))
        code, data = self.request("POST", "/api/checkins/", self.sam, {"friend_id": 999, "how": "call"})
        self.assertEqual((code, data["error"]), (404, "User not found"))
        code, data = self.request("POST", "/api/checkins/", self.sam, {"friend_id": self.zach.id, "how": "call"})
        self.assertEqual((code, data["error"]), (403, "Not friends"))
        code, data = self.request("POST", "/api/checkins/", self.sam, {"friend_id": self.dani.id})
        self.assertEqual((code, data["error"]), (400, "Missing how"))
        code, data = self.request("POST", "/api/checkins/", self.sam, {"friend_id": self.dani.id, "how": "pigeon"})
        self.assertEqual((code, data["error"]), (400, "Bad how"))
