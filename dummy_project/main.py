from sqlalchemy import create_engine
from pydantic import BaseModel
from flask import Flask

def run_query():
    engine = create_engine("sqlite:///:memory:")
    result = engine.execute("SELECT 1")
    return list(result)

class User(BaseModel):
    name: str

def create_user_from_dict(data_dict):
    return User.parse_obj(data_dict)

app = Flask(__name__)

def setup():
    app.config['SETUP_DONE'] = True

with app.app_context():
    app.before_first_request(setup)

@app.route('/')
def index():
    return "Hello"