from pathlib import Path

import joblib
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler


SEED = 7150
PROJECT_DIR = Path(__file__).resolve().parent


def load_data():
    local_path = PROJECT_DIR / "diabetes_prediction_dataset.csv"
    if local_path.is_file():
        return pd.read_csv(local_path)

    try:
        import kagglehub
    except ImportError as error:
        raise SystemExit("Добавьте локальный CSV или установите kagglehub.") from error

    directory = Path(kagglehub.dataset_download("iammustafatz/diabetes-prediction-dataset"))
    csv_path = directory / "diabetes_prediction_dataset.csv"
    return pd.read_csv(csv_path)


def train_and_save_model():
    data = load_data().drop_duplicates()
    # Убираем базовые категории при обучении. API дополняет отсутствующие столбцы нулями.
    encoded = pd.get_dummies(data, columns=["gender", "smoking_history"], drop_first=True)
    features = encoded.drop(columns=["diabetes"])
    labels = encoded["diabetes"]

    x_train, x_test, y_train, y_test = train_test_split(
        features, labels, test_size=0.2, random_state=SEED, stratify=labels
    )
    scaler = StandardScaler()
    model = LogisticRegression(random_state=SEED, class_weight="balanced", max_iter=1000)
    model.fit(scaler.fit_transform(x_train), y_train)
    accuracy = model.score(scaler.transform(x_test), y_test)
    print(f"Доля правильных ответов на тестовой выборке: {accuracy:.3f}")

    joblib.dump(model, PROJECT_DIR / "diabetes_model.joblib")
    joblib.dump(scaler, PROJECT_DIR / "scaler.joblib")
    joblib.dump(list(features.columns), PROJECT_DIR / "model_features.joblib")
    print("Модель и параметры предобработки сохранены.")


if __name__ == "__main__":
    train_and_save_model()
