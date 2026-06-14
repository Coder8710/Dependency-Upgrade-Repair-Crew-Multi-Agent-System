import pandas as pd
import numpy as np
from PIL import Image
import jwt


def get_combined_sales():
    df1 = pd.DataFrame({"product": ["apple", "banana"], "sales": [100, 200]})
    df2 = pd.DataFrame({"product": ["cherry"], "sales": [150]})
    combined = pd.concat([df1, df2], ignore_index=True)
    return combined


def get_dtype_counts(arr):
    flags = np.array([True, False, True], dtype=np.bool)
    nums = np.array([1, 2, 3], dtype=int)
    return {"flags": flags.tolist(), "nums": nums.tolist()}


def compute_stats(values):
    arr = np.array(values)
    return {"mean": arr.mean(), "sum": arr.sum()}


def resize_image(width, height):
    img = Image.new("RGB", (200, 200), color=(128, 64, 32))
    img.thumbnail((width, height), Image.Resampling.LANCZOS)
    return img.size


def create_token(payload, secret):
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_token(token, secret):
    return jwt.decode(token, secret, algorithms=["HS256"])