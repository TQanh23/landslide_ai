"""LSA feature schemas."""
import json
import os

def load_feature_schema(schema_path: str = "artifacts/schemas/feature_schema.json") -> dict:
    if os.path.exists(schema_path):
        with open(schema_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}
