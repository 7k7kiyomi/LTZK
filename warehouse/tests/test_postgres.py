"""Disposable CI PostgreSQL database only; never point this at a business database."""
import os
import json
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(os.environ.get('LTZK_TEST_POSTGRES')=='1','PostgreSQL integration opt-in')
class PostgresTests(unittest.TestCase):
    def test_readonly_snapshot_and_complete_seal(self):
        import psycopg
        from psycopg import sql
        from warehouse.extract import extract,FIELDS
        from warehouse.pipeline import run
        with psycopg.connect('') as conn:
            for table,fields in FIELDS.items():
                # Fresh CI database: fail instead of replacing an existing table.
                conn.execute(sql.SQL('CREATE TABLE {} ({})').format(sql.Identifier(table),
                    sql.SQL(',').join(sql.SQL('{} {}').format(sql.Identifier(f),sql.SQL('INTEGER' if f in ('id','unit_id','status','file_size','product_id','version_number') else 'TEXT')) for f in fields)))
            conn.execute("INSERT INTO service_records(id,record_date,status,unit_id,unit_name) VALUES (1,'2026-01-01',1,1,'demo-unit')")
            conn.execute("CREATE ROLE warehouse_readonly LOGIN PASSWORD 'ci-only-readonly'")
            conn.execute('GRANT USAGE ON SCHEMA public TO warehouse_readonly')
            conn.execute('GRANT SELECT ON ALL TABLES IN SCHEMA public TO warehouse_readonly')
        original_user = os.environ.get('PGUSER')
        original_password = os.environ.get('PGPASSWORD')
        try:
            os.environ['PGUSER']='warehouse_readonly'
            os.environ['PGPASSWORD']='ci-only-readonly'
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                extract(root/'source')
                metadata=json.loads((root/'source/source.json').read_text())
                self.assertEqual(metadata['isolation'],'repeatable read')
                self.assertEqual(metadata['read_only'],'on')
                result=run(root/'source',root/'out')
                self.assertEqual(result['metrics']['service_count'],1)
                with psycopg.connect('') as conn:
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                        conn.execute('DELETE FROM service_records')
        finally:
            for k,v in (('PGUSER',original_user),('PGPASSWORD',original_password)):
                if v is None:
                    os.environ.pop(k,None)
                else:
                    os.environ[k]=v
