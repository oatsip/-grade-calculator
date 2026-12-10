"""Модель работы, проверка ввода и точные взвешенные расчёты."""
from decimal import Decimal, localcontext
from fractions import Fraction
from math import ceil
import re
from typing import Optional, Sequence, TypedDict, Union

Numeric = Union[str, int, float, Fraction]


class Work(TypedDict):
    name: str
    weight: str  # Всегда проценты; десятичные строки сохраняют точность в JSON.
    grade: Optional[str]


def number(value: Numeric) -> Fraction:
    """Прочитать конечное десятичное число; запятая тоже допустима."""
    if isinstance(value, Fraction):
        return value
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError('Нужно число, например 7,5.')
    text = str(value).strip().replace(',', '.')
    if len(text) > 100 or not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?', text):
        raise ValueError('Введи конечное число, например 7,5.')
    if 'e' in text.lower() and abs(int(text.lower().split('e')[1])) > 12:
        raise ValueError('Слишком большая точность или порядок числа.')
    return Fraction(text)


def decimal_text(value: Numeric) -> str:
    rational = number(value)
    with localcontext() as context:
        context.prec = 220
        text = format(Decimal(rational.numerator) / Decimal(rational.denominator), 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def fmt(value: Numeric) -> str:
    return decimal_text(value).replace('.', ',')


def parse_grade(value: Optional[Numeric]) -> Optional[str]:
    if value is None or isinstance(value, str) and not value.strip():
        return None
    grade = number(value)
    if not 0 <= grade <= 10:
        raise ValueError('Оценка должна быть от 0 до 10. Пустое поле — неизвестная оценка.')
    return decimal_text(grade)


def convert_weight(value: Numeric, unit: str = 'percent') -> str:
    if unit not in ('percent', 'fraction'):
        raise ValueError('Выбери проценты или доли.')
    weight = number(value) * (100 if unit == 'fraction' else 1)
    if not 0 < weight <= 100:
        raise ValueError('Вес должен быть больше 0 и не больше 100% (или 1 в долях).')
    return decimal_text(weight)


def validate_goal(goal: int) -> None:
    if isinstance(goal, bool) or not isinstance(goal, int) or not 1 <= goal <= 10:
        raise ValueError('Цель в ведомости должна быть целым числом от 1 до 10.')


def normalize_work(row: dict, unit: str = 'percent') -> Work:
    if not isinstance(row, dict) or not {'name', 'weight', 'grade'} <= row.keys():
        raise ValueError('У каждой работы нужны название, вес и оценка (или null).')
    if not isinstance(row['name'], str) or not row['name'].strip():
        raise ValueError('Укажи название каждой работы.')
    return Work(name=row['name'].strip(), weight=convert_weight(row['weight'], unit),
                grade=parse_grade(row['grade']))


def validate(rows: Sequence[Work]) -> None:
    for row in rows:
        normalize_work(row)
    if total_weight(rows) > 100:
        raise ValueError('Сумма весов превышает 100%. Исправь веса; они не нормализуются автоматически.')


def total_weight(rows: Sequence[Work]) -> Fraction:
    return sum((number(row['weight']) for row in rows), Fraction())


def contribution(row: Work) -> Fraction:
    return Fraction() if row['grade'] is None else number(row['grade']) * number(row['weight']) / 100


def totals(rows: Sequence[Work]) -> tuple[Fraction, Fraction]:
    earned = sum((contribution(row) for row in rows), Fraction())
    remaining = total_weight([row for row in rows if row['grade'] is None]) / 100
    return earned, remaining


def official(score: Fraction) -> int:
    if not 0 <= score <= 10:
        raise ValueError('Итог должен быть от 0 до 10.')
    return int(score + Fraction(1, 2))


def threshold(goal: int) -> Fraction:
    validate_goal(goal)
    return goal - Fraction(1, 2)


def required(earned: Fraction, remaining: Fraction, goal: int) -> Optional[Fraction]:
    gap = max(Fraction(), threshold(goal) - earned)
    if gap == 0:
        return Fraction()
    return gap / remaining if remaining else None


def ceil_hundredth(value: Fraction) -> Fraction:
    """Требование округляется вверх, чтобы предложенная оценка достигала цели."""
    return Fraction(ceil(value * 100), 100)

