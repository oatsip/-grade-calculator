"""Каждый тест пишет только во временную папку."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from storage import decode, import_subjects, load, save
from test_calculations import example


class Storage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'subjects.json'

    def create_subject(self):
        return save('Математика', example(), 8, None, None, self.path)

    def test_roundtrip(self):
        self.assertEqual(load(self.path), {})
        key = self.create_subject()
        self.assertEqual(load(self.path)[key], {'name': 'Математика', 'goal': 8, 'rows': example()})

    def test_invalid_file_is_preserved(self):
        self.path.write_text('{broken', encoding='utf-8')
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            self.create_subject()
        self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaises(ValueError):
            decode(json.dumps({'x': {'name': 'x', 'goal': 8, 'rows': [None]}}))

    def test_stale_edit_is_rejected(self):
        key = self.create_subject()
        previous = load(self.path)[key]
        save('Новое имя', previous['rows'], 8, key, previous, self.path)
        with self.assertRaises(ValueError):
            save('Старая вкладка', previous['rows'], 8, key, previous, self.path)
        self.assertEqual(load(self.path)[key]['name'], 'Новое имя')

    def test_import_adds_copies_and_backup(self):
        self.create_subject()
        before = self.path.read_bytes()
        self.assertEqual(import_subjects(load(self.path), self.path), 1)
        subjects = load(self.path)
        self.assertEqual(len(subjects), 2)
        self.assertEqual(len({s['name'] for s in subjects.values()}), 2)
        backup = next((self.path.parent / 'backups').glob('*.json'))
        self.assertEqual(backup.read_bytes(), before)

    def test_replace_failure_preserves_previous_file(self):
        self.create_subject()
        before = self.path.read_bytes()
        with patch('storage.os.replace', side_effect=OSError('Нет доступа')):
            with self.assertRaises(OSError):
                save('Второй', [], 8, None, None, self.path)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
