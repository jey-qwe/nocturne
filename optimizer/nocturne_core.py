import math
from typing import Optional
import numpy as np


class EvolutionaryOptimizer:
    def __init__(self, C: Optional[np.ndarray] = None, sigma: float = 1.0) -> None:
        if C is None:
            self.C = np.eye(4)
        else:
            self.C = np.array(C, dtype=float)

        if self.C.shape != (4, 4):
            raise ValueError("Covariance matrix C must be of shape 4x4")

        self.sigma = sigma

    def check_manifold_trigger(self, tau: float = 1.0, T: float = 0.1) -> dict:
        # Calculate trace Tr(C)
        tr_c = float(np.trace(self.C))

        # Calculate panic measure: x = (sigma**2 * Tr(C) - tau) / T
        x = (self.sigma**2 * tr_c - tau) / T

        # Calculate P_shield via sigmoid: 1 / (1 + exp(-x))
        try:
            p_shield = 1.0 / (1.0 + math.exp(-x))
        except OverflowError:
            p_shield = 0.0 if x < 0 else 1.0

        return {
            "p_shield": p_shield,
            "shield_active": p_shield > 0.8
        }
