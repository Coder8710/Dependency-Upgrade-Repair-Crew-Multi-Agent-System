from sqlalchemy import create_engine
from pydantic import BaseModel
from flask import Flask
import jwt

def run_query():
    engine = create_engine("sqlite:///:memory:")
    result = engine.execute("SELECT 1")
    return list(result)

class User(BaseModel):
    name: str

def create_user_from_dict(data_dict):
    return User.parse_obj(data_dict)

app = Flask(__name__)

@app.before_first_request
def setup():
    if not app.config.get('SETUP_DONE'):
        app.config['SETUP_DONE'] = True

@app.route('/')
def index():
    return "Hello"

def decode_token_insecure(token):
    # PyJWT 1.x allows verify=False. PyJWT 2.x completely removed it (requires options={"verify_signature": False})
    return jwt.decode(token, verify=False)