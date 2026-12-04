import datetime
import json

from test_new_features import OrbitTestCase
from db import db, Event, Friendship, Send


class AuthTests(OrbitTestCase):
    def test_register(self):
        body = {"name": "ava", "username": "ava", "password": "pw", "city": "boulder"}
        code, data = self.request("POST", "/api/register/", body=body)
        self.assertEqual(code, 201)
        self.assertEqual(data["user"]["username"], "ava")
        self.assertEqual(data["user"]["city"], "boulder")
        self.assertIn("session_token", data)
        self.assertIn("refresh_token", data)

    def test_register_failures(self):
        code, data = self.request("POST", "/api/register/", body={"username": "ava", "password": "pw"})
        self.assertEqual((code, data["error"]), (400, "Missing name"))
        code, data = self.request("POST", "/api/register/", body={"name": "ava", "password": "pw"})
        self.assertEqual((code, data["error"]), (400, "Missing username"))
        code, data = self.request("POST", "/api/register/", body={"name": "ava", "username": "ava"})
        self.assertEqual((code, data["error"]), (400, "Missing password"))
        code, data = self.request("POST", "/api/register/", body={"name": "sam", "username": "sam", "password": "pw"})
        self.assertEqual((code, data["error"]), (403, "Username taken"))

    def test_login(self):
        old_token = self.sam.session_token
        code, data = self.request("POST", "/api/login/", body={"username": "sam", "password": "pw"})
        self.assertEqual(code, 200)
        self.assertEqual(data["user"]["id"], self.sam.id)
        self.assertNotEqual(data["session_token"], old_token)

    def test_login_failures(self):
        code, data = self.request("POST", "/api/login/", body={"username": "sam", "password": "wrong"})
        self.assertEqual((code, data["error"]), (401, "Invalid username or password"))
        code, data = self.request("POST", "/api/login/", body={"username": "nobody", "password": "pw"})
        self.assertEqual(code, 401)
        code, data = self.request("POST", "/api/login/", body={"username": "sam"})
        self.assertEqual((code, data["error"]), (400, "Missing password"))

    def test_refresh_session(self):
        old_token = self.sam.refresh_token
        response = self.client.post("/api/session/", headers={"Authorization": "Bearer " + old_token})
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(json.loads(response.data)["refresh_token"], old_token)
        response = self.client.post("/api/session/", headers={"Authorization": "Bearer nope"})
        self.assertEqual(response.status_code, 401)
        response = self.client.post("/api/session/")
        self.assertEqual(response.status_code, 401)

    def test_protected_route_tokens(self):
        code, data = self.request("GET", "/api/friends/")
        self.assertEqual((code, data["error"]), (401, "Missing session token"))
        response = self.client.get("/api/friends/", headers={"Authorization": "Bearer nope"})
        self.assertEqual(response.status_code, 401)
        self.sam.session_expiration = datetime.datetime.now() - datetime.timedelta(minutes=1)
        db.session.commit()
        code, _ = self.request("GET", "/api/friends/", self.sam)
        self.assertEqual(code, 401)


class FriendTests(OrbitTestCase):
    def test_list_friends_and_requests(self):
        code, data = self.request("GET", "/api/friends/", self.sam)
        self.assertEqual(code, 200)
        self.assertEqual([f["id"] for f in data["friends"]], [self.dani.id])
        self.assertEqual([r["sender"]["id"] for r in data["requests"]], [self.zach.id])
        self.assertEqual((data["friends"][0]["signal_days"], data["friends"][0]["ring"]), (0, "inner"))

    def test_signal_days_ignore_pulses(self):
        friendship = Friendship.query.filter_by(sender_id=self.sam.id, receiver_id=self.dani.id).first()
        friendship.timestamp -= 20 * 86400
        event = Event(actor_id=self.sam.id, target_id=self.dani.id, pair_key="%d:%d" % (self.sam.id, self.dani.id), kind="pulse")
        db.session.add(event)
        db.session.commit()
        _, data = self.request("GET", "/api/friends/", self.sam)
        self.assertEqual((data["friends"][0]["signal_days"], data["friends"][0]["ring"]), (20, "outer"))

    def test_send_and_accept_request(self):
        code, friendship = self.request("POST", "/api/friends/", self.eve, {"username": "sam"})
        self.assertEqual(code, 201)
        self.assertIsNone(friendship["accepted"])
        code, data = self.request("POST", "/api/friends/%d/" % friendship["id"], self.sam, {"accepted": True})
        self.assertEqual(code, 200)
        self.assertTrue(data["accepted"])
        _, data = self.request("GET", "/api/friends/", self.eve)
        self.assertEqual([f["id"] for f in data["friends"]], [self.sam.id])

    def test_send_request_failures(self):
        code, data = self.request("POST", "/api/friends/", self.sam, {})
        self.assertEqual((code, data["error"]), (400, "Missing username"))
        code, data = self.request("POST", "/api/friends/", self.sam, {"username": "nobody"})
        self.assertEqual((code, data["error"]), (404, "User not found"))
        code, data = self.request("POST", "/api/friends/", self.sam, {"username": "sam"})
        self.assertEqual((code, data["error"]), (403, "Cannot friend yourself"))
        code, data = self.request("POST", "/api/friends/", self.sam, {"username": "dani"})
        self.assertEqual((code, data["error"]), (403, "Request already exists"))
        code, data = self.request("POST", "/api/friends/", self.sam, {"username": "zach"})
        self.assertEqual((code, data["error"]), (403, "Request already exists"))

    def test_answer_request_failures(self):
        pending = Friendship.query.filter_by(sender_id=self.zach.id).first()
        code, data = self.request("POST", "/api/friends/999/", self.sam, {"accepted": True})
        self.assertEqual((code, data["error"]), (404, "Friend request not found"))
        code, data = self.request("POST", "/api/friends/%d/" % pending.id, self.zach, {"accepted": True})
        self.assertEqual((code, data["error"]), (403, "Not your request"))
        code, data = self.request("POST", "/api/friends/%d/" % pending.id, self.sam, {})
        self.assertEqual((code, data["error"]), (400, "Missing accepted"))
        self.request("POST", "/api/friends/%d/" % pending.id, self.sam, {"accepted": False})
        code, data = self.request("POST", "/api/friends/%d/" % pending.id, self.sam, {"accepted": True})
        self.assertEqual((code, data["error"]), (403, "Request already answered"))

    def test_remove_friend(self):
        code, data = self.request("DELETE", "/api/friends/%d/" % self.dani.id, self.sam)
        self.assertEqual(code, 200)
        self.assertEqual(data["receiver"]["id"], self.dani.id)
        _, data = self.request("GET", "/api/friends/", self.dani)
        self.assertEqual(data["friends"], [])
        code, data = self.request("DELETE", "/api/friends/%d/" % self.dani.id, self.sam)
        self.assertEqual((code, data["error"]), (404, "Friend not found"))
        code, _ = self.request("DELETE", "/api/friends/%d/" % self.zach.id, self.sam)
        self.assertEqual(code, 404)


class SendTests(OrbitTestCase):
    def send(self, sender, receiver, note="listen to this"):
        return self.request("POST", "/api/sends/", sender, {"receiver_id": receiver.id, "catalog_id": self.song.id, "note": note})

    def test_send_locked_until_verdict(self):
        code, send = self.send(self.sam, self.dani)
        self.assertEqual(code, 201)
        self.assertEqual(send["note"], "listen to this")
        self.assertFalse(send["locked"])
        self.assertEqual(Send.query.filter_by(id=send["id"]).first().serialize(self.dani.id)["note"], None)

        code, data = self.request("POST", "/api/sends/%d/verdict/" % send["id"], self.dani, {"verdict": "loved it"})
        self.assertEqual(code, 200)
        self.assertEqual(data["verdict"], "loved it")
        self.assertEqual(data["note"], "listen to this")
        self.assertFalse(data["locked"])
        self.assertEqual(Event.query.filter_by(kind="verdict", ref_id=send["id"]).count(), 1)

    def test_send_failures(self):
        code, data = self.request("POST", "/api/sends/", self.sam, {"catalog_id": self.song.id, "note": "hi"})
        self.assertEqual((code, data["error"]), (400, "Missing receiver_id"))
        code, data = self.request("POST", "/api/sends/", self.sam, {"receiver_id": self.dani.id, "note": "hi"})
        self.assertEqual((code, data["error"]), (400, "Missing catalog_id"))
        code, data = self.request("POST", "/api/sends/", self.sam, {"receiver_id": 999, "catalog_id": self.song.id, "note": "hi"})
        self.assertEqual((code, data["error"]), (404, "User not found"))
        code, data = self.request("POST", "/api/sends/", self.sam, {"receiver_id": self.dani.id, "catalog_id": 999, "note": "hi"})
        self.assertEqual((code, data["error"]), (404, "Catalog item not found"))
        code, data = self.send(self.sam, self.eve)
        self.assertEqual((code, data["error"]), (403, "Not friends"))
        code, data = self.request("POST", "/api/sends/", self.sam, {"receiver_id": self.dani.id, "catalog_id": self.song.id})
        self.assertEqual((code, data["error"]), (400, "Missing note"))

    def test_verdict_failures(self):
        _, send = self.send(self.sam, self.dani)
        path = "/api/sends/%d/verdict/" % send["id"]
        code, data = self.request("POST", "/api/sends/999/verdict/", self.dani, {"verdict": "ok"})
        self.assertEqual((code, data["error"]), (404, "Send not found"))
        code, data = self.request("POST", path, self.sam, {"verdict": "ok"})
        self.assertEqual(code, 403)
        code, data = self.request("POST", path, self.dani, {})
        self.assertEqual((code, data["error"]), (400, "Missing verdict"))
        self.request("POST", path, self.dani, {"verdict": "ok"})
        code, data = self.request("POST", path, self.dani, {"verdict": "again"})
        self.assertEqual((code, data["error"]), (403, "Verdict already set"))
