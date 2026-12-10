"""Снимки, диапазоны и точное сравнение с целью."""
from fractions import Fraction as F
import unittest

from planning import compare_scenarios, make_scenario
from test_calculations import example


class Scenarios(unittest.TestCase):
    def test_complete_comparison(self):
        rows = example()
        scenarios = [make_scenario('Достигнута', rows, {1: '7.75', 2: '6'}),
                     make_scenario('Ниже цели', rows, {1: '7', 2: '6'})]
        results = compare_scenarios(rows, 8, scenarios)
        self.assertEqual([r['minimum'] for r in results], [F('7.5'), F('7.2')])
        self.assertEqual([r['official_minimum'] for r in results], [8, 7])
        self.assertEqual([r['status'] for r in results], ['achieved', 'missed'])

    def test_partial_scenario_is_an_interval(self):
        rows = example()
        results = compare_scenarios(rows, 8, [make_scenario('Экзамен 6', rows, {2: '6'})])
        self.assertEqual((results[0]['minimum'], results[0]['maximum']), (F('4.4'), F('8.4')))
        self.assertFalse(results[0]['complete'])
        self.assertEqual(results[0]['status'], 'possible')
        impossible = compare_scenarios(rows, 8, [make_scenario('Экзамен 0', rows, {2: '0'})])
        self.assertEqual(impossible[0]['status'], 'impossible')
        self.assertEqual(impossible[0]['maximum'], F('7.2'))

    def test_snapshot_and_real_grades_stay_unchanged(self):
        rows, predictions = example(), {1: '7.75', 2: '6'}
        snapshot = make_scenario('Первый', rows, predictions)
        predictions[1] = '0'
        self.assertEqual(snapshot['predictions'][1], '7.75')
        compare_scenarios(rows, 8, [snapshot])
        self.assertIsNone(rows[1]['grade'])

    def test_invalid_predictions_and_names(self):
        rows = example()
        for predictions in ({0: '5'}, {20: '5'}, {1: '11'}):
            with self.subTest(predictions=predictions), self.assertRaises(ValueError):
                make_scenario('Вариант', rows, predictions)
        with self.assertRaises(ValueError):
            make_scenario(' ', rows, {})
        with self.assertRaises(ValueError):
            compare_scenarios(rows, 8, [make_scenario('А', rows, {}), make_scenario('а', rows, {})])

    def test_unrounded_boundary_decides_goal(self):
        rows = [{'name': 'Итог', 'weight': '100', 'grade': None}]
        result = compare_scenarios(rows, 8, [make_scenario('Граница', rows, {0: '7.499999999999'})])
        self.assertEqual(result[0]['status'], 'missed')
