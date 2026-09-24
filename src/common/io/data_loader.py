"""Dataset loading and verification utilities."""
import os
import hashlib
import pandas as pd

def verify_sha256(filepath: str, expected_hash: str) -> bool:
    if not os.path.exists(filepath):
        return False
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest().lower() == expected_hash.lower()

def load_dataset(filepath: str, expected_hash: str = None) -> pd.DataFrame:
    if expected_hash and not verify_sha256(filepath, expected_hash):
        raise ValueError(f"Integrity check failed for {filepath}")
    if filepath.endswith(".parquet"):
        return pd.read_parquet(filepath)
    elif filepath.endswith(".csv"):
        return pd.read_csv(filepath)
    else:
        raise ValueError(f"Unsupported format: {filepath}")
