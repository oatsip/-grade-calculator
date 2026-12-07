"""Цели и сценарии. Не зависит от Streamlit и файлов."""
from fractions import Fraction
from typing import Mapping, Optional, TypedDict

from grades import (Numeric, Work, ceil_hundredth, decimal_text,
                    parse_grade, required, threshold, total_weight, totals, validate, validate_goal)


class Analysis(TypedDict):
    complete_weights: bool
    earned: Fraction
    remaining: Fraction
    maximum: Optional[Fraction]
    needed: Optional[Fraction]
    status: str


def analyze(rows: list[Work], goal: int) -> Analysis:
    validate(rows)
    validate_goal(goal)
    earned, remaining = totals(rows)
    complete = total_weight(rows) == 100
    maximum = earned + 10 * remaining if complete else None
    needed = required(earned, remaining, goal) if complete else None
    if not complete:
        status = 'draft'
    elif not remaining:
        status = 'finished'
    elif earned >= threshold(goal):
        status = 'secured'
    elif maximum < threshold(goal):
        status = 'impossible'
    else:
        status = 'possible'
    return Analysis(complete_weights=complete, earned=earned, remaining=remaining,
                    maximum=maximum, needed=needed, status=status)


def apply_predictions(rows: list[Work], predictions: Mapping[int, Optional[Numeric]]) -> list[Work]:
    """Возвращает копию: прогнозы разрешены только для ещё неизвестных оценок."""
    result = [row.copy() for row in rows]
    for index, value in predictions.items():
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(rows):
            raise ValueError('В сценарии указана неизвестная работа.')
        if rows[index]['grade'] is not None:
            raise ValueError('Прогноз не может заменить полученную оценку.')
        result[index]['grade'] = parse_grade(value)
    validate(result)
    return result


def suggest_plan(rows: list[Work], goal: int,
                 fixed: Mapping[int, Optional[Numeric]]) -> Optional[dict[int, str]]:
    """Один допустимый вариант: одинаковые оценки за свободные работы.

    None означает отсутствие решения; {} означает отсутствие будущих работ.
    """
    fixed_rows = apply_predictions(rows, fixed)
    info = analyze(fixed_rows, goal)
    if not info['complete_weights']:
        raise ValueError('Для подбора нужно распределить все 100% весов.')
    if info['maximum'] < threshold(goal):
        return None
    value = ceil_hundredth(info['needed']) if info['needed'] is not None else Fraction()
    plan = {i: fixed_rows[i]['grade'] if fixed_rows[i]['grade'] is not None else decimal_text(value)
            for i, row in enumerate(rows) if row['grade'] is None}
    final = analyze(apply_predictions(rows, plan), goal)
    if final['earned'] < threshold(goal):
        raise ValueError('Не удалось подобрать допустимый план.')
    return plan
