"""JSON-хранилище: проверка структуры, запись целиком и безопасный импорт."""
import json
import os
from pathlib import Path
import tempfile
from typing import Optional, TypedDict
from uuid import uuid4

from grades import Work, normalize_work, validate, validate_goal

DATA = Path(os.environ.get('GRADE_CALCULATOR_DATA', Path(__file__).parent / 'data' / 'subjects.json'))


class Subject(TypedDict):
    name: str
    rows: list[Work]
    goal: int


def validate_subjects(data: object, unit: str = 'percent') -> dict[str, Subject]:
    if not isinstance(data, dict):
        raise ValueError('Файл должен содержать объект с предметами по их идентификаторам.')
    result = {}
    names = set()
    for key, item in data.items():
        if not isinstance(key, str) or not key or not isinstance(item, dict):
            raise ValueError('Некорректный идентификатор или структура предмета.')
        name = item.get('name')
        if not isinstance(name, str) or not name.strip():
            raise ValueError('У каждого предмета должно быть название.')
        if name.strip().casefold() in names:
            raise ValueError('В файле повторяются названия предметов.')
        names.add(name.strip().casefold())
        try:
            validate_goal(item.get('goal'))
            if not isinstance(item.get('rows'), list):
                raise ValueError('Работы должны быть списком.')
            rows = [normalize_work(row, unit) for row in item['rows']]
            validate(rows)
        except ValueError as exc:
            raise ValueError(f'Предмет «{name}»: {exc}') from exc
        result[key] = Subject(name=name.strip(), goal=item['goal'], rows=rows)
    return result


def decode(text: str, unit: str = 'percent') -> dict[str, Subject]:
    try:
        raw = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise ValueError('Файл повреждён или не является корректным JSON.') from exc
    return validate_subjects(raw, unit)


def load(path: Path = DATA) -> dict[str, Subject]:
    try:
        text = path.read_text(encoding='utf-8-sig')
    except FileNotFoundError:
        return {}
    except UnicodeError as exc:
        raise ValueError('Файл должен быть в кодировке UTF-8.') from exc
    return decode(text)


def encode(subjects: dict[str, Subject]) -> str:
    return json.dumps(subjects, ensure_ascii=False, indent=2, allow_nan=False)


def write(subjects: dict[str, Subject], path: Path) -> None:
    """Атомарная замена: при сбое до os.replace старый файл сохраняется."""
    validate_subjects(subjects)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            file.write(encode(subjects))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save(name: str, rows: list[Work], goal: int, subject_id: Optional[str],
         previous: Optional[Subject], path: Path = DATA) -> str:
    subjects = load(path)
    if subject_id is not None and subjects.get(subject_id) != previous:
        raise ValueError('Предмет изменился в другой вкладке. Обнови страницу перед сохранением.')
    key = subject_id or uuid4().hex
    item = validate_subjects({key: dict(name=name, rows=rows, goal=goal)})[key]
    if any(s['name'].casefold() == item['name'].casefold() for k, s in subjects.items() if k != key):
        raise ValueError('Предмет с таким названием уже есть.')
    subjects[key] = item
    write(subjects, path)
    return key


def import_subjects(incoming: dict[str, Subject], path: Path = DATA) -> int:
    """Всегда добавляет копии; существующие записи не заменяет."""
    incoming = validate_subjects(incoming)
    current = load(path)
    if not incoming:
        raise ValueError('В файле нет предметов для импорта.')
    if path.exists():
        backup = path.parent / 'backups' / f'before-import-{uuid4().hex}.json'
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(path.read_bytes())
    names = {s['name'].casefold() for s in current.values()}
    for subject in incoming.values():
        name = subject['name']
        n = 1
        while name.casefold() in names:
            name = f"{subject['name']} (импорт {n})"
            n += 1
        names.add(name.casefold())
        current[uuid4().hex] = Subject(name=name, goal=subject['goal'], rows=subject['rows'])
    write(current, path)
    return len(incoming)

