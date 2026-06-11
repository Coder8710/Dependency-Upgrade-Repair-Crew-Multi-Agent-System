import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text

def add_new_user(df, user_dict):
    return pd.concat([df, pd.DataFrame([user_dict])], ignore_index=True)

def is_active(status_code):
    return bool(status_code == 1)

def run_query():
    engine = create_engine("sqlite:///:memory:")
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1"))
        return list(result)