"""Калькулятор оценки: локальный интерфейс. Формулы находятся в grades/planning."""
import hashlib
from pathlib import Path
from threading import Lock
from uuid import uuid4


import streamlit as st

from charts import comparison_png
from grades import (ceil_hundredth, contribution, decimal_text, fmt, normalize_work,
                    number, official, parse_grade, threshold, total_weight)
from planning import analyze, apply_predictions, compare_scenarios, make_scenario, suggest_plan
from storage import DATA, Subject, decode, encode, import_subjects, load, save

ROOT = Path(__file__).parent
st.set_page_config(page_title='Калькулятор оценки', page_icon='📘', layout='wide')
st.markdown('''<style>
.block-container{max-width:1180px;padding-top:2rem;padding-bottom:4rem}
html,body,[data-testid="stApp"]{font-size:18px}
[data-testid="stMarkdownContainer"] p,[data-testid="stWidgetLabel"] p{font-size:1.05rem}
h1{font-size:2.5rem!important;letter-spacing:-.035em}h2,h3{letter-spacing:-.02em}
[data-testid="stMetric"]{background:#e5effb;border-radius:16px;padding:16px 18px}
[data-testid="stMetricLabel"] p{font-size:1rem}
[data-testid="stMetricValue"]{font-size:2rem}
[data-testid="stSidebar"]{background:#edf3fb}
[data-testid="stVerticalBlockBorderWrapper"]{border-radius:18px}
.stButton button,.stDownloadButton button{border-radius:10px;min-height:42px}
[data-testid="stTextInput"] input{font-size:18px}
</style>''', unsafe_allow_html=True)


@st.cache_resource
def write_lock() -> Lock:
    return Lock()


def go_to(key: str, space: str = 'Мои предметы') -> None:
    st.session_state.route = (key, space)
    st.session_state.pop('editor', None)
    st.rerun()


def field(token: str, row_id: str, kind: str) -> str:
    return f'edit_{token}_{row_id}_{kind}'


def open_editor(key: str, subject: Subject) -> None:
    token = uuid4().hex[:10]
    ids = [uuid4().hex[:8] for _ in subject['rows']] or [uuid4().hex[:8]]
    st.session_state.editor = dict(key=key, previous=subject if key != '__new__' else None,
                                   token=token, ids=ids, unit='percent')
    st.session_state[f'name_{token}'] = subject['name']
    st.session_state[f'goal_{token}'] = subject['goal']
    st.session_state[f'unit_{token}'] = 'percent'
    for row_id, row in zip(ids, subject['rows']):
        for kind in ('name', 'weight', 'grade'):
            value = row[kind]
            st.session_state[field(token, row_id, kind)] = '' if value is None else str(value)


def switch_units() -> None:
    editor = st.session_state.editor
    token = editor['token']
    new = st.session_state[f'unit_{token}']
    old = editor['unit']
    try:
        converted = {}
        for row_id in editor['ids']:
            key = field(token, row_id, 'weight')
            value = st.session_state.get(key, '')
            if value.strip():
                converted[key] = decimal_text(number(value) * (100 if old == 'fraction' else 1)
                                              / (100 if new == 'fraction' else 1))
    except ValueError:
        st.session_state[f'unit_{token}'] = old
        st.session_state.unit_error = 'Сначала исправь введённые веса, затем поменяй единицы.'
    else:
        st.session_state.update(converted)
        editor['unit'] = new


def add_row() -> None:
    st.session_state.editor['ids'].append(uuid4().hex[:8])


def remove_row(row_id: str) -> None:
    st.session_state.editor['ids'].remove(row_id)


def render_editor(key: str) -> None:
    editor = st.session_state.editor
    token = editor['token']
    st.subheader('Новый предмет' if key == '__new__' else 'Изменить предмет')
    a, b = st.columns([3, 1])
    a.text_input('Название предмета', key=f'name_{token}', placeholder='Например, матанализ')
    b.number_input('Цель в ведомости', 1, 10, key=f'goal_{token}')
    st.radio('Единицы весов', ['percent', 'fraction'], key=f'unit_{token}', horizontal=True,
             format_func=lambda u: 'Проценты · 15 = 15%' if u == 'percent' else 'Доли · 0,15 = 15%',
             on_change=switch_units)
    if 'unit_error' in st.session_state:
        st.warning(st.session_state.pop('unit_error'))
    unit = editor['unit']
    st.caption('Точка и запятая допустимы. Будущую оценку оставь пустой; полученный ноль введи явно.')
    raw_rows = []
    for row_id in editor['ids']:
        a, b, c, d = st.columns([3, 1.25, 1.25, .6], vertical_alignment='bottom')
        name = a.text_input('Работа', key=field(token, row_id, 'name'), placeholder='Название работы')
        weight = b.text_input('Вес, %' if unit == 'percent' else 'Вес, доля', key=field(token, row_id, 'weight'))
        grade = c.text_input('Оценка', key=field(token, row_id, 'grade'), placeholder='Неизвестна')
        d.button('×', key='remove_' + row_id, help='Удалить работу из формы', on_click=remove_row, args=(row_id,))
        raw_rows.append(dict(name=name, weight=weight, grade=grade))
    st.button('＋ Работа', on_click=add_row)
    try:
        assigned = sum((number(r['weight']) * (100 if unit == 'fraction' else 1)
                        for r in raw_rows if r['weight'].strip()), number(0))
        (st.error if assigned > 100 else st.caption)(f'Сумма весов: {fmt(assigned)}% из 100%.')
    except ValueError:
        st.caption('Сумма весов появится после исправления чисел.')
    a, b = st.columns([1, 1])
    if a.button('Сохранить предмет', type='primary', width='stretch'):
        try:
            rows = [normalize_work(row, unit) for row in raw_rows]
            with write_lock():
                saved = save(st.session_state[f'name_{token}'], rows, st.session_state[f'goal_{token}'],
                             key if key != '__new__' else None, editor['previous'])
        except (ValueError, OSError) as exc:
            st.error(str(exc))
        else:
            st.session_state.flash = 'Предмет сохранён'
            go_to(saved)
    if b.button('Отмена', width='stretch'):
        st.session_state.pop('editor', None)
        if key == '__new__':
            go_to(next(iter(load()), '__new__'))
        st.rerun()


def goal_message(info: dict, goal: int) -> None:
    if info['status'] == 'draft':
        st.info('Это черновик. Для максимума и проверки цели распредели все 100% весов.')
    elif info['status'] == 'finished':
        score = info['earned']
        (st.success if official(score) >= goal else st.info)(
            f'Все работы оценены. Итог {fmt(score)} → в ведомости {official(score)}. '
            + ('Цель достигнута.' if official(score) >= goal else 'Итог ниже цели.'))
    elif info['status'] == 'secured':
        st.success(f'Оценка {goal} или выше уже обеспечена, даже при нулях за оставшиеся работы.')
    elif info['status'] == 'impossible':
        st.warning(f"Цель {goal} недостижима при этих условиях. Максимум: {fmt(info['maximum'])} → {official(info['maximum'])} в ведомости.")
    else:
        st.info(f"Для {goal} в ведомости нужен средневзвешенный балл от {fmt(ceil_hundredth(info['needed']))} за оставшиеся работы.")


def scenario_keys(stamp: str, index: int) -> tuple[str, str]:
    return f'guess_{stamp}_{index}', f'fixed_{stamp}_{index}'


def scenario_state(stamp: str) -> dict:
    """Сценарий хранится отдельно от временных полей экрана."""
    scenarios = st.session_state.setdefault('scenarios', {})
    return scenarios.setdefault(stamp, dict(grades={}, fixed={}, notice='', comparisons=[], comparison_notice=''))


def store_comparison(rows: list, stamp: str) -> None:
    state = scenario_state(stamp)
    try:
        name = st.session_state.get('comparison_name_' + stamp, '')
        if name.strip().casefold() == 'реальные оценки':
            raise ValueError('Выбери другое название: «Реальные оценки» — исходные данные.')
        predictions = {i: st.session_state.get(scenario_keys(stamp, i)[0], '')
                       for i, row in enumerate(rows) if row['grade'] is None}
        snapshot = make_scenario(name, rows, predictions)
        existing = next((i for i, item in enumerate(state['comparisons'])
                         if item['name'].casefold() == snapshot['name'].casefold()), None)
        if existing is not None:
            state['comparisons'][existing] = snapshot
        elif len(state['comparisons']) >= 6:
            raise ValueError('Для сравнения можно добавить до 6 сценариев. Удали один из прежних.')
        else:
            state['comparisons'].append(snapshot)
        state['comparison_notice'] = 'Сценарий добавлен в сравнение.'
    except ValueError as exc:
        state['comparison_notice'] = str(exc)


def delete_comparison(stamp: str) -> None:
    state = scenario_state(stamp)
    name = st.session_state.get('comparison_delete_' + stamp)
    state['comparisons'] = [item for item in state['comparisons'] if item['name'] != name]
    state['comparison_notice'] = ''


def render_comparison(rows: list, goal: int, stamp: str) -> None:
    state = scenario_state(stamp)
    st.subheader('Сравнение сценариев')
    st.caption('Добавь текущие прогнозы под своим названием, затем измени оценки и добавь другой вариант. '
               'Повторное название заменит прежний вариант. Сравнение хранится в текущем сеансе; '
               'изменение реальных данных начинает новое сравнение.')
    a, b = st.columns([3, 1.5], vertical_alignment='bottom')
    a.text_input('Название сценария', value='Сценарий 1', max_chars=40, key='comparison_name_' + stamp)
    b.button('Добавить в сравнение', key='compare_add_' + stamp, width='stretch',
             on_click=store_comparison, args=(rows, stamp))
    if state['comparison_notice']:
        st.info(state['comparison_notice'])
    if not state['comparisons']:
        st.caption('После добавления появятся график и таблица. Реальные оценки останутся прежними.')
        return
    scenarios = [make_scenario('Реальные оценки', rows, {}), *state['comparisons']]
    results = compare_scenarios(rows, goal, scenarios)
    png = comparison_png(results, goal)
    st.image(png, width='stretch')
    st.caption('Тёмная часть — известный вклад, светлая — диапазон при оценках 0–10 за пустые работы. '
               'Пунктир — порог цели до округления. Для цели 8 он равен 7,5. '
               'Знак ≈ означает сокращённую подпись; точные значения есть в таблице.')
    statuses = {'achieved': 'Цель достигнута', 'missed': 'Ниже цели',
                'secured': 'Цель обеспечена', 'impossible': 'Цель недостижима', 'possible': 'Цель достижима'}
    st.table([{'Сценарий': item['name'],
               'Расчётный итог': fmt(item['minimum']) if item['complete'] else f"{fmt(item['minimum'])}–{fmt(item['maximum'])}",
               'В ведомости': str(item['official_minimum']) if item['complete'] else f"{item['official_minimum']}–{item['official_maximum']}",
               'Цель': statuses[item['status']]} for item in results])
    with st.expander('Какие оценки вошли в сравнение'):
        for scenario in state['comparisons']:
            st.markdown('**' + scenario['name'] + '**')
            trial = apply_predictions(rows, scenario['predictions'])
            st.table([{'Работа': row['name'], 'Вес': fmt(row['weight']) + '%',
                       'Оценка': '—' if row['grade'] is None else fmt(row['grade']),
                       'Источник': 'Реальная оценка' if rows[i]['grade'] is not None else 'Прогноз'}
                      for i, row in enumerate(trial)])
    st.download_button('Скачать график PNG', png, file_name='scenario-comparison.png',
                       mime='image/png', key='comparison_download_' + stamp)
    a, b = st.columns([3, 1], vertical_alignment='bottom')
    a.selectbox('Сценарий для удаления', [item['name'] for item in state['comparisons']],
                 key='comparison_delete_' + stamp)
    b.button('Удалить из сравнения', key='compare_delete_' + stamp, width='stretch',
             on_click=delete_comparison, args=(stamp,))


def remember_prediction(stamp: str, index: int) -> None:
    state = scenario_state(stamp)
    guess, fixed = scenario_keys(stamp, index)
    state['grades'][index] = st.session_state.get(guess, '')
    state['fixed'][index] = st.session_state.get(fixed, False)
    state['notice'] = ''


def fill_plan(rows: list, goal: int, stamp: str, reset: bool = False) -> None:
    state = scenario_state(stamp)
    state['notice'] = ''
    try:
        pending = [i for i, row in enumerate(rows) if row['grade'] is None]
        if reset:
            for i in pending:
                guess, fixed = scenario_keys(stamp, i)
                st.session_state[guess] = ''
                st.session_state[fixed] = False
            state['grades'].clear()
            state['fixed'].clear()
            return
        fixed_values = {}
        for i in pending:
            guess, fixed = scenario_keys(stamp, i)
            if st.session_state.get(fixed, False):
                grade = parse_grade(st.session_state.get(guess, ''))
                if grade is None:
                    raise ValueError('Для фиксации сначала введи оценку.')
                fixed_values[i] = grade
        plan = suggest_plan(rows, goal, fixed_values)
        if plan is None:
            raise ValueError('При зафиксированных оценках цель недостижима. Измени условия.')
        for i, value in plan.items():
            text = fmt(value)
            st.session_state[scenario_keys(stamp, i)[0]] = text
            state['grades'][i] = text
    except ValueError as exc:
        state['notice'] = str(exc)


def render_scenario(subject: Subject, key: str) -> None:
    rows, goal = subject['rows'], subject['goal']
    stamp = key + hashlib.sha256(encode({'s': subject}).encode()).hexdigest()[:10]
    state = scenario_state(stamp)
    pending = [i for i, row in enumerate(rows) if row['grade'] is None]
    with st.container(border=True):
        st.subheader('Что, если?')
        st.caption('Подбор сохранит оценки с галочкой. Остальные прогнозы будут заменены.')
        predictions, fixed_values = {}, {}
        invalid = False
        for i in pending:
            row = rows[i]
            guess, fixed = scenario_keys(stamp, i)
            if guess not in st.session_state:
                st.session_state[guess] = state['grades'].get(i, '')
            if fixed not in st.session_state:
                st.session_state[fixed] = state['fixed'].get(i, False)
            a, b, c = st.columns([3, 1.4, 1.8], vertical_alignment='center')
            a.write(f"{row['name']} · {fmt(row['weight'])}%")
            text = b.text_input('Прогноз · ' + row['name'], key=guess, placeholder='Неизвестна',
                                label_visibility='collapsed', on_change=remember_prediction, args=(stamp, i))
            locked = c.checkbox('Зафиксировать', key=fixed,
                                 on_change=remember_prediction, args=(stamp, i))
            try:
                predictions[i] = parse_grade(text)
                if locked:
                    if predictions[i] is None:
                        raise ValueError('Для фиксации сначала введи оценку.')
                    fixed_values[i] = predictions[i]
            except ValueError as exc:
                st.error(f"{row['name']}: {exc}")
                invalid = True
        a, b = st.columns([1, 1])
        a.button('Подобрать для цели', key='plan_' + stamp, type='primary', width='stretch',
                 on_click=fill_plan, args=(rows, goal, stamp), disabled=invalid)
        b.button('Очистить сценарий', key='reset_' + stamp, width='stretch',
                 on_click=fill_plan, args=(rows, goal, stamp, True))
        if state['notice']:
            st.warning(state['notice'])
        if invalid:
            return
        trial_rows = apply_predictions(rows, predictions)
        trial = analyze(trial_rows, goal)
        if trial['remaining']:
            st.markdown(f"**Возможный итог: {fmt(trial['earned'])}–{fmt(trial['maximum'])}** · в ведомости {official(trial['earned'])}–{official(trial['maximum'])}")
            st.caption('Нижняя граница предполагает нули за незаполненные работы, верхняя — десятки.')
        else:
            st.markdown(f"**Расчётный итог: {fmt(trial['earned'])} → в ведомости {official(trial['earned'])}**")
            st.caption('Цель достигнута в этом сценарии.' if official(trial['earned']) >= goal else 'Этот сценарий ниже цели.')
        constraints = analyze(apply_predictions(rows, fixed_values), goal)
        if fixed_values:
            st.caption('Условия подбора: реальные оценки + зафиксированные прогнозы.')
            goal_message(constraints, goal)
        plan = suggest_plan(rows, goal, fixed_values)
        if plan is not None:
            st.caption('Один допустимый вариант для цели: ' + '; '.join(f"{rows[i]['name']} — {fmt(v)}" for i, v in plan.items()) + '.')
        render_comparison(rows, goal, stamp)



def sidebar_files(subjects: dict) -> None:
    with st.sidebar.expander('Резервная копия и импорт'):
        st.download_button('Скачать мои предметы', encode(subjects), file_name='subjects-backup.json', mime='application/json')
        uploaded = st.file_uploader('Добавить предметы из JSON', type=['json'])
        unit = st.radio('Веса в загружаемом файле', ['percent', 'fraction'],
                        format_func=lambda v: 'Проценты: 15 = 15%' if v == 'percent' else 'Доли: 0,15 = 15%', key='import_unit')
        st.caption('Выбери единицы весов, записанных в файле. Единицы не определяются автоматически.')
        if uploaded is not None:
            try:
                if uploaded.size > 2_000_000:
                    raise ValueError('Файл слишком большой: предел 2 МБ.')
                incoming = decode(uploaded.getvalue().decode('utf-8-sig'), unit)
                st.caption('Будут добавлены: ' + ', '.join(s['name'] for s in incoming.values()))
                st.caption('Совпадающие названия получат суффикс «импорт». Существующие предметы сохранятся; перед импортом создаётся копия файла.')
                if st.button('Добавить копии предметов', disabled=not incoming):
                    with write_lock():
                        count = import_subjects(incoming)
                    st.session_state.flash = f'Добавлено предметов: {count}'
                    st.rerun()
            except (ValueError, OSError, UnicodeError) as exc:
                st.error(str(exc))


try:
    subjects = load()
except (ValueError, OSError) as exc:
    st.error(f'Не удалось открыть личные предметы. {exc}')
    st.info('Существующий файл не изменён. Восстанови его из резервной копии или временно перемести в другую папку.')
    st.stop()

examples_error = ''
try:
    examples = load(ROOT / 'examples' / 'subjects.json')
except (ValueError, OSError) as exc:
    examples = {}
    examples_error = f'Не удалось открыть учебные примеры. {exc}'

if 'route' in st.session_state:
    routed_key, routed_space = st.session_state.pop('route')
    st.session_state.space = routed_space
    st.session_state.picker = routed_key
if 'flash' in st.session_state:
    st.toast(st.session_state.pop('flash'))
st.sidebar.title('Калькулятор оценки')
space = st.sidebar.radio('Раздел', ['Мои предметы', 'Учебные примеры'], key='space')
is_demo = space == 'Учебные примеры'
collection = examples if is_demo else subjects
options = list(collection) if is_demo else [*collection, '__new__']
if not options:
    sidebar_files(subjects)
    st.session_state.pop('editor', None)
    st.title('Учебные примеры')
    if examples_error:
        st.error(examples_error)
    else:
        st.info('Учебные примеры отсутствуют: файл examples/subjects.json пуст или не найден.')
    st.caption('Личные предметы доступны в разделе «Мои предметы».')
    st.stop()
if st.session_state.get('picker') not in options:
    st.session_state.picker = options[0]
key = st.sidebar.radio('Предметы', options, key='picker',
                       format_func=lambda k: '＋ Добавить предмет' if k == '__new__' else collection[k]['name'])
sidebar_files(subjects)
editor = st.session_state.get('editor')
if editor and (editor['key'] != key or is_demo):
    st.session_state.pop('editor')

if key == '__new__':
    st.title('Добавить предмет')
    if 'editor' not in st.session_state:
        open_editor(key, Subject(name='', goal=8, rows=[]))
    render_editor(key)
    st.stop()

subject = collection[key]
if is_demo:
    st.caption('Учебный пример · личные предметы не изменяются')
a, b = st.columns([3, 1])
a.title(subject['name'])
if is_demo:
    if b.button('Добавить себе копию'):
        try:
            with write_lock():
                import_subjects({key: subject})
            go_to(next(reversed(load())))
        except (ValueError, OSError) as exc:
            st.error(str(exc))
elif b.button('Изменить предмет'):
    open_editor(key, subject)
    st.rerun()
if 'editor' in st.session_state:
    render_editor(key)
    st.stop()

rows, goal = subject['rows'], subject['goal']
info = analyze(rows, goal)
st.caption('Расчёт по реальным оценкам · прогнозы показаны отдельно в «Что, если?».')
a, b, c = st.columns(3)
a.metric('Уже заработано', fmt(info['earned']))
b.metric('Максимальный итог', '—' if info['maximum'] is None else f"{fmt(info['maximum'])} → {official(info['maximum'])}")
c.metric('Цель в ведомости', str(goal))
st.caption(f"Сумма весов: {fmt(total_weight(rows))}% из 100% · ещё не оценено: {fmt(info['remaining'] * 100)}% · порог цели: {fmt(threshold(goal))}.")
goal_message(info, goal)
if info['complete_weights'] and info['remaining']:
    render_scenario(subject, ('demo_' if is_demo else '') + key)
with st.container(border=True):
    st.subheader('Работы и реальные оценки')
    if rows:
        st.table([{'Работа': r['name'], 'Вес': fmt(r['weight']) + '%',
                   'Оценка': '—' if r['grade'] is None else fmt(r['grade']),
                   'Вклад': '—' if r['grade'] is None else fmt(contribution(r))} for r in rows])
    else:
        st.caption('Пока нет работ. Добавь их через «Изменить предмет».')
with st.expander('Как устроено приложение'):
    st.markdown('Браузер показывает экран Streamlit. **grades.py** проверяет ввод и считает взвешенную сумму; **planning.py** рассчитывает цели и сравнивает сценарии; **charts.py** строит график; **storage.py** сохраняет реальные данные в JSON. Прогнозы и сравнения остаются в текущем сеансе.')
    st.caption('Подробнее — README.md и docs/ARCHITECTURE.md. Подробности расчёта не нужны для обычного использования.')
