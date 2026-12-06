from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Gender = Literal["Female", "Male", "Other"]
SmokingHistory = Literal["never", "former", "current", "not current", "ever", "No Info"]
ModelMode = Literal["model", "demo"]
RiskLevel = Literal["low", "high"]

PREDICTION_EXAMPLE = {
    "age": 45,
    "gender": "Female",
    "bmi": 28.5,
    "hypertension": 0,
    "heart_disease": 0,
    "smoking_history": "never",
    "HbA1c_level": 6.8,
    "blood_glucose_level": 140,
    "glucose_fasting": True,
}


class PredictionRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [PREDICTION_EXAMPLE]},
    )

    age: float = Field(ge=1, le=120, strict=True, description="Возраст в годах")
    gender: Gender = Field(description="Категория пола")
    bmi: float = Field(ge=10, le=70, strict=True, description="Индекс массы тела")
    hypertension: int = Field(ge=0, le=1, strict=True, description="Наличие гипертонии, 0 или 1")
    heart_disease: int = Field(ge=0, le=1, strict=True, description="Наличие болезней сердца, 0 или 1")
    smoking_history: SmokingHistory = Field(description="История курения")
    HbA1c_level: float = Field(ge=3, le=15, strict=True, description="HbA1c в процентах")
    blood_glucose_level: int = Field(ge=50, le=400, strict=True, description="Глюкоза в мг/дл")
    glucose_fasting: bool | None = Field(
        default=None, strict=True, description="Глюкоза плазмы измерена натощак. Используется в графиках."
    )
    note: str | None = Field(default=None, max_length=120, description="Комментарий к учебному примеру")


class PredictionResult(BaseModel):
    id: int
    created_at: datetime
    input: PredictionRequest
    probability: float = Field(ge=0, le=1, description="Ответ модели или демонстрационный балл")
    risk: RiskLevel
    mode: ModelMode


class AppInfo(BaseModel):
    name: str
    version: str
    storage: Literal["SQLite"]
    mode: ModelMode | None
    model_error: str | None
    high_risk_threshold: float
    docs_url: str | None = None
    purpose: str


class ErrorResponse(BaseModel):
    detail: str


class ValidationIssue(BaseModel):
    loc: list[str | int]
    msg: str
    type: str


class InvalidRequest(BaseModel):
    detail: list[ValidationIssue]
