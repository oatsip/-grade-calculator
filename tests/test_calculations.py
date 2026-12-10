"""Проверяем правила расчёта на известных ответах и границах."""
from fractions import Fraction as F
import unittest

from grades import convert_weight, number, official, parse_grade
from planning import analyze, apply_predictions, suggest_plan


def example():
    return [{'name': 'КР', 'weight': '40', 'grade': '8'},
            {'name': 'Проект', 'weight': '40', 'grade': None},
            {'name': 'Экзамен', 'weight': '20', 'grade': None}]


class Calculations(unittest.TestCase):
    def test_rounding_at_boundary(self):
        self.assertEqual(official(F('7.499999999999')), 7)
        self.assertEqual(official(F('7.5')), 8)
        self.assertEqual(official(F('8.5')), 9)

    def test_units_and_invalid_numbers(self):
        self.assertEqual(convert_weight('0,15', 'fraction'), '15')
        self.assertEqual(convert_weight('15', 'percent'), '15')
        for value in ('NaN', 'Infinity', '1e9999', True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                number(value)
        with self.assertRaises(ValueError):
            parse_grade('11')

    def test_zero_is_not_unknown(self):
        rows = [{'name': 'Работа', 'weight': '100', 'grade': '0'}]
        self.assertEqual(analyze(rows, 8)['maximum'], 0)
        rows[0]['grade'] = None
        self.assertEqual(analyze(rows, 8)['maximum'], 10)

    def test_earned_maximum_and_weighted_average(self):
        result = analyze(example(), 8)
        self.assertEqual(result['earned'], F('3.2'))
        self.assertEqual(result['maximum'], F('9.2'))
        self.assertEqual(result['needed'], F(43, 6))

    def test_fixed_grade_and_impossible_goal(self):
        rows = example()
        plan = suggest_plan(rows, 8, {2: '6'})
        self.assertEqual(plan, {1: '7.75', 2: '6'})
        self.assertEqual(analyze(apply_predictions(rows, plan), 8)['earned'], F('7.5'))
        self.assertIsNone(suggest_plan(rows, 8, {2: '0'}))
        self.assertIsNone(rows[2]['grade'])

    def test_draft_finished_and_secured(self):
        with self.assertRaises(ValueError):
            suggest_plan(example()[:2], 8, {})
        finished = [{'name': 'Итог', 'weight': '100', 'grade': '7.5'}]
        self.assertEqual(suggest_plan(finished, 8, {}), {})
        secured = [{'name': 'КР', 'weight': '80', 'grade': '10'},
                   {'name': 'Экзамен', 'weight': '20', 'grade': None}]
        self.assertEqual(suggest_plan(secured, 8, {}), {1: '0'})

    def test_unequal_weights_round_up(self):
        rows = [{'name': 'КР', 'weight': '30', 'grade': '7'},
                {'name': 'Проект', 'weight': '70', 'grade': None}]
        plan = suggest_plan(rows, 8, {})
        self.assertEqual(plan, {1: '7.72'})
        self.assertGreaterEqual(analyze(apply_predictions(rows, plan), 8)['earned'], F('7.5'))
        rows[1]['weight'] = '71'
        with self.assertRaises(ValueError):
            analyze(rows, 8)
