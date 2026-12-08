import gzip
import json

import lightgbm as lgb
import numpy as np


class Bundle:
    """A trained model package: version-robust (LightGBM text dump + isotonic arrays, no pickles)."""

    def __init__(self, data: dict):
        self.data = data
        self.timeframe: str = data["timeframe"]
        self.symbols: list[str] = data["symbols"]
        self.params: dict = data["params"]
        self.feature_cols: list[str] = data["feature_cols"]
        self.sides: dict = data["sides"]
        self._boosters: dict = {}

    @classmethod
    def from_bytes(cls, raw: bytes) -> "Bundle":
        return cls(json.loads(gzip.decompress(raw)))

    @staticmethod
    def to_bytes(data: dict) -> bytes:
        return gzip.compress(json.dumps(data).encode(), compresslevel=6)

    def predict(self, row) -> dict[str, float]:
        x = np.array([[float(row[c]) for c in self.feature_cols]])
        out = {}
        for side, s in self.sides.items():
            if side not in self._boosters:
                self._boosters[side] = lgb.Booster(model_str=s["model"])
            raw = float(self._boosters[side].predict(x)[0])
            out[side] = float(np.interp(raw, s["iso_x"], s["iso_y"]))
        return out
