import os

import pandas as pd
import requests
import streamlit as st

from visualization import REFERENCE_URL, build_indicators_figure


API_URL = os.getenv("DIABETES_API_URL", "http://127.0.0.1:8000").rstrip("/")
DEFAULT_VALUES = {
    "age": 45,
    "gender": "Female",
    "bmi": 25.0,
    "hypertension": False,
    "heart_disease": False,
    "smoking_history": "never",
    "HbA1c_level": 5.5,
    "blood_glucose_level": 100,
    "glucose_fasting": False,
}
SAMPLE_VALUES = {**DEFAULT_VALUES, "bmi": 28.5, "HbA1c_level": 6.8, "blood_glucose_level": 140, "glucose_fasting": True}
GENDER_LABELS = {"Female": "Женский", "Male": "Мужской", "Other": "Другое"}
SMOKING_LABELS = {
    "never": "Никогда",
    "former": "Курил раньше",
    "current": "Курит сейчас",
    "not current": "Сейчас не курит",
    "ever": "Курил, статус не уточнён",
    "No Info": "Нет сведений",
}

st.set_page_config(page_title="Оценка риска диабета", layout="wide")


def set_form_values(values):
    for key, value in values.items():
        st.session_state[key] = value


def api_request(method, path, data=None):
    try:
        response = requests.request(method, f"{API_URL}{path}", json=data, timeout=10)
    except requests.RequestException:
        st.error("Сервер API недоступен. Запустите FastAPI и обновите страницу.")
        return None

    if not response.ok:
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        if isinstance(detail, list):
            detail = "; ".join(
                f"{error['loc'][-1]}: {error['msg']}" for error in detail
            )
        st.error(detail or f"Сервер вернул ошибку HTTP {response.status_code}.")
        return None

    return True if response.status_code == 204 else response.json()


st.title("Оценка риска сахарного диабета")
st.caption("Учебное приложение. Используйте вымышленные данные.")
if st.sidebar.button("Заполнить тестовым примером"):
    set_form_values(SAMPLE_VALUES)
if st.sidebar.button("Очистить форму"):
    set_form_values(DEFAULT_VALUES)

for key, value in DEFAULT_VALUES.items():
    st.session_state.setdefault(key, value)

with st.sidebar.form("patient_form"):
    st.number_input("Возраст", min_value=1, max_value=120, key="age")
    st.selectbox("Пол", list(GENDER_LABELS), format_func=GENDER_LABELS.__getitem__, key="gender")
    st.number_input("ИМТ", min_value=10.0, max_value=70.0, step=0.1, key="bmi")
    st.checkbox("Гипертония", key="hypertension")
    st.checkbox("Болезни сердца", key="heart_disease")
    st.selectbox(
        "Статус курения", list(SMOKING_LABELS), format_func=SMOKING_LABELS.__getitem__,
        key="smoking_history",
    )
    st.number_input("HbA1c (%)", min_value=3.0, max_value=15.0, step=0.1, key="HbA1c_level")
    st.number_input("Глюкоза (мг/дл)", min_value=50, max_value=400, key="blood_glucose_level")
    st.checkbox("Глюкоза плазмы измерена натощак", key="glucose_fasting")
    submitted = st.form_submit_button("Рассчитать и сохранить")

if submitted:
    data = {key: st.session_state[key] for key in DEFAULT_VALUES}
    data["hypertension"] = int(data["hypertension"])
    data["heart_disease"] = int(data["heart_disease"])
    data["glucose_fasting"] = data["glucose_fasting"] or None
    st.session_state.last_prediction = api_request("POST", "/predictions", data)

result = st.session_state.get("last_prediction")
if result:
    heading = "Демонстрационный балл" if result["mode"] == "demo" else "Оценка модели"
    risk = "Высокая" if result["risk"] == "high" else "Низкая"
    st.metric(heading, f"{result['probability']:.1%}")
    st.progress(result["probability"])
    st.caption(f"Категория: {risk.lower()}. ID записи: {result['id']}.")
    st.subheader("HbA1c и глюкоза")
    fasting = result["input"].get("glucose_fasting") is True
    st.pyplot(
        build_indicators_figure(result["input"], fasting=fasting),
        alt="Графики измерений HbA1c и глюкозы",
    )
    st.caption(f"Справочные пороги лабораторных тестов. [Источник NIDDK]({REFERENCE_URL}).")
    st.link_button("Скачать графики в PNG", f"{API_URL}/predictions/{result['id']}/visualization.png")

st.subheader("История расчётов")
history = api_request("GET", "/predictions?limit=100")
if history:
    table = []
    for record in history:
        data = record["input"]
        table.append({
            "ID": record["id"],
            "Возраст": data["age"],
            "ИМТ": data["bmi"],
            "HbA1c": data["HbA1c_level"],
            "Глюкоза": data["blood_glucose_level"],
            "Оценка": f"{record['probability']:.1%}",
            "Режим": "Демо" if record["mode"] == "demo" else "Модель",
        })
    st.dataframe(pd.DataFrame(table), hide_index=True, alt="История сохранённых оценок")
    selected_id = st.selectbox("ID записи для удаления", [record["id"] for record in history])
    if st.button("Удалить запись") and api_request("DELETE", f"/predictions/{selected_id}"):
        if result and result["id"] == selected_id:
            st.session_state.pop("last_prediction", None)
        st.rerun()
elif history == []:
    st.info("История пуста.")
