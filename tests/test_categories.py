"""SQLite tests of category CRUD; MariaDB-specific DDL/locking is not emulated."""
import importlib.util
import pathlib
import unittest
from unittest.mock import patch
from sqlalchemy import create_engine, text

path = pathlib.Path(__file__).resolve().parents[1] / 'custom_components/dodena_home_inventory/categories.py'
spec = importlib.util.spec_from_file_location('categories', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class CategoriesTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        with self.engine.begin() as conn:
            conn.execute(text('PRAGMA foreign_keys=ON'))
            conn.execute(text('CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT NOT NULL, parent_id INTEGER REFERENCES categories(id), icon TEXT, description TEXT)'))
            conn.execute(text('CREATE TABLE products (id INTEGER PRIMARY KEY, category_id INTEGER REFERENCES categories(id))'))
        self.lock = patch.object(module, 'lock_categories', lambda conn: None)
        self.lock.start()
        self.addCleanup(self.lock.stop)
        self.addCleanup(self.engine.dispose)

    def save(self, name, parent=None, **extra):
        return module.save_category(self.engine, dict(name=name,parent_id=parent,**extra))['id']

    def test_create_edit_delete(self):
        root=self.save('Haushalt',icon='mdi:home',description='Test')
        child=self.save('Reinigung',root)
        module.save_category(self.engine,dict(id=child,name='Filter',parent_id=root))
        with self.engine.connect() as conn:
            rows=module.list_categories(conn)
            self.assertEqual(next(r for r in rows if r['id']==child)['name'],'Filter')
        with self.assertRaises(ValueError): module.delete_category(self.engine,root)
        module.delete_category(self.engine,child)
        module.delete_category(self.engine,root)

    def test_cycles_and_duplicate_siblings(self):
        root=self.save('Haushalt'); child=self.save('Filter',root); other=self.save('Technik')
        self.save('Filter',other)
        for data in [dict(id=root,name='Haushalt',parent_id=child),dict(id=child,name='Filter',parent_id=child),dict(name='filter',parent_id=root),dict(name='X',parent_id=999),dict(name='X',parent_id=True),dict(name='X',icon='bad'),dict(name=' '),dict(name='A/B'),dict(name='A\nB'),dict(name='X',description='A\x00B')]:
            with self.subTest(data=data), self.assertRaises(ValueError): module.save_category(self.engine,data)

    def test_assigned_article_blocks_delete(self):
        root=self.save('Haushalt')
        with self.engine.begin() as conn: conn.execute(text('INSERT INTO products(category_id) VALUES (:id)'),{'id':root})
        with self.assertRaises(ValueError): module.delete_category(self.engine,root)
        with self.engine.connect() as conn: self.assertEqual(module.list_categories(conn)[0]['article_count'],1)

if __name__=='__main__': unittest.main()
