from sqlalchemy import create_engine
from pydantic import BaseModel

def run_query():
    # engine.execute() was deprecated in SQLAlchemy 1.4 and completely removed in 2.0
    # Modern approach requires: with engine.connect() as conn: conn.execute(text("SELECT 1"))
    engine = create_engine("sqlite:///:memory:")
    result = engine.execute("SELECT 1")
    return list(result)

class User(BaseModel):
    name: str

def create_user_from_dict(data_dict):
    # parse_obj() was completely removed in Pydantic 2.0!
    # Modern approach requires: User.model_validate(data_dict)
    return User.parse_obj(data_dict)
