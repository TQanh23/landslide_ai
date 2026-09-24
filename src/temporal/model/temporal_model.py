"""Temporal trigger model abstract interface."""
from abc import ABC, abstractmethod
import pandas as pd
import numpy as np

class BaseTemporalTriggerModel(ABC):
    @abstractmethod
    def fit(self, X: pd.DataFrame, y: pd.Series):
        pass

    @abstractmethod
    def predict_trigger_probability(self, X: pd.DataFrame) -> np.ndarray:
        pass
