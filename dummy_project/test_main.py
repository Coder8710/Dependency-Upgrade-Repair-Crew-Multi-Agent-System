import jwt
from main import run_query, create_user_from_dict, app, decode_token_insecure

def test_run_query():
    res = run_query()
    assert len(res) == 1
    assert res[0][0] == 1

def test_pydantic_user():
    user = create_user_from_dict({"name": "Charlie"})
    assert user.name == "Charlie"

def test_flask_app():
    with app.test_client() as client:
        client.get('/')
        assert app.config.get('SETUP_DONE') is True

def test_jwt_decode():
    token = jwt.encode({"user": "admin"}, "secret", algorithm="HS256")
    if isinstance(token, bytes):
        token = token.decode("utf-8")
    
    decoded = decode_token_insecure(token)
    assert decoded["user"] == "admin"
