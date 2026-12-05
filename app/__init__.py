import os
from flask import Flask, render_template, session, redirect, url_for
 
 
def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY="change-me-before-deploying",
        DATABASE=os.path.join(app.instance_path, "driving.sqlite"),
    )
    if test_config:
        app.config.update(test_config)
 
    os.makedirs(app.instance_path, exist_ok=True)
 
    from . import db
    db.init_app(app)

    from . import auth
    app.register_blueprint(auth.bp)

    @app.route("/")
    def index():
        if "account_id" in session:
            if session.get("account_type") == "INSTRUCTOR":
                return redirect(url_for("auth.instructor_dashboard"))

            elif session.get("account_type") == "STUDENT":
                return redirect(url_for("auth.student_dashboard"))
        return render_template("homepage.html")

    return app