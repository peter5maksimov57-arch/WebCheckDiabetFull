import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path as FilePath

from fastapi import FastAPI, HTTPException, Path, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from database import PredictionDatabase
from predictor import THRESHOLD, Predictor
from schemas import AppInfo, ErrorResponse, InvalidRequest, PredictionRequest, PredictionResult
from visualization import build_result_png


PROJECT_DIR = FilePath(__file__).resolve().parent
WEB_DIR = PROJECT_DIR / "web"
SWAGGER_DIR = PROJECT_DIR / "swagger"
SHOW_API_DOCS = os.getenv("DIABETES_SHOW_API_DOCS", "1") == "1"
APP_NAME = "Учебное API оценки риска диабета"
APP_VERSION = "1.0.0"
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_path = FilePath(os.getenv("DIABETES_DB_PATH", str(PROJECT_DIR / "predictions.db")))
    app.state.database = PredictionDatabase(database_path)
    app.state.database.initialize()
    app.state.predictor = None
    app.state.model_error = None
    try:
        model_dir = FilePath(os.getenv("DIABETES_MODEL_DIR", str(PROJECT_DIR)))
        app.state.predictor = Predictor(model_dir)
    except Exception:
        logger.exception("Не удалось загрузить файлы модели")
        app.state.model_error = "Проверьте комплект файлов модели и версии библиотек."
    yield


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="Практическое задание № 3. Расчёт по учебным данным и история результатов в SQLite.",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url="/openapi.json" if SHOW_API_DOCS else None,
)
app.mount("/assets", StaticFiles(directory=WEB_DIR), name="assets")

if SHOW_API_DOCS:
    app.mount("/swagger-assets", StaticFiles(directory=SWAGGER_DIR), name="swagger-assets")

    @app.get("/docs", include_in_schema=False)
    def swagger_docs(request: Request):
        root = request.scope.get("root_path", "").rstrip("/")
        return get_swagger_ui_html(
            openapi_url=f"{root}/openapi.json",
            title=f"{APP_NAME} — Swagger UI",
            swagger_js_url=f"{root}/swagger-assets/swagger-ui-bundle.js",
            swagger_css_url=f"{root}/swagger-assets/swagger-ui.css",
            swagger_favicon_url=f"{root}/swagger-assets/favicon-32x32.png",
            swagger_ui_parameters={"validatorUrl": None},
        )


STORAGE_ERROR = {"model": ErrorResponse, "description": "Сервис временно недоступен"}
NOT_FOUND = {"model": ErrorResponse, "description": "Запись не найдена"}
VALIDATION_ERROR = {"model": InvalidRequest, "description": "Проверьте типы и значения полей"}


@app.exception_handler(RequestValidationError)
async def handle_invalid_request(request: Request, error: RequestValidationError):
    # Возвращаем описание ошибки без исходного значения, например NaN.
    details = [
        {key: issue[key] for key in ("loc", "msg", "type")}
        for issue in error.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": details})


@app.exception_handler(sqlite3.Error)
async def handle_database_error(request: Request, error: sqlite3.Error):
    logger.error("Ошибка обращения к SQLite", exc_info=error)
    return JSONResponse(status_code=503, content={"detail": "Хранилище результатов временно недоступно."})


@app.get("/", include_in_schema=False)
def open_application():
    return FileResponse(WEB_DIR / "index.html", media_type="text/html")


@app.post(
    "/predictions",
    response_model=PredictionResult,
    status_code=status.HTTP_201_CREATED,
    summary="Рассчитать и сохранить результат",
    responses={422: VALIDATION_ERROR, 503: STORAGE_ERROR},
)
def create_prediction(data: PredictionRequest, request: Request):
    predictor = request.app.state.predictor
    if predictor is None:
        raise HTTPException(status_code=503, detail=request.app.state.model_error)

    try:
        probability = predictor.predict(data)
    except Exception as error:
        logger.exception("Ошибка расчёта")
        raise HTTPException(status_code=503, detail="Модель не смогла выполнить расчёт.") from error

    risk = "high" if probability >= THRESHOLD else "low"
    return request.app.state.database.add(data, probability, risk, predictor.mode)


@app.get(
    "/predictions",
    response_model=list[PredictionResult],
    summary="Получить историю от новых записей к старым",
    responses={422: VALIDATION_ERROR, 503: STORAGE_ERROR},
)
def list_predictions(
    request: Request,
    limit: int = Query(50, ge=1, le=100, description="Число записей на странице"),
    offset: int = Query(0, ge=0, le=2**63 - 1, description="Сколько свежих записей пропустить"),
):
    return request.app.state.database.list(limit, offset)


@app.get(
    "/predictions/{prediction_id}",
    response_model=PredictionResult,
    summary="Получить результат по ID",
    responses={404: NOT_FOUND, 422: VALIDATION_ERROR, 503: STORAGE_ERROR},
)
def get_prediction(request: Request, prediction_id: int = Path(ge=1, le=2**63 - 1)):
    result = request.app.state.database.get(prediction_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Запись с ID {prediction_id} не найдена.")
    return result


@app.get(
    "/predictions/{prediction_id}/visualization.png",
    response_class=Response,
    summary="Скачать шкалу оценки, HbA1c и глюкозу в PNG",
    responses={
        200: {"content": {"image/png": {"schema": {"type": "string", "format": "binary"}}}},
        404: NOT_FOUND,
        422: VALIDATION_ERROR,
        503: STORAGE_ERROR,
    },
)
def download_visualization(request: Request, prediction_id: int = Path(ge=1, le=2**63 - 1)):
    result = get_prediction(request, prediction_id)
    return Response(
        content=build_result_png(result),
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="assessment-{prediction_id}.png"'},
    )


@app.delete(
    "/predictions/{prediction_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Удалить результат по ID",
    responses={404: NOT_FOUND, 422: VALIDATION_ERROR, 503: STORAGE_ERROR},
)
def delete_prediction(request: Request, prediction_id: int = Path(ge=1, le=2**63 - 1)):
    if not request.app.state.database.delete(prediction_id):
        raise HTTPException(status_code=404, detail=f"Запись с ID {prediction_id} не найдена.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/info", response_model=AppInfo, summary="Получить сведения о приложении")
def get_info(request: Request):
    predictor = request.app.state.predictor
    return AppInfo(
        name=APP_NAME,
        version=APP_VERSION,
        storage="SQLite",
        mode=predictor.mode if predictor is not None else None,
        model_error=request.app.state.model_error,
        high_risk_threshold=THRESHOLD,
        docs_url="/docs" if SHOW_API_DOCS else None,
        purpose="Демонстрация работы REST API на учебных данных.",
    )
