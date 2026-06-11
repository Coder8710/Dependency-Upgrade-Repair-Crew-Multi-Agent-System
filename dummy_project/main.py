import pandas as pd
import numpy as np
from sqlalchemy import create_engine

# BUGGY PYTHON API: uses deprecated df.append() and np.bool()
def add_new_user(df, user_dict):
    # .append() was deprecated in pandas 1.4 and removed in 2.0
    return df.append(user_dict, ignore_index=True)

def is_active(status_code):
    # np.bool() was deprecated in numpy 1.20 and removed in 1.24
    return np.bool(status_code == 1)

def run_query():
    # engine.execute() was deprecated in SQLAlchemy 1.4 and completely removed in 2.0
    # Modern approach requires: with engine.connect() as conn: conn.execute(text("SELECT 1"))
    engine = create_engine("sqlite:///:memory:")
    result = engine.execute("SELECT 1")
    return list(result)

from pydantic import BaseModel

class User(BaseModel):
    name: str

def create_user_from_dict(data_dict):
    # parse_obj() was completely removed in Pydantic 2.0!
    # Modern approach requires: User.model_validate(data_dict)
    return User.parse_obj(data_dict)

