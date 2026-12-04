"""Tests for orbit/drifting, manual interactions, check-in goals and the dashboard.

Run from the backend folder:
    python -m unittest discover tests -v
"""
import datetime
import time

from test_new_features import OrbitTestCase, days_from_now
from db import db, User, Friendship, Event, Interaction
from utils import log_event

DAY = 86400


def iso_days_ago(days):
    moment = datetime.datetime.fromtimestamp(int(time.time()) - days * DAY, datetime.timezone.utc)
    return moment.isoformat()


class OrbitBase(OrbitTestCase):
    def setUp(self):
        super().setUp()
        self.sam_dani = Friendship.query.filter_by(sender_id=self.sam.id, receiver_id=self.dani.id).first()
        self.sam_zach = Friendship.query.filter_by(sender_id=self.zach.id, receiver_id=self.sam.id).first()

    def interact(self, user, friendship, days_ago=None, type="call", note=None):
        body = {"type": type}
        if days_ago is not None:
            body["occurred_at"] = iso_days_ago(days_ago)
        if note is not None:
            body["note"] = note
        return self.request("POST", "/api/friendships/%d/interactions/" % friendship.id, user, body)

    def orbit(self, user=None):
        code, data = self.request("GET", "/api/orbit/", user or self.sam)
        self.assertEqual(code, 200)
        return data["friends"]

    def make_friend(self, name):
        friend = User(name=name, username=name, password="pw")
        db.session.add(friend)
        db.session.commit()
        friendship = Friendship(sender_id=self.sam.id, receiver_id=friend.id)
        friendship.accepted = True
        db.session.add(friendship)
        db.session.commit()
        return friend, friendship


class OrbitTests(OrbitBase):
    def test_requires_login(self):
        code, _ = self.request("GET", "/api/orbit/")
        self.assertEqual(code, 401)

    def test_no_interactions_uses_friendship_start(self):
        self.sam_dani.timestamp = int(time.time()) - 3 * DAY
        db.session.commit()
        [entry] = self.orbit()
        self.assertEqual(entry["friend_id"], self.dani.id)
        self.assertEqual(entry["friendship_id"], self.sam_dani.id)
        self.assertFalse(entry["has_interacted"])
        self.assertEqual(entry["days_since"], 3)
        self.assertEqual(entry["check_in_days"], 14)
        self.assertEqual(entry["status"], "on_track")

    def test_only_accepted_friends(self):
        # zach's request is pending and eve is a stranger.
        self.assertEqual([e["friend_id"] for e in self.orbit()], [self.dani.id])
        self.assertEqual(self.orbit(self.eve), [])

    def test_status_boundaries(self):
        # With the default 14-day goal: under 10.5 days on_track, 10.5 to 14 due_soon, over 14 drifting.
        cases = [
            (0, "on_track", 0, 0.0),
            (10, "on_track", 0, 0.71),
            (11, "due_soon", 0, 0.79),
            (14, "due_soon", 0, 1.0),
            (15, "drifting", 1, 1.07),
            (28, "drifting", 14, 2.0),
        ]
        for days, status, overdue, score in cases:
            Interaction.query.delete()
            db.session.commit()
            self.interact(self.sam, self.sam_dani, days_ago=days)
            [entry] = self.orbit()
            self.assertTrue(entry["has_interacted"])
            self.assertEqual(entry["days_since"], days)
            self.assertEqual(entry["status"], status, "days=%d" % days)
            self.assertEqual(entry["overdue_by"], overdue)
            self.assertEqual(entry["drift_score"], score)

    def test_custom_check_in_goal(self):
        self.interact(self.sam, self.sam_dani, days_ago=5)
        self.request("PATCH", "/api/friendships/%d/" % self.sam_dani.id, self.sam, {"check_in_days": 4})
        [entry] = self.orbit()
        self.assertEqual(entry["check_in_days"], 4)
        self.assertEqual(entry["overdue_by"], 1)
        self.assertEqual(entry["drift_score"], 1.25)
        self.assertEqual(entry["status"], "drifting")

    def test_sorted_by_drift_score(self):
        kai, sam_kai = self.make_friend("kai")
        lee, sam_lee = self.make_friend("lee")
        self.interact(self.sam, self.sam_dani, days_ago=2)
        self.interact(self.sam, sam_kai, days_ago=20)
        self.interact(self.sam, sam_lee, days_ago=9)
        self.assertEqual([e["name"] for e in self.orbit()], ["kai", "lee", "dani"])

    def test_both_friends_see_the_same_interaction(self):
        self.interact(self.dani, self.sam_dani, days_ago=6)
        [entry] = self.orbit(self.sam)
        self.assertEqual(entry["days_since"], 6)
        [entry] = self.orbit(self.dani)
        self.assertEqual(entry["friend_id"], self.sam.id)
        self.assertEqual(entry["days_since"], 6)

    def test_verdict_counts(self):
        self.sam_dani.timestamp = int(time.time()) - 30 * DAY
        db.session.commit()
        _, send = self.request("POST", "/api/sends/", self.sam, {
            "receiver_id": self.dani.id, "catalog_id": self.book.id, "note": "read this",
        })
        # A send with no reply is one-sided.
        self.assertFalse(self.orbit()[0]["has_interacted"])
        self.request("POST", "/api/sends/%d/verdict/" % send["id"], self.dani, {"verdict": "loved"})
        [entry] = self.orbit()
        self.assertTrue(entry["has_interacted"])
        self.assertEqual(entry["days_since"], 0)

    def test_answer_counts_only_when_both_answered(self):
        self.sam_dani.timestamp = int(time.time()) - 30 * DAY
        db.session.commit()
        _, page = self.request("GET", "/api/users/%d/" % self.dani.id, self.sam)
        question_id = page["question"]["id"]
        self.request("POST", "/api/questions/%d/answer/" % question_id, self.sam, {"text": "mine"})
        self.assertFalse(self.orbit()[0]["has_interacted"])
        self.request("POST", "/api/questions/%d/answer/" % question_id, self.dani, {"text": "theirs"})
        [entry] = self.orbit()
        self.assertTrue(entry["has_interacted"])
        self.assertEqual(entry["days_since"], 0)

    def test_plans_and_pulses_do_not_count(self):
        self.sam_dani.timestamp = int(time.time()) - 30 * DAY
        db.session.commit()
        _, plan = self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "x"})
        self.request("PATCH", "/api/plans/%d/" % plan["id"], self.dani, {"title": "y"})
        log_event(self.sam.id, self.dani.id, "pulse", None)
        db.session.commit()
        [entry] = self.orbit()
        self.assertFalse(entry["has_interacted"])
        self.assertEqual(entry["days_since"], 30)

    def test_existing_signal_and_moons_still_work(self):
        _, plan = self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "dinner"})
        code, friends = self.request("GET", "/api/friends/", self.sam)
        self.assertEqual(code, 200)
        self.assertEqual(friends["friends"][0]["signal_days"], 0)
        _, page = self.request("GET", "/api/users/%d/" % self.dani.id, self.sam)
        self.assertEqual(page["signal_days"], 0)
        self.assertIn("plan", [m["kind"] for m in page["moons"]])


class InteractionTests(OrbitBase):
    def url(self, friendship):
        return "/api/friendships/%d/interactions/" % friendship.id

    def test_log_with_defaults(self):
        before = int(time.time())
        code, interaction = self.interact(self.sam, self.sam_dani, type="text")
        self.assertEqual(code, 201)
        self.assertEqual(interaction["type"], "text")
        self.assertIsNone(interaction["note"])
        self.assertEqual(interaction["logger"]["id"], self.sam.id)
        self.assertEqual(interaction["friendship_id"], self.sam_dani.id)
        occurred = datetime.datetime.fromisoformat(interaction["occurred_at"]).timestamp()
        self.assertGreaterEqual(occurred, before)

    def test_log_with_note_and_time(self):
        code, interaction = self.request("POST", self.url(self.sam_dani), self.sam, {
            "type": "call", "note": "Caught up about finals", "occurred_at": "2026-01-15T10:00:00",
        })
        self.assertEqual(code, 201)
        self.assertEqual(interaction["note"], "Caught up about finals")
        self.assertEqual(interaction["occurred_at"], "2026-01-15T10:00:00+00:00")

    def test_timezone_offsets_are_converted_to_utc(self):
        _, interaction = self.request("POST", self.url(self.sam_dani), self.sam, {
            "type": "call", "occurred_at": "2026-01-15T10:00:00-05:00",
        })
        self.assertEqual(interaction["occurred_at"], "2026-01-15T15:00:00+00:00")

    def test_every_type_is_accepted(self):
        for interaction_type in ["call", "text", "facetime", "visit", "other"]:
            code, _ = self.interact(self.sam, self.sam_dani, type=interaction_type)
            self.assertEqual(code, 201)

    def test_invalid_input(self):
        for body in [
            {},
            {"type": "email"},
            {"type": "CALL"},
            {"type": "call", "note": 5},
            {"type": "call", "occurred_at": "yesterday"},
            {"type": "call", "occurred_at": 1764000000},
        ]:
            code, _ = self.request("POST", self.url(self.sam_dani), self.sam, body)
            self.assertEqual(code, 400, body)

    def test_future_time_rejected(self):
        future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
        code, _ = self.request("POST", self.url(self.sam_dani), self.sam, {
            "type": "call", "occurred_at": future.isoformat(),
        })
        self.assertEqual(code, 400)

    def test_friendship_checks(self):
        code, _ = self.request("POST", "/api/friendships/999/interactions/", self.sam, {"type": "call"})
        self.assertEqual(code, 404)
        code, _ = self.request("POST", self.url(self.sam_dani), self.eve, {"type": "call"})
        self.assertEqual(code, 403)
        code, _ = self.request("POST", self.url(self.sam_zach), self.sam, {"type": "call"})
        self.assertEqual(code, 403)
        code, _ = self.request("GET", self.url(self.sam_dani), self.eve)
        self.assertEqual(code, 403)
        code, _ = self.request("GET", self.url(self.sam_dani))
        self.assertEqual(code, 401)

    def test_history_newest_first(self):
        self.interact(self.sam, self.sam_dani, days_ago=10, type="visit")
        self.interact(self.dani, self.sam_dani, days_ago=1, type="text")
        self.interact(self.sam, self.sam_dani, days_ago=5, type="call")
        code, data = self.request("GET", self.url(self.sam_dani), self.dani)
        self.assertEqual(code, 200)
        self.assertEqual([i["type"] for i in data["interactions"]], ["text", "call", "visit"])

    def test_older_interaction_does_not_overwrite_newer(self):
        self.interact(self.sam, self.sam_dani, days_ago=2)
        self.interact(self.sam, self.sam_dani, days_ago=20)
        self.assertEqual(self.orbit()[0]["days_since"], 2)

    def test_delete_recomputes_last_connected(self):
        self.interact(self.sam, self.sam_dani, days_ago=20)
        _, newest = self.interact(self.sam, self.sam_dani, days_ago=2)
        self.assertEqual(self.orbit()[0]["days_since"], 2)
        code, deleted = self.request("DELETE", "/api/interactions/%d/" % newest["id"], self.sam)
        self.assertEqual(code, 200)
        self.assertEqual(deleted["id"], newest["id"])
        [entry] = self.orbit()
        self.assertEqual(entry["days_since"], 20)
        self.assertEqual(entry["status"], "drifting")

    def test_only_logger_can_delete(self):
        _, interaction = self.interact(self.sam, self.sam_dani)
        code, _ = self.request("DELETE", "/api/interactions/%d/" % interaction["id"], self.dani)
        self.assertEqual(code, 403)
        code, _ = self.request("DELETE", "/api/interactions/%d/" % interaction["id"], self.eve)
        self.assertEqual(code, 403)
        code, _ = self.request("DELETE", "/api/interactions/999/", self.sam)
        self.assertEqual(code, 404)

    def test_delete_does_not_touch_events(self):
        _, send = self.request("POST", "/api/sends/", self.sam, {
            "receiver_id": self.dani.id, "catalog_id": self.book.id, "note": "hi",
        })
        self.request("POST", "/api/sends/%d/verdict/" % send["id"], self.dani, {"verdict": "ok"})
        event = Event.query.filter_by(kind="verdict").first()
        # An interaction id that happens to match the event id still only deletes interactions.
        _, interaction = self.interact(self.sam, self.sam_dani)
        self.assertEqual(interaction["id"], event.id)
        self.request("DELETE", "/api/interactions/%d/" % interaction["id"], self.sam)
        self.assertEqual(Event.query.count(), 1)
        self.assertTrue(self.orbit()[0]["has_interacted"])

    def test_unfriending_removes_interactions(self):
        self.interact(self.sam, self.sam_dani)
        self.request("DELETE", "/api/friends/%d/" % self.dani.id, self.sam)
        self.assertEqual(Interaction.query.count(), 0)


class CheckInGoalTests(OrbitBase):
    def url(self, friendship):
        return "/api/friendships/%d/" % friendship.id

    def test_update_goal(self):
        code, friendship = self.request("PATCH", self.url(self.sam_dani), self.dani, {"check_in_days": 7})
        self.assertEqual(code, 200)
        self.assertEqual(friendship["check_in_days"], 7)
        # The goal is shared, so the other friend sees it too.
        self.assertEqual(self.orbit(self.sam)[0]["check_in_days"], 7)

    def test_invalid_goal(self):
        for value in [0, -3, "7", 7.5, True, None]:
            code, _ = self.request("PATCH", self.url(self.sam_dani), self.sam, {"check_in_days": value})
            self.assertEqual(code, 400, value)

    def test_friendship_checks(self):
        code, _ = self.request("PATCH", "/api/friendships/999/", self.sam, {"check_in_days": 7})
        self.assertEqual(code, 404)
        code, _ = self.request("PATCH", self.url(self.sam_dani), self.eve, {"check_in_days": 7})
        self.assertEqual(code, 403)
        code, _ = self.request("PATCH", self.url(self.sam_zach), self.sam, {"check_in_days": 7})
        self.assertEqual(code, 403)


class DashboardTests(OrbitBase):
    def dashboard(self, user=None):
        code, data = self.request("GET", "/api/dashboard/", user or self.sam)
        self.assertEqual(code, 200)
        return data

    def test_requires_login(self):
        code, _ = self.request("GET", "/api/dashboard/")
        self.assertEqual(code, 401)

    def test_empty_user(self):
        self.assertEqual(self.dashboard(self.eve), {
            "orbit": [], "drifting": [], "overlaps": [], "upcoming_plans": [], "pending_requests": [],
        })

    def test_full_dashboard(self):
        kai, sam_kai = self.make_friend("kai")
        self.interact(self.sam, self.sam_dani, days_ago=1)
        self.interact(self.sam, sam_kai, days_ago=30)
        self.request("POST", "/api/home-dates/", self.sam, {"start_date": days_from_now(10), "end_date": days_from_now(20)})
        self.request("POST", "/api/home-dates/", self.dani, {"start_date": days_from_now(15), "end_date": days_from_now(25)})
        self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "someday"})
        self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "soon", "date": days_from_now(3)})
        self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "today", "date": days_from_now(0)})
        self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "past", "date": days_from_now(-3)})

        data = self.dashboard()
        self.assertEqual([e["name"] for e in data["orbit"]], ["kai", "dani"])
        self.assertEqual([e["name"] for e in data["drifting"]], ["kai"])
        self.assertEqual([o["friend"]["id"] for o in data["overlaps"]], [self.dani.id])
        self.assertEqual([p["title"] for p in data["upcoming_plans"]], ["today", "soon", "someday"])
        self.assertEqual([r["sender"]["id"] for r in data["pending_requests"]], [self.zach.id])

    def test_matches_individual_endpoints(self):
        self.interact(self.sam, self.sam_dani, days_ago=20)
        self.request("POST", "/api/home-dates/", self.sam, {"start_date": days_from_now(1), "end_date": days_from_now(5)})
        self.request("POST", "/api/home-dates/", self.dani, {"start_date": days_from_now(3), "end_date": days_from_now(9)})
        data = self.dashboard()
        _, orbit = self.request("GET", "/api/orbit/", self.sam)
        _, overlaps = self.request("GET", "/api/overlaps/", self.sam)
        _, friends = self.request("GET", "/api/friends/", self.sam)
        self.assertEqual(data["orbit"], orbit["friends"])
        self.assertEqual(data["drifting"], orbit["friends"])
        self.assertEqual(data["overlaps"], overlaps["overlaps"])
        self.assertEqual(data["pending_requests"], friends["requests"])

    def test_only_shows_own_data(self):
        # eve has her own friend and plan; none of it should leak to sam.
        friendship = Friendship(sender_id=self.eve.id, receiver_id=self.zach.id)
        friendship.accepted = True
        db.session.add(friendship)
        db.session.commit()
        self.request("POST", "/api/plans/", self.eve, {"friend_id": self.zach.id, "title": "secret"})
        data = self.dashboard()
        self.assertNotIn("secret", [p["title"] for p in data["upcoming_plans"]])
        self.assertNotIn(self.eve.id, [e["friend_id"] for e in data["orbit"]])
        # zach's request to sam is still pending, even though zach is friends with eve.
        self.assertEqual(self.dashboard(self.zach)["pending_requests"], [])


class MalformedBodyTests(OrbitBase):
    def raw(self, method, path, data):
        headers = {"Authorization": "Bearer " + self.sam.session_token}
        response = self.client.open(path, method=method, headers=headers, data=data)
        return response.status_code

    def test_every_new_write_endpoint_rejects_bad_bodies(self):
        _, item = self.request("POST", "/api/shelf/", self.sam, {"catalog_id": self.song.id, "shelf": "now"})
        _, plan = self.request("POST", "/api/plans/", self.sam, {"friend_id": self.dani.id, "title": "x"})
        _, home = self.request("POST", "/api/home-dates/", self.sam, {"start_date": days_from_now(1), "end_date": days_from_now(2)})
        endpoints = [
            ("POST", "/api/shelf/"),
            ("PATCH", "/api/shelf/%d/" % item["id"]),
            ("POST", "/api/plans/"),
            ("PATCH", "/api/plans/%d/" % plan["id"]),
            ("POST", "/api/home-dates/"),
            ("PATCH", "/api/home-dates/%d/" % home["id"]),
            ("POST", "/api/friendships/%d/interactions/" % self.sam_dani.id),
            ("PATCH", "/api/friendships/%d/" % self.sam_dani.id),
        ]
        bad_bodies = ["", "not json", "{\"shelf\": ", "[1, 2]", "\"text\"", "5", "null", b"\xff\xfe"]
        for method, path in endpoints:
            for data in bad_bodies:
                self.assertEqual(self.raw(method, path, data), 400, "%s %s %r" % (method, path, data))

    def test_bad_id_types(self):
        for value in [True, "1", 1.0, [1], {"id": 1}, 0, -1, 2**70]:
            code, _ = self.request("POST", "/api/shelf/", self.sam, {"catalog_id": value, "shelf": "now"})
            self.assertEqual(code, 400, value)
            code, _ = self.request("POST", "/api/plans/", self.sam, {"friend_id": value, "title": "x"})
            self.assertEqual(code, 400, value)
        _, shelf = self.request("GET", "/api/shelf/", self.sam)
        _, plans = self.request("GET", "/api/plans/", self.sam)
        self.assertEqual(shelf["items"], [])
        self.assertEqual(plans["plans"], [])

    def test_check_in_goal_limits(self):
        for value in [366, 10**30]:
            code, _ = self.request("PATCH", "/api/friendships/%d/" % self.sam_dani.id, self.sam, {"check_in_days": value})
            self.assertEqual(code, 400, value)
        for value in [1, 365]:
            code, _ = self.request("PATCH", "/api/friendships/%d/" % self.sam_dani.id, self.sam, {"check_in_days": value})
            self.assertEqual(code, 200, value)


class RingTests(OrbitBase):
    def test_orbit_and_friend_page_agree(self):
        self.sam_dani.timestamp = int(time.time()) - 30 * DAY
        db.session.commit()
        cases = [(None, 30, "outer"), (12, 12, "outer"), (6, 6, "middle"), (4, 4, "middle"), (3, 3, "inner"), (0, 0, "inner")]
        for days_ago, days, ring in cases:
            if days_ago is not None:
                self.assertEqual(self.interact(self.sam, self.sam_dani, days_ago=days_ago)[0], 201)
            [entry] = self.orbit()
            code, page = self.request("GET", "/api/users/%d/" % self.dani.id, self.sam)
            self.assertEqual(code, 200)
            self.assertEqual((entry["days_since"], entry["ring"]), (days, ring))
            self.assertEqual((page["signal_days"], page["ring"]), (days, ring))
            _, page = self.request("GET", "/api/users/%d/" % self.sam.id, self.dani)
            self.assertEqual((page["signal_days"], page["ring"]), (days, ring))
            _, friends = self.request("GET", "/api/friends/", self.sam)
            self.assertEqual((friends["friends"][0]["signal_days"], friends["friends"][0]["ring"]), (days, ring))
