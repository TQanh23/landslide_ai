"""IoT signal cleaning and dynamic acceleration computation."""
import numpy as np
import pandas as pd

def compute_dynamic_magnitude(ax, ay, az):
    return np.sqrt(ax**2 + ay**2 + az**2)
