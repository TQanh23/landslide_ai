"""Inspection of precomputed SHAP values."""
import os
import numpy as np

def load_precomputed_shap(shap_file: str = "results/lsa/explainability/shap_values_extratrees_test.npz"):
    if os.path.exists(shap_file):
        return np.load(shap_file, allow_pickle=True)
    return None
