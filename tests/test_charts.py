"""Порог на графике и файл изображения."""
import unittest

from charts import comparison_figure, comparison_png
from planning import compare_scenarios, make_scenario
from test_calculations import example


class Charts(unittest.TestCase):
    def test_chart_uses_goal_threshold_and_creates_png(self):
        rows = example()
        results = compare_scenarios(rows, 8, [make_scenario('План', rows, {1: '7.75', 2: '6'})])
        figure = comparison_figure(results, 8)
        try:
            self.assertEqual(list(figure.axes[0].lines[-1].get_xdata()), [7.5, 7.5])
            self.assertEqual(figure.axes[0].patches[0].get_width(), 7.5)
        finally:
            figure.clear()
        self.assertTrue(comparison_png(results, 8).startswith(b'\x89PNG\r\n\x1a\n'))
