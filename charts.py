"""График сравнения. Все решения о достижимости принимаются до отрисовки."""
from io import BytesIO
from fractions import Fraction
from textwrap import fill
from threading import Lock
from typing import Sequence

from matplotlib.figure import Figure

from grades import fmt, number, threshold
from planning import Comparison

_PLOT_LOCK = Lock()


def plot_number(value: Fraction) -> str:
    """Короткая подпись; знак приближения не даёт спутать её с точным расчётом."""
    text = f'{float(value):.2f}'
    return ('' if number(text) == value else '≈') + text.replace('.', ',')


def comparison_figure(results: Sequence[Comparison], goal: int) -> Figure:
    if not results:
        raise ValueError('Добавь хотя бы один сценарий для графика.')
    target = threshold(goal)
    figure = Figure(figsize=(10, max(3.2, 1.15 * len(results) + 1.4)), layout='constrained')
    ax = figure.subplots()
    figure.set_facecolor('#FAFBFD')
    ax.set_facecolor('#FAFBFD')
    for i, item in enumerate(results):
        low, high = float(item['minimum']), float(item['maximum'])
        ax.barh(i, low, height=.38, color='#466DAB', zorder=3)
        if not item['complete']:
            ax.barh(i, high - low, left=low, height=.38, color='#C5D8F2', zorder=3)
            ax.plot([low, high], [i, i], '|', color='#202F46', markersize=13, zorder=4)
            label = (f"{plot_number(item['minimum'])}–{plot_number(item['maximum'])}"
                     f" → {item['official_minimum']}–{item['official_maximum']}")
        else:
            ax.plot(low, i, 'o', color='#466DAB', markersize=5, zorder=4)
            label = f"{plot_number(item['minimum'])} → {item['official_minimum']}"
        ax.text(.05, i - .3, label, fontsize=11, color='#202F46')
    ax.axvline(float(target), color='#202F46', linestyle='--', linewidth=1.5,
               label=f'Порог цели {goal}: {fmt(target)}', zorder=5)
    ax.set_yticks(range(len(results)), [fill(item['name'], 24) for item in results])
    ax.set_ylim(len(results) - .45, -.75)
    ax.set_xlim(0, 10.1)
    ax.set_xticks(range(11))
    ax.set_xlabel('Расчётный итог · после стрелки — оценка в ведомости', labelpad=12)
    ax.grid(axis='x', color='#DCE4EF', zorder=0)
    for side in ('top', 'right', 'left'):
        ax.spines[side].set_visible(False)
    ax.spines['bottom'].set_color('#DCE4EF')
    ax.tick_params(axis='y', length=0, pad=12)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.01), frameon=False)
    return figure


def comparison_png(results: Sequence[Comparison], goal: int) -> bytes:
    """Один PNG для экрана и скачивания; блокировка сериализует отрисовку."""
    with _PLOT_LOCK:
        figure = comparison_figure(results, goal)
        try:
            output = BytesIO()
            figure.savefig(output, format='png', dpi=160)
            return output.getvalue()
        finally:
            figure.clear()
