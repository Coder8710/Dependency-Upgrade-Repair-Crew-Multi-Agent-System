from main import run_query, create_user_from_dict

def test_run_query():
    # Will throw AttributeError in SQLAlchemy 2.0 because Engine object has no attribute 'execute'
    res = run_query()
    assert len(res) == 1
    assert res[0][0] == 1

def test_pydantic_user():
    # Will throw AttributeError in Pydantic 2.0 because parse_obj was removed
    user = create_user_from_dict({"name": "Charlie"})
    assert user.name == "Charlie"
