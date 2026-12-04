import datetime
import io
import json
import shutil
import tempfile

import routes.answers
import services.storage
from test_new_features import OrbitTestCase
from db import db, Group, Prompt, Answer, Episode, Event
from routes.groups import this_week


class GroupBase(OrbitTestCase):
    def setUp(self):
        super().setUp()
        self.upload_dir = tempfile.mkdtemp()
        services.storage.UPLOAD_DIR = self.upload_dir
        routes.answers.UPLOAD_DIR = self.upload_dir
        self.group = Group(name="the group chat", timezone="America/New_York")
        self.group.members.extend([self.sam, self.dani])
        db.session.add(self.group)
        db.session.commit()

    def tearDown(self):
        shutil.rmtree(self.upload_dir)
        super().tearDown()

    def add_prompt(self, weeks_ago=0, text="what did you eat today"):
        prompt = Prompt(group_id=self.group.id, text=text, week_start=this_week() - datetime.timedelta(weeks=weeks_ago))
        db.session.add(prompt)
        db.session.commit()
        return prompt

    def upload(self, path, user=None, **files):
        headers = {"Authorization": "Bearer " + user.session_token} if user is not None else {}
        data = {field: (io.BytesIO(b"data"), filename) for field, filename in files.items()}
        response = self.client.post(path, headers=headers, data=data, content_type="multipart/form-data")
        return response.status_code, json.loads(response.data)


class GroupTests(GroupBase):
    def test_create_and_list(self):
        code, group = self.request("POST", "/api/groups/", self.dani, {"name": "roommates", "timezone": "America/New_York"})
        self.assertEqual(code, 201)
        self.assertEqual([m["id"] for m in group["members"]], [self.dani.id])
        _, data = self.request("GET", "/api/groups/", self.dani)
        self.assertEqual(sorted(g["name"] for g in data["groups"]), ["roommates", "the group chat"])
        _, data = self.request("GET", "/api/groups/", self.eve)
        self.assertEqual(data["groups"], [])
        code, data = self.request("POST", "/api/groups/", self.dani, {})
        self.assertEqual((code, data["error"]), (400, "Missing name"))

    def test_add_member(self):
        friendship = self.request("POST", "/api/friends/", self.sam, {"username": "eve"})[1]
        self.request("POST", "/api/friends/%d/" % friendship["id"], self.eve, {"accepted": True})
        code, group = self.request("POST", "/api/groups/%d/members/" % self.group.id, self.sam, {"username": "eve"})
        self.assertEqual(code, 201)
        self.assertIn(self.eve.id, [m["id"] for m in group["members"]])

    def test_add_member_failures(self):
        path = "/api/groups/%d/members/" % self.group.id
        code, data = self.request("POST", "/api/groups/999/members/", self.sam, {"username": "eve"})
        self.assertEqual((code, data["error"]), (404, "Group not found"))
        code, data = self.request("POST", path, self.eve, {"username": "eve"})
        self.assertEqual((code, data["error"]), (403, "Not your group"))
        code, data = self.request("POST", path, self.sam, {})
        self.assertEqual((code, data["error"]), (400, "Missing username"))
        code, data = self.request("POST", path, self.sam, {"username": "nobody"})
        self.assertEqual((code, data["error"]), (404, "User not found"))
        code, data = self.request("POST", path, self.sam, {"username": "dani"})
        self.assertEqual((code, data["error"]), (403, "Already a member"))
        code, data = self.request("POST", path, self.sam, {"username": "zach"})
        self.assertEqual((code, data["error"]), (403, "Not friends"))

    def test_prompts(self):
        self.add_prompt(weeks_ago=1, text="last week")
        path = "/api/groups/%d/prompts/" % self.group.id
        code, prompt = self.request("POST", path, self.sam, {"text": "this week"})
        self.assertEqual(code, 201)
        self.assertEqual(prompt["week_start"], this_week().isoformat())
        code, data = self.request("GET", path, self.dani)
        self.assertEqual(code, 200)
        self.assertEqual([p["text"] for p in data["prompts"]], ["this week", "last week"])

    def test_prompt_failures(self):
        path = "/api/groups/%d/prompts/" % self.group.id
        code, data = self.request("POST", "/api/groups/999/prompts/", self.sam, {"text": "hi"})
        self.assertEqual((code, data["error"]), (404, "Group not found"))
        code, data = self.request("POST", path, self.eve, {"text": "hi"})
        self.assertEqual((code, data["error"]), (403, "Not your group"))
        code, data = self.request("POST", path, self.sam, {})
        self.assertEqual((code, data["error"]), (400, "Missing text"))
        self.request("POST", path, self.sam, {"text": "hi"})
        code, data = self.request("POST", path, self.dani, {"text": "again"})
        self.assertEqual((code, data["error"]), (403, "Prompt already set this week"))
        code, data = self.request("GET", path, self.eve)
        self.assertEqual((code, data["error"]), (403, "Not your group"))


class AnswerTests(GroupBase):
    def test_answer_with_photo_and_audio(self):
        prompt = self.add_prompt()
        code, answer = self.upload("/api/prompts/%d/answers/" % prompt.id, self.sam, photo="me.JPG", audio="me.m4a")
        self.assertEqual(code, 201)
        self.assertTrue(answer["photo_url"].endswith(".jpg"))
        self.assertTrue(answer["audio_url"].endswith(".m4a"))
        response = self.client.get(answer["audio_url"])
        self.assertEqual((response.status_code, response.data), (200, b"data"))
        self.assertEqual(Event.query.filter_by(kind="answer").count(), 0)

    def test_answer_failures(self):
        prompt = self.add_prompt()
        path = "/api/prompts/%d/answers/" % prompt.id
        code, data = self.upload("/api/prompts/999/answers/", self.sam, audio="a.m4a")
        self.assertEqual((code, data["error"]), (404, "Prompt not found"))
        code, data = self.upload(path, self.eve, audio="a.m4a")
        self.assertEqual((code, data["error"]), (403, "Not your group"))
        old = self.add_prompt(weeks_ago=1)
        code, data = self.upload("/api/prompts/%d/answers/" % old.id, self.sam, audio="a.m4a")
        self.assertEqual((code, data["error"]), (403, "Prompt closed"))
        code, data = self.upload(path, self.sam)
        self.assertEqual((code, data["error"]), (400, "Missing photo or audio"))
        code, data = self.upload(path, self.sam, photo="a.gif")
        self.assertEqual((code, data["error"]), (400, "Bad photo type"))
        code, data = self.upload(path, self.sam, audio="a.ogg")
        self.assertEqual((code, data["error"]), (400, "Bad audio type"))
        self.upload(path, self.sam, audio="a.m4a")
        code, data = self.upload(path, self.sam, audio="b.m4a")
        self.assertEqual((code, data["error"]), (403, "Already answered"))


class EpisodeTests(GroupBase):
    def answer(self, prompt, user, timestamp, audio=True, photo=False):
        answer = Answer(
            prompt_id=prompt.id,
            user_id=user.id,
            audio_url="/uploads/%d-%d.m4a" % (prompt.id, user.id) if audio else None,
            photo_url="/uploads/%d-%d.jpg" % (prompt.id, user.id) if photo else None,
        )
        answer.timestamp = timestamp
        db.session.add(answer)
        db.session.commit()

    def test_episodes_from_finished_weeks(self):
        current = self.add_prompt(text="this week")
        last = self.add_prompt(weeks_ago=1, text="last week")
        photos = self.add_prompt(weeks_ago=2, text="photo week")
        older = self.add_prompt(weeks_ago=3, text="older")
        self.answer(current, self.sam, 100)
        self.answer(last, self.dani, 200, photo=True)
        self.answer(last, self.sam, 100)
        self.answer(photos, self.sam, 100, audio=False, photo=True)
        self.answer(older, self.dani, 100)
        db.session.add(Episode(prompt_id=older.id, audio_url="/uploads/older.m4a"))
        db.session.commit()

        code, data = self.request("GET", "/api/groups/%d/episodes/" % self.group.id, self.dani)
        self.assertEqual(code, 200)
        episodes = data["episodes"]
        self.assertEqual([e["text"] for e in episodes], ["last week", "older"])
        self.assertEqual([c["user"]["id"] for c in episodes[0]["clips"]], [self.sam.id, self.dani.id])
        self.assertIsNotNone(episodes[0]["clips"][1]["photo_url"])
        self.assertIsNone(episodes[0]["audio_url"])
        self.assertEqual(episodes[1]["audio_url"], "/uploads/older.m4a")

    def test_episode_failures(self):
        code, data = self.request("GET", "/api/groups/999/episodes/", self.sam)
        self.assertEqual((code, data["error"]), (404, "Group not found"))
        code, data = self.request("GET", "/api/groups/%d/episodes/" % self.group.id, self.eve)
        self.assertEqual((code, data["error"]), (403, "Not your group"))
        code, _ = self.request("GET", "/api/groups/%d/episodes/" % self.group.id)
        self.assertEqual(code, 401)
