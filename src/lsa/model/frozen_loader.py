"""Loader for the legacy daily single-point models stored in models/lsa/v1/ (NOT an LSA model; see artifacts/errata/lsa_v1_errata.md E4)."""
import os
import joblib
import json

def load_frozen_lsa(model_name: str = "extra_trees", models_dir: str = "models/lsa/v1"):
    model_path = os.path.join(models_dir, f"{model_name}.joblib")
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"Frozen model not found: {model_path}")
    return joblib.load(model_path)

def load_lsa_manifest(models_dir: str = "models/lsa/v1") -> dict:
    manifest_path = os.path.join(models_dir, "lsa_v1_manifest.json")
    if os.path.exists(manifest_path):
        with open(manifest_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}
