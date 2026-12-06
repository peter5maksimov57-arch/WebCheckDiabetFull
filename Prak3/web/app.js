"use strict";

const form = document.querySelector("#assessment-form");
const calculate = document.querySelector("#calculate");
const formMessage = document.querySelector("#form-message");
const historyMessage = document.querySelector("#history-message");
const historyEmpty = document.querySelector("#history-empty");
const historyTable = document.querySelector("#history-table");
const historyRows = document.querySelector("#history-rows");
const serviceStatus = document.querySelector("#service-status");
const previous = document.querySelector("#previous");
const next = document.querySelector("#next");
const refresh = document.querySelector("#refresh");
const deleteDialog = document.querySelector("#delete-dialog");

const pageSize = 10;
const historyLabels = ["Запись", "Дата и время", "Возраст", "Оценка", "Категория"];
const numberFormat = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
const percentFormat = new Intl.NumberFormat("ru-RU", {
  style: "percent",
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const dateFormat = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "short",
  timeStyle: "short",
});
const labels = {
  age: "Возраст",
  gender: "Пол",
  bmi: "ИМТ",
  hypertension: "Гипертония",
  heart_disease: "Болезни сердца",
  smoking_history: "Курение",
  HbA1c_level: "HbA1c",
  blood_glucose_level: "Глюкоза",
  glucose_fasting: "Условия измерения глюкозы",
  note: "Комментарий",
};
const example = {
  age: 45,
  gender: "Female",
  bmi: 28.5,
  hypertension: false,
  heart_disease: false,
  smoking_history: "never",
  HbA1c_level: 6.8,
  blood_glucose_level: 140,
  glucose_fasting: true,
  note: "",
};

let currentRecord = null;
let pageNumber = 0;
let historyRequest = 0;
let recordRequest = 0;
let pendingDeletion = null;


function message(element, text = "", state = "info") {
  element.textContent = text;
  element.dataset.state = state;
  element.hidden = !text;
}


function category(record) {
  return record.risk === "high" ? "Повышенная" : "Низкая";
}


function dateTime(record) {
  return dateFormat.format(new Date(record.created_at));
}


async function request(path, options) {
  const response = await fetch(path, { signal: AbortSignal.timeout(12000), ...options });
  if (response.status === 204) return null;
  const data = await response.json();
  if (response.ok) return data;
  const error = new Error("Не удалось выполнить действие.");
  error.status = response.status;
  error.details = data.detail;
  throw error;
}


function readableError(error, fallback) {
  if (error.status === 404) return "Запись уже удалена или отсутствует.";
  if (error.status === 503) return "Сервис временно недоступен. Попробуйте позже.";
  return fallback;
}


async function loadService() {
  try {
    const info = await request("/info");
    const modes = {
      model: ["ready", "Модель готова"],
      demo: ["demo", "Демонстрационный режим"],
    };
    const [state, text] = modes[info.mode] || ["error", "Модель недоступна"];
    serviceStatus.dataset.state = state;
    serviceStatus.textContent = text;
    const docs = document.querySelector("#api-docs");
    docs.hidden = !info.docs_url;
    const threshold = document.querySelector("#score-threshold");
    threshold.textContent = "Порог повышенной категории модели — " + numberFormat.format(info.high_risk_threshold * 100) + " %";
    threshold.hidden = false;
  } catch {
    serviceStatus.dataset.state = "error";
    serviceStatus.textContent = "Нет связи с приложением";
  }
}


function clearFormError() {
  message(formMessage);
  form.querySelectorAll("[aria-invalid]").forEach((input) => input.removeAttribute("aria-invalid"));
}


function fillExample() {
  clearFormError();
  for (const [name, value] of Object.entries(example)) {
    const field = form.elements[name];
    if (field.type === "checkbox") field.checked = value;
    else field.value = value;
  }
  form.elements.age.focus();
}


function requestBody() {
  const data = Object.fromEntries(new FormData(form));
  for (const name of ["age", "bmi", "HbA1c_level", "blood_glucose_level"]) {
    data[name] = Number(data[name]);
  }
  for (const name of ["hypertension", "heart_disease"]) {
    data[name] = Number(form.elements[name].checked);
  }
  data.glucose_fasting = form.elements.glucose_fasting.checked || null;
  data.note = data.note.trim() || null;
  return data;
}


function handleFormError(error) {
  const errors = Array.isArray(error.details) ? error.details : [];
  const fields = [...new Set(errors.map((item) => item.loc?.at(-1)))].filter((name) => labels[name]);
  if (error.status === 422 && fields.length) {
    for (const name of fields) form.elements[name].setAttribute("aria-invalid", "true");
    message(formMessage, "Проверьте поля: " + fields.map((name) => labels[name]).join(", ") + ".", "error");
    form.elements[fields[0]].focus();
    return;
  }
  message(formMessage, readableError(error, "Расчёт не выполнен. Попробуйте ещё раз."), "error");
}


function showFastingThresholds(fasting) {
  document.querySelectorAll(".glucose-marker").forEach((marker) => { marker.hidden = !fasting; });
  document.querySelector("#glucose-legend").hidden = !fasting;
  document.querySelector("#glucose-context").textContent = fasting
    ? "Глюкоза плазмы натощак. На графике показаны справочные пороги."
    : "Пороги для глюкозы доступны при измерении натощак.";
}


function optionLabel(name, value) {
  return [...form.elements[name].options].find((option) => option.value === value)?.textContent || value;
}


function renderRecordData(data) {
  const details = document.querySelector("#record-data");
  const values = {
    age: numberFormat.format(data.age) + " лет",
    gender: optionLabel("gender", data.gender),
    bmi: numberFormat.format(data.bmi) + " кг/м²",
    hypertension: data.hypertension ? "Есть" : "Нет",
    heart_disease: data.heart_disease ? "Есть" : "Нет",
    smoking_history: optionLabel("smoking_history", data.smoking_history),
    HbA1c_level: numberFormat.format(data.HbA1c_level) + " %",
    blood_glucose_level: numberFormat.format(data.blood_glucose_level) + " мг/дл",
    glucose_fasting: data.glucose_fasting === true ? "Натощак" : data.glucose_fasting === false ? "Не натощак" : "Не указаны",
    note: data.note || "—",
  };
  details.replaceChildren();
  for (const [name, value] of Object.entries(values)) {
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = labels[name];
    description.textContent = value;
    details.append(term, description);
  }
}


function highlightCurrent() {
  for (const row of historyRows.rows) {
    row.dataset.current = String(row.dataset.id === String(currentRecord?.id));
  }
}


function showResult(record) {
  currentRecord = record;
  document.querySelector("#result-body").hidden = !record;
  document.querySelector("#result-empty").hidden = Boolean(record);
  const reference = document.querySelector("#result-reference");
  reference.hidden = !record;
  highlightCurrent();
  if (!record) return;

  reference.textContent = "Запись № " + record.id;
  document.querySelector("#score-label").textContent =
    record.mode === "demo" ? "Демонстрационный балл" : "Оценка модели";
  document.querySelector("#score-value").textContent = percentFormat.format(record.probability);
  const risk = document.querySelector("#risk-label");
  risk.textContent = category(record) + " категория";
  risk.dataset.risk = record.risk;
  document.querySelector("#score-progress").value = record.probability;

  const { HbA1c_level: hba1c, blood_glucose_level: glucose } = record.input;
  document.querySelector("#hba1c-value").textContent = numberFormat.format(hba1c) + " %";
  document.querySelector("#glucose-value").textContent = numberFormat.format(glucose) + " мг/дл";
  document.querySelector("#hba1c-fill").style.setProperty("--width", hba1c / 15 * 100 + "%");
  document.querySelector("#glucose-fill").style.setProperty("--width", glucose / 400 * 100 + "%");
  showFastingThresholds(record.input.glucose_fasting === true);
  document.querySelector("#download-charts").href = "/predictions/" + record.id + "/visualization.png";
  renderRecordData(record.input);
}


async function calculateResult(event) {
  event.preventDefault();
  clearFormError();
  calculate.disabled = true;
  calculate.textContent = "Рассчитываем…";
  const requestId = ++recordRequest;
  try {
    const record = await request("/predictions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(requestBody()),
    });
    if (requestId === recordRequest) {
      showResult(record);
      document.querySelector("#result-title").focus();
    }
    await loadHistory(0);
  } catch (error) {
    handleFormError(error);
  } finally {
    calculate.disabled = false;
    calculate.textContent = "Рассчитать и сохранить";
  }
}


function historyButton(text, action, id, style) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button compact " + style;
  button.textContent = text;
  button.dataset.action = action;
  button.dataset.id = id;
  button.setAttribute("aria-label", text + " запись № " + id);
  return button;
}


function renderHistory(records, more, page) {
  historyRows.replaceChildren();
  for (const record of records) {
    const row = historyRows.insertRow();
    row.dataset.id = record.id;
    row.setAttribute("role", "row");
    const score = (record.mode === "demo" ? "Демо " : "") + percentFormat.format(record.probability);
    const values = ["№ " + record.id, dateTime(record), numberFormat.format(record.input.age), score, category(record)];
    values.forEach((value, index) => {
      const cell = row.insertCell();
      cell.setAttribute("role", "cell");
      const label = document.createElement("span");
      label.className = "mobile-table-label";
      label.setAttribute("aria-hidden", "true");
      label.textContent = historyLabels[index];
      cell.append(label, value);
    });
    const actions = document.createElement("div");
    actions.className = "row-actions";
    actions.append(
      historyButton("Открыть", "open", record.id, "secondary"),
      historyButton("Удалить", "delete", record.id, "text-button delete-button"),
    );
    const actionCell = row.insertCell();
    actionCell.setAttribute("role", "cell");
    actionCell.append(actions);
  }
  highlightCurrent();
  historyTable.hidden = !records.length;
  historyEmpty.hidden = records.length > 0;
  historyEmpty.textContent = "Сохранённых обследований пока нет.";
  document.querySelector("#pagination").hidden = !(page > 0 || more);
  document.querySelector("#page-label").textContent = "Страница " + (page + 1);
  previous.disabled = page === 0;
  next.disabled = !more;
}


async function loadHistory(page = pageNumber) {
  const requestId = ++historyRequest;
  message(historyMessage);
  refresh.disabled = true;
  previous.disabled = true;
  next.disabled = true;
  try {
    let records = await request("/predictions?limit=" + (pageSize + 1) + "&offset=" + page * pageSize);
    if (!records.length && page > 0) {
      page = 0;
      records = await request("/predictions?limit=" + (pageSize + 1));
    }
    if (requestId !== historyRequest) return;
    pageNumber = page;
    renderHistory(records.slice(0, pageSize), records.length > pageSize, pageNumber);
  } catch {
    if (requestId !== historyRequest) return;
    historyEmpty.hidden = true;
    message(historyMessage, "История недоступна. Нажмите «Обновить», чтобы повторить попытку.", "error");
  } finally {
    if (requestId === historyRequest) refresh.disabled = false;
  }
}


async function openRecord(id, button) {
  button.disabled = true;
  const requestId = ++recordRequest;
  message(historyMessage);
  try {
    const result = await request("/predictions/" + id);
    if (requestId === recordRequest) {
      showResult(result);
      document.querySelector("#result-title").focus();
    }
  } catch (error) {
    message(historyMessage, readableError(error, "Не удалось открыть запись."), "error");
  } finally {
    button.disabled = false;
  }
}


async function deleteRecord(id) {
  try {
    await request("/predictions/" + id, { method: "DELETE" });
    if (currentRecord?.id === id) showResult(null);
    await loadHistory();
    if (!historyMessage.textContent) message(historyMessage, "Запись № " + id + " удалена.");
    refresh.focus();
  } catch (error) {
    message(historyMessage, readableError(error, "Не удалось удалить запись."), "error");
  }
}


form.addEventListener("submit", calculateResult);
form.addEventListener("reset", clearFormError);
document.querySelector("#sample").addEventListener("click", fillExample);
refresh.addEventListener("click", () => loadHistory());
previous.addEventListener("click", () => loadHistory(Math.max(0, pageNumber - 1)));
next.addEventListener("click", () => loadHistory(pageNumber + 1));
historyRows.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const id = Number(button.dataset.id);
  if (button.dataset.action === "open") {
    openRecord(id, button);
  } else {
    pendingDeletion = id;
    deleteDialog.returnValue = "";
    document.querySelector("#delete-description").textContent = "Запись № " + id + " будет удалена из истории.";
    deleteDialog.showModal();
  }
});
deleteDialog.addEventListener("close", () => {
  const id = pendingDeletion;
  pendingDeletion = null;
  if (deleteDialog.returnValue === "delete" && id !== null) deleteRecord(id);
});

loadService();
loadHistory();
