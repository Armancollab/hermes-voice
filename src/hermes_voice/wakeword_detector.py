from pathlib import Path

import numpy as np
from dataclasses import dataclass
from loguru import logger

from openwakeword.model import Model


@dataclass
class WakeWordConfig:
    model_path: str | None = None
    model_name: str = "Jarvis"
    threshold: float = 0.5
    debounce: float = 2.0


class WakeWordDetector:
    def __init__(self, config: WakeWordConfig):
        self._config = config
        self._model = None
        self._names: list[str] = []

        if config.model_path:
            self.load_custom_model(config.model_path)
        else:
            self.load_default_model()

        if not self._names:
            raise RuntimeError("No wake word models loaded")

        logger.info(
            f"Wake word detector ready: {self._names} "
            f"(threshold={config.threshold}, debounce={config.debounce}s)"
        )

    def predict(self, chunk: np.ndarray) -> dict[str, float]:
        return self._model.predict(chunk)

    def load_default_model(self) -> None:
        # Get bundled model from models/ directory relative to project root
        bundle_dir = Path(__file__).parent.parent.parent / "models"
        model_path = bundle_dir / "jarvis.onnx"

        if not model_path.exists():
            raise FileNotFoundError(
                f"Default wake word model not found at {model_path}"
            )

        self._model = Model(wakeword_models=[str(model_path)], inference_framework="onnx")
        self._names.append(self._config.model_name)
        logger.info(f"Loaded default model from {model_path}")

    def load_custom_model(self, path: str) -> None:
        model_path = Path(path)
        if not model_path.exists():
            raise FileNotFoundError(f"Custom wake word model not found: {path}")

        name = self._config.model_name or model_path.stem
        self._model = Model(wakeword_models=[str(model_path)], inference_framework="onnx")
        self._names.append(name)