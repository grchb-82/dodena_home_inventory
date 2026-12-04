"""Check migration dispatch for every supported prior version with mock SQL."""
import importlib.util
import pathlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

root=pathlib.Path(__file__).resolve().parents[1]/'custom_components/dodena_home_inventory'
package=types.ModuleType('inventory_migration_test')
package.__path__=[str(root)]
sys.modules[package.__name__]=package
spec=importlib.util.spec_from_file_location(package.__name__+'.database',root/'database.py')
db=importlib.util.module_from_spec(spec); spec.loader.exec_module(db)

class MigrationTest(unittest.TestCase):
    def test_dispatch(self):
        names=['migrate_articles','migrate_amazon','migrate_kaufland','migrate_email','migrate_delivery','migrate_pickup','migrate_locations','migrate_categories','migrate_stock','migrate_orders','migrate_identifiers','migrate_dm']
        for version in [None,*range(1,14)]:
            with self.subTest(version=version):
                engine=MagicMock(); conn=engine.begin.return_value.__enter__.return_value
                conn.execute.return_value.scalar_one_or_none.return_value=version
                mocks={n:MagicMock() for n in names}
                with patch.multiple(db,verify_database=MagicMock(),make_engine=MagicMock(return_value=engine),**mocks): db.initialize({})
                for target,n in enumerate(names,2):
                    self.assertEqual(mocks[n].call_count,int(version is None or version<target),n)
    def test_future_schema_rejected(self):
        engine=MagicMock(); engine.begin.return_value.__enter__.return_value.execute.return_value.scalar_one_or_none.return_value=14
        with patch.object(db,'verify_database'), patch.object(db,'make_engine',return_value=engine),self.assertRaises(ValueError): db.initialize({})
        engine.dispose.assert_called_once()
