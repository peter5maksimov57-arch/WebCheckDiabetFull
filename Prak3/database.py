import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from schemas import ModelMode, PredictionRequest, PredictionResult, RiskLevel


class PredictionDatabase:
    def __init__(self, path: Path):
        self.path = path

    def connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS predictions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    probability REAL NOT NULL CHECK (probability BETWEEN 0 AND 1),
                    risk TEXT NOT NULL CHECK (risk IN ('low', 'high')),
                    mode TEXT NOT NULL CHECK (mode IN ('model', 'demo'))
                )
            """)

    def add(
        self,
        data: PredictionRequest,
        probability: float,
        risk: RiskLevel,
        mode: ModelMode,
    ) -> PredictionResult:
        created_at = datetime.now(timezone.utc)
        with closing(self.connect()) as connection, connection:
            cursor = connection.execute(
                """
                INSERT INTO predictions (created_at, input_json, probability, risk, mode)
                VALUES (?, ?, ?, ?, ?)
                """,
                (created_at.isoformat(), data.model_dump_json(), probability, risk, mode),
            )
            prediction_id = cursor.lastrowid

        return PredictionResult(
            id=prediction_id,
            created_at=created_at,
            input=data,
            probability=probability,
            risk=risk,
            mode=mode,
        )

    def list(self, limit: int, offset: int) -> list[PredictionResult]:
        with closing(self.connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM predictions ORDER BY id DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [self.to_result(row) for row in rows]

    def get(self, prediction_id: int) -> PredictionResult | None:
        with closing(self.connect()) as connection:
            row = connection.execute(
                "SELECT * FROM predictions WHERE id = ?", (prediction_id,)
            ).fetchone()
        return self.to_result(row) if row is not None else None

    def delete(self, prediction_id: int) -> bool:
        with closing(self.connect()) as connection, connection:
            cursor = connection.execute(
                "DELETE FROM predictions WHERE id = ?", (prediction_id,)
            )
            return cursor.rowcount == 1

    @staticmethod
    def to_result(row: sqlite3.Row) -> PredictionResult:
        return PredictionResult(
            id=row["id"],
            created_at=row["created_at"],
            input=PredictionRequest.model_validate_json(row["input_json"]),
            probability=row["probability"],
            risk=row["risk"],
            mode=row["mode"],
        )
