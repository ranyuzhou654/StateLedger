"""Offline checks of stored inference using the original MLX request serialization."""
from stateledger.mlx_batch import MLXBatchEngine


class CacheReplay(MLXBatchEngine):
    """Fail before model loading or generation on any missing entry."""

    def __init__(self, model_id: str):
        self.model_id = model_id
        self.batch_size = 1

    def _tokenize(self, messages: list) -> list:
        raise FileNotFoundError("Prediction is absent from the MLX cache, replay stopped")
