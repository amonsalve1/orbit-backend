"""Pair questions. Each pair of friends has one open question at a time."""

import json

from flask import Blueprint, request

from db import db, Catalog, Item, Question, QuestionAnswer
from utils import success_response, failure_response, require_user, pair_key, log_event

questions_bp = Blueprint("questions", __name__)

QUESTIONS = {
    "music": [
        "What song would you play on a long drive with me?",
        "What album got you through a hard week?",
        "What song do you skip every time but never delete?",
    ],
    "book": [
        "What book would you hand me without saying why?",
        "Which character do you think I'd get along with?",
        "What book did you pretend to finish?",
    ],
    "game": [
        "What game would we be worst at playing together?",
        "What game world would you actually move to?",
        "What game made you rage quit the hardest?",
    ],
    "show": [
        "What show would you make me watch from episode one?",
        "Which show character is basically me?",
        "What show ending still bothers you?",
    ],
    "general": [
        "What's something small that made your week better?",
        "What's a place you want us to go together?",
        "What's a memory of us you think about a lot?",
        "What are you looking forward to this month?",
        "What's something you've changed your mind about lately?",
    ],
}


def shared_kinds(user_a_id, user_b_id):
    """Returns the kinds (music, book...) both users have on their shelves."""
    kinds = {}
    rows = (
        db.session.query(Item.user_id, Catalog.kind)
        .join(Catalog, Item.catalog_id == Catalog.id)
        .filter(Item.user_id.in_([user_a_id, user_b_id]))
        .distinct()
        .all()
    )
    for user_id, kind in rows:
        kinds.setdefault(kind, set()).add(user_id)
    return sorted(kind for kind, users in kinds.items() if len(users) == 2 and kind in QUESTIONS)


def next_question_text(user_a_id, user_b_id, asked):
    """Picks a question neither of you has had yet, leaning on what you both like."""
    pool = []
    for kind in shared_kinds(user_a_id, user_b_id):
        pool.extend(QUESTIONS[kind])
    pool.extend(QUESTIONS["general"])
    fresh = [text for text in pool if text not in asked]
    if len(fresh) == 0:
        fresh = pool
    return fresh[len(asked) % len(fresh)]


def current_question(user_a_id, user_b_id):
    """Returns the pair's open question, or makes the next one if the last was answered by both.
    The caller commits."""
    key = pair_key(user_a_id, user_b_id)
    questions = Question.query.filter_by(pair_key=key).order_by(Question.id).all()
    if len(questions) > 0 and len(questions[-1].answers) < 2:
        return questions[-1]
    asked = [q.text for q in questions]
    question = Question(pair_key=key, text=next_question_text(user_a_id, user_b_id, asked))
    db.session.add(question)
    db.session.flush()
    return question


@questions_bp.route("/api/questions/<int:question_id>/answer/", methods=["POST"])
@require_user
def answer_question(user, question_id):
    """Answers your pair question, once. Their answer shows up for you after this."""
    question = Question.query.filter_by(id=question_id).first()
    if question is None:
        return failure_response("Question not found")
    ids = [int(i) for i in question.pair_key.split(":")]
    if user.id not in ids:
        return failure_response("Not your question", 403)
    for answer in question.answers:
        if answer.user_id == user.id:
            return failure_response("Already answered", 403)
    body = json.loads(request.data)
    text = body.get("text")
    if text is None:
        return failure_response("Missing text", 400)
    other_id = ids[0] if ids[1] == user.id else ids[1]
    answer = QuestionAnswer(question_id=question.id, user_id=user.id, text=text)
    db.session.add(answer)
    log_event(user.id, other_id, "answer", question.id)
    db.session.commit()
    return success_response(question.serialize(user.id), 201)
