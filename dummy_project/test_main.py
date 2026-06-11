from main import run_query, create_user_from_dict, app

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
