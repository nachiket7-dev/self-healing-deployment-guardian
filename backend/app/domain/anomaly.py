"""Advisory anomaly score. It is shown beside the thresholds and can never trigger an action.

An Isolation Forest is trained on healthy windows. If anything about it fails, `score` returns None
and the thresholds carry on, because they never depended on it.

scikit-learn is loaded only when a model is trained: it needs more memory than the rest of the server together.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .policy import Window

if TYPE_CHECKING:
    from sklearn.ensemble import IsolationForest


def _features(w: Window, prev: Window | None, window_seconds: float) -> list[float]:
    d_p95 = w.p95_ms - prev.p95_ms if prev else 0.0
    d_err = w.error_rate - prev.error_rate if prev else 0.0
    return [w.error_rate, w.p50_ms, w.p95_ms, w.requests / window_seconds, d_p95, d_err]


class AnomalyScorer:
    def __init__(self, window_seconds: float, seed: int = 0):
        self.window_seconds = window_seconds
        self.seed = seed
        self._model: IsolationForest | None = None

    def fit(self, windows: list[Window]) -> AnomalyScorer:
        from sklearn.ensemble import IsolationForest

        rows = []
        for prev, cur in zip([None, *windows[:-1]], windows, strict=True):
            rows.append(_features(cur, prev, self.window_seconds))
        self._model = IsolationForest(n_estimators=150, random_state=self.seed).fit(np.array(rows))
        return self

    def score(self, window: Window, prev: Window | None) -> float | None:
        """Score in (0, 1); higher is stranger. None if the model is missing or fails."""
        try:
            if self._model is None:
                return None
            x = np.array([_features(window, prev, self.window_seconds)])
            return float(-self._model.score_samples(x)[0])
        except Exception:  # advisory only: never let it break the controller
            return None
