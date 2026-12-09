"""Past weeks of a group, with everyone's voice clips in order."""

from flask import Blueprint

from db import Group, Prompt, Answer
from routes.groups import this_week
from utils import success_response, failure_response, require_user

episodes_bp = Blueprint("episodes", __name__)


@episodes_bp.route("/api/groups/<int:group_id>/episodes/", methods=["GET"])
@require_user
def get_episodes(user, group_id):
    """Returns past weeks that have voice answers, newest first, each with its clips in the order
    they were recorded."""
    group = Group.query.filter_by(id=group_id).first()
    if group is None:
        return failure_response("Group not found")
    if user not in group.members:
        return failure_response("Not your group", 403)
    prompts = (
        Prompt.query.filter(Prompt.group_id == group.id, Prompt.week_start < this_week())
        .order_by(Prompt.week_start.desc())
        .all()
    )
    episodes = []
    for prompt in prompts:
        answers = (
            Answer.query.filter(Answer.prompt_id == prompt.id, Answer.audio_url != None)
            .order_by(Answer.timestamp)
            .all()
        )
        if len(answers) == 0:
            continue
        episodes.append({
            "prompt_id": prompt.id,
            "text": prompt.text,
            "week_start": prompt.week_start.isoformat(),
            "audio_url": prompt.episode.audio_url if prompt.episode is not None else None,
            "clips": [{
                "user": answer.user.simple_serialize(),
                "audio_url": answer.audio_url,
                "photo_url": answer.photo_url,
                "timestamp": answer.timestamp,
            } for answer in answers],
        })
    return success_response({"episodes": episodes})
