"""Creates the Flask app, connects the database and sockets, and registers every blueprint."""

import os

from flask import Flask

from db import db
from routes.answers import answers_bp
from routes.auth import auth_bp
from routes.dashboard import dashboard_bp
from routes.episodes import episodes_bp
from routes.feed import feed_bp
from routes.friends import friends_bp
from routes.groups import groups_bp
from routes.home_dates import home_dates_bp
from routes.interactions import interactions_bp
from routes.orbit import orbit_bp
from routes.pages import pages_bp
from routes.plans import plans_bp
from routes.profile import profile_bp
from routes.questions import questions_bp
from routes.replies import replies_bp
from routes.search import search_bp
from routes.sends import sends_bp
from routes.shelf import shelf_bp
from sockets import socketio

app = Flask(__name__)
db_filename = "orbit.db"

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL") or "sqlite:///%s" % db_filename
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ECHO"] = True

db.init_app(app)
socketio.init_app(app)
app.register_blueprint(auth_bp)
app.register_blueprint(friends_bp)
app.register_blueprint(pages_bp)
app.register_blueprint(questions_bp)
app.register_blueprint(search_bp)
app.register_blueprint(sends_bp)
app.register_blueprint(groups_bp)
app.register_blueprint(answers_bp)
app.register_blueprint(replies_bp)
app.register_blueprint(feed_bp)
app.register_blueprint(episodes_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(shelf_bp)
app.register_blueprint(plans_bp)
app.register_blueprint(home_dates_bp)
app.register_blueprint(orbit_bp)
app.register_blueprint(interactions_bp)
app.register_blueprint(dashboard_bp)
with app.app_context():
    db.create_all()


if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=8000, debug=True, allow_unsafe_werkzeug=True)
