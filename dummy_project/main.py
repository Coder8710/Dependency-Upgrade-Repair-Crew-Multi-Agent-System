import pandas as pd
import numpy as np

# BUGGY PYTHON API: uses deprecated df.append() and np.bool()
def add_new_user(df, user_dict):
    # .append() was deprecated in pandas 1.4 and removed in 2.0
    return df.append(user_dict, ignore_index=True)

def is_active(status_code):
    # np.bool() was deprecated in numpy 1.20 and removed in 1.24
    return np.bool(status_code == 1)
