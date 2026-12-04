import os
from flask import Flask, render_template
 
 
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
 
    @app.route("/")
    def index():
        return render_template("homepage.html")
 
    #Blueprints get registered here as you build them, e.g.
    from . import auth
    app.register_blueprint(auth.bp)
    return app