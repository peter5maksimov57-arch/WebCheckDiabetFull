from io import BytesIO
from threading import Lock

from matplotlib.figure import Figure

from predictor import THRESHOLD
from schemas import PredictionResult


REFERENCE_URL = "https://www.niddk.nih.gov/health-information/diabetes/overview/tests-diagnosis"
PLOT_LOCK = Lock()


def build_indicators_figure(data, *, fasting=False):
    """Строит графики по входным данным сохранённого расчёта."""
    figure = Figure(figsize=(9.5, 2.4), layout="constrained", facecolor="white")
    draw_indicators(figure.subplots(1, 2), data, fasting=fasting)
    return figure


def draw_indicators(axes, data, *, fasting):
    hba1c_axis, glucose_axis = axes
    hba1c = data["HbA1c_level"]
    glucose = data["blood_glucose_level"]
    hba1c_label = f"{hba1c:g}".replace(".", ",")
    glucose_thresholds = ((100, "100 мг/дл"), (126, "126 мг/дл")) if fasting else ()

    panels = (
        (hba1c_axis, hba1c, f"HbA1c — {hba1c_label} %", 15, ((5.7, "5,7 %"), (6.5, "6,5 %"))),
        (glucose_axis, glucose, f"Глюкоза — {glucose:g} мг/дл", 400, glucose_thresholds),
    )
    for axis, value, title, maximum, thresholds in panels:
        draw_bar(axis, value, title, maximum, color="#397ba6")
        for (threshold, label), color in zip(thresholds, ("#a87112", "#a33440")):
            axis.axvline(threshold, color=color, linestyle="--", ymax=0.65, label=label)
        if thresholds:
            axis.legend(loc="upper right", ncols=2, frameon=False, title="Пороги теста")



def draw_bar(axis, value, title, maximum, *, color):
    axis.barh(0, maximum, height=0.3, color="#e8eeeb")
    axis.barh(0, value, height=0.3, color=color)
    axis.set(xlim=(0, maximum), ylim=(-0.45, 0.75), yticks=[])
    axis.set_title(title, loc="left", color="#173a38", fontweight="bold", fontsize=10)
    axis.grid(axis="x", color="#dbdfe4", linewidth=0.7)
    axis.set_axisbelow(True)
    axis.spines[["left", "right", "top"]].set_visible(False)


def build_result_png(result: PredictionResult) -> bytes:
    data = result.input.model_dump()
    fasting = result.input.glucose_fasting is True
    with PLOT_LOCK, BytesIO() as output:
        figure = Figure(figsize=(9.6, 4.4), layout="constrained", facecolor="white")
        figure.get_layout_engine().set(h_pad=0.15, w_pad=0.24, hspace=0.17)
        figure.suptitle(f"Графики обследования № {result.id}", fontsize=15, fontweight="bold", color="#173a38")
        grid = figure.add_gridspec(3, 2, height_ratios=(1, 1, 0.15))
        score = figure.add_subplot(grid[0, :])
        heading = "Учебный балл" if result.mode == "demo" else "Оценка модели"
        percent = f"{result.probability:.1%}".replace(".", ",")
        category = "повышенная категория" if result.risk == "high" else "низкая категория"
        draw_bar(score, result.probability * 100, f"{heading}   {percent}   {category}", 100, color="#146b5b")
        score.axvline(THRESHOLD * 100, color="#a87112", linestyle="--", ymax=0.65, label="Порог модели 50 %")
        score.legend(loc="upper right", frameon=False, fontsize=8)
        draw_indicators((figure.add_subplot(grid[1, 0]), figure.add_subplot(grid[1, 1])), data, fasting=fasting)
        caption = figure.add_subplot(grid[2, :])
        caption.axis("off")
        note = "Лабораторные ориентиры NIDDK для взрослых вне беременности. Учебный расчёт."
        if not fasting:
            note += " Для глюкозы пороги не указаны."
        caption.text(0, 0.3, note, color="#53676c", fontsize=8)
        figure.savefig(output, format="png", dpi=160)
        return output.getvalue()
