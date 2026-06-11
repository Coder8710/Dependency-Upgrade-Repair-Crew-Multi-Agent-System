import pandas as pd
import pytest
from main import add_new_user, is_active, run_query

def test_add_new_user():
    df = pd.DataFrame([{"name": "Alice"}])
    res = add_new_user(df, {"name": "Bob"})
    assert len(res) == 2
    assert res.iloc[1]["name"] == "Bob"

def test_is_active():
    assert is_active(1) is True
    assert is_active(0) is False

def test_run_query():
    # Will throw AttributeError in SQLAlchemy 2.0 because Engine object has no attribute 'execute'
    res = run_query()
    assert len(res) == 1
    assert res[0][0] == 1

from main import create_user_from_dict

def test_pydantic_user():
    # Will throw AttributeError in Pydantic 2.0 because parse_obj was removed
    user = create_user_from_dict({"name": "Charlie"})
    assert user.name == "Charlie"

