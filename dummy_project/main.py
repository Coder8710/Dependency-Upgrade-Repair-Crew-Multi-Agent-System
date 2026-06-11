from sqlalchemy import create_engine, text
from pydantic import BaseModel

def run_query():
    engine = create_engine("sqlite:///:memory:")
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1"))
    return list(result)

class User(BaseModel):
    name: str

def create_user_from_dict(data_dict):
    return User.model_validate(data_dict)