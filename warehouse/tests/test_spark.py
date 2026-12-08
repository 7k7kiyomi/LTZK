"""Integration tests opt in with LTZK_TEST_SPARK=1 (Java + PySpark needed)."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from warehouse.demo import generate
from warehouse.pipeline import run
from warehouse.snapshot import seal_source


@unittest.skipUnless(os.environ.get('LTZK_TEST_SPARK')=='1','Spark integration opt-in')
class SparkTests(unittest.TestCase):
    def test_partitioned_readback_parity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generate(root/'source',days=5,services=100)
            result = run(root/'source',root/'out',engine='spark')
            self.assertTrue(result['spark']['parquet_readback_matches_sqlite'])

    def test_empty_optional_partitioned_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generate(root/'source',days=5,services=100)
            for table in ('product_metadata','version_records','audit_log'):
                (root/'source'/(table+'.jsonl')).write_text('')
            seal_source(root/'source',{'synthetic':True})
            result = run(root/'source',root/'out',engine='spark')
            self.assertTrue(result['spark']['parquet_readback_matches_sqlite'])
            self.assertEqual(result['bitmap']['counts']['users']['distinct_count'],0)
