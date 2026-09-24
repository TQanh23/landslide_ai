"""Susceptibility probability prediction."""
import numpy as np
import pandas as pd
from ..model.frozen_loader import load_frozen_lsa

def predict_susceptibility(X: pd.DataFrame, model_name: str = "extra_trees") -> np.ndarray:
    model = load_frozen_lsa(model_name)
    if hasattr(model, "predict_proba"):
        return model.predict_proba(X)[:, 1]
    return model.predict(X)
