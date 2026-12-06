from __future__ import annotations

from math import exp
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from schemas import ModelMode, PredictionRequest


THRESHOLD = 0.5
ARTIFACT_NAMES = ("diabetes_model.joblib", "scaler.joblib", "model_features.joblib")


class Predictor:
    def __init__(self, directory: Path):
        self.mode: ModelMode = "demo"
        paths = [directory / name for name in ARTIFACT_NAMES]
        available = [path.is_file() for path in paths]
        if not any(available):
            return
        if not all(available):
            missing = ", ".join(path.name for path in paths if not path.is_file())
            raise ValueError(f"Для загрузки обученной модели не хватает файлов: {missing}.")

        # Joblib загружает только доверенные файлы исходного проекта.
        import joblib
        import pandas as pd

        self.pandas = pd
        self.model, self.scaler, self.features = [joblib.load(path) for path in paths]
        self.positive_class_index = list(self.model.classes_).index(1)
        self.mode = "model"

    def predict(self, data: PredictionRequest) -> float:
        if self.mode == "demo":
            # Учебная формула даёт разные ответы для разных входных данных.
            score = (
                -1.5
                + 0.03 * (data.age - 40)
                + 0.07 * (data.bmi - 25)
                + 1.2 * (data.HbA1c_level - 5.5)
                + 0.02 * (data.blood_glucose_level - 100)
                + 0.35 * data.hypertension
                + 0.25 * data.heart_disease
            )
            return 1 / (1 + exp(-score))

        # Используем тот же порядок столбцов, что и при обучении.
        frame = self.pandas.DataFrame([data.model_dump(exclude={"note", "glucose_fasting"})])
        encoded = self.pandas.get_dummies(frame, columns=["gender", "smoking_history"])
        ordered = encoded.reindex(columns=self.features, fill_value=0)
        transformed = self.scaler.transform(ordered)
        return float(self.model.predict_proba(transformed)[0][self.positive_class_index])
