import numpy as np
import pandas as pd
from main import (
    get_combined_sales,
    get_dtype_counts,
    compute_stats,
    resize_image,
    create_token,
    decode_token,
)


def test_combined_sales():
    df = get_combined_sales()
    assert len(df) == 3
    assert list(df["product"]) == ["apple", "banana", "cherry"]


def test_dtype_counts():
    result = get_dtype_counts([])
    assert result["flags"] == [True, False, True]
    assert result["nums"] == [1, 2, 3]


def test_compute_stats():
    result = compute_stats([10, 20, 30])
    assert result["mean"] == 20.0
    assert result["sum"] == 60


def test_resize_image():
    result = resize_image(100, 100)
    assert result[0] <= 100
    assert result[1] <= 100


def test_jwt_roundtrip():
    payload = {"user": "alice", "role": "admin"}
    token = create_token(payload, "my-secret")
    decoded = decode_token(token, "my-secret")
    assert decoded["user"] == "alice"
    assert decoded["role"] == "admin"
