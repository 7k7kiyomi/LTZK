import json
import tempfile
import unittest
from pathlib import Path

from warehouse.normalize import form_items
from warehouse.normalize import normalize, day
from warehouse.bitmap import StableBitmapIndex
from warehouse.demo import generate
from warehouse.pipeline import run
from warehouse.snapshot import seal_source


class WarehouseTests(unittest.TestCase):
    def test_source_tampering_and_per_table_quality_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            generate(root/'input',days=5,services=100)
            p=root/'input/service_records.jsonl'
            rows=[json.loads(x) for x in p.read_text().splitlines()]
            for r in rows[1:]:
                r['record_date']='bad-date'
            p.write_text(''.join(json.dumps(r)+'\n' for r in rows))
            with self.assertRaisesRegex(ValueError,'checksum'):
                run(root/'input',root/'out')
            # Audit rows dilute overall reject rate, but service-table gate must fail.
            audit=root/'input/audit_log.jsonl'
            audit.write_text(''.join(json.dumps(dict(id=i,operator_name='a',action='view',created_at='2026-01-01'))+'\n' for i in range(1,10001)))
            seal_source(root/'input',{'synthetic':True})
            with self.assertRaisesRegex(ValueError,'Quality gate'):
                run(root/'input',root/'out')
            self.assertFalse((root/'out/latest.json').exists())

    def test_incomplete_snapshot_is_not_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generate(root/'input',days=2,services=2)
            (root/'input/source.json').unlink()
            with self.assertRaises(ValueError):
                run(root/'input',root/'out')
            self.assertFalse((root/'out/latest.json').exists())

    def test_rejected_service_has_no_orphan_items_and_unknown_status(self):
        raw = {t: [] for t in ('service_records','product_metadata','version_records','audit_log')}
        raw['service_records'] = [dict(id=1, record_date='bad', status=0,
            compilation_details='[{"quantity":2}]'),dict(id=2, record_date='2026-01-01',status=8)]
        clean, bad, warnings = normalize(raw)
        self.assertEqual(clean['service_items'], [])
        self.assertEqual(len(bad), 2)

    def test_business_timezone_and_unknown_units(self):
        self.assertEqual(day('2026-01-01T18:30:00Z'), '2026-01-02')
        self.assertEqual(day('2026-01-01T02:30:00'), '2026-01-01')

    def test_snapshot_lock_prevents_concurrent_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'.run.lock').touch()
            with self.assertRaises(FileExistsError):
                run(root/'missing',root)
            self.assertTrue((root/'.run.lock').exists())

    def test_hand_calculated_metrics_and_bitmap_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generate(root/'input',days=2,services=2)
            def write(name,rows):
                (root/'input'/(name+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in rows))
            # Three services, multiple item rows; archived counts as completed.
            write('service_records',[
              dict(id=1,record_date='2026-01-01',status=1,unit_id=1,unit_name='A',compilation_details='[{"quantity":2},{"quantity":3}]'),
              dict(id=2,record_date='2026-01-02',status=2,unit_id=2,unit_name='B'),
              dict(id=3,record_date='2026-01-02',status=3,unit_id=1,unit_name='A')])
            write('product_metadata',[])
            write('version_records',[])
            write('audit_log',[
              dict(id=1,operator_name='a',action='view',created_at='2026-01-01'),
              dict(id=2,operator_name='a',action='download',created_at='2026-01-02'),
              dict(id=3,operator_name='b',action='view',created_at='2026-01-02'),
              dict(id=4,operator_name='',action='view',created_at='2026-01-02')])
            seal_source(root/'input',{'synthetic':True})
            result = run(root/'input',root/'out',start='2026-01-01',end='2026-01-02')
            self.assertEqual(result['metrics']['service_count'],3)
            self.assertEqual(result['metrics']['completed_count'],2)
            self.assertEqual(result['metrics']['completion_rate'],1)
            b = result['bitmap']
            self.assertEqual(b['counts']['users']['distinct_count'],2)
            self.assertEqual(b['counts']['users']['daily_distinct_sum'],3)
            self.assertEqual(b['counts']['units']['distinct_count'],1)
            self.assertEqual(b['view_and_download'],1)
            self.assertEqual(b['view_without_download'],1)

    def test_three_json_shapes_and_invalid(self):
        item = {'kind': 'map', 'quantity': 2}
        for value in ([item], {'items': [item]}, [{'mapName': 'x', 'items': [item]}]):
            self.assertEqual(form_items(json.dumps(value)), [item])
        self.assertEqual(form_items(''), [])
        with self.assertRaises(ValueError):
            form_items('{broken')
        with self.assertRaises(ValueError):
            form_items('[1]')

    def test_bitmap_exact_sets_and_stable_mapping(self):
        index = StableBitmapIndex()
        a = index.encode(['alice', 'bob', 'alice'])
        b = index.encode(['bob', 'carol'])
        self.assertEqual(index.count(a | b), 3)
        self.assertEqual(index.count(a & b), 1)
        self.assertEqual(index.count(a & ~b), 1)
        restored = StableBitmapIndex(index.mapping)
        self.assertEqual(restored.encode(['alice', 'bob']), a)
        self.assertEqual(restored.encode(['new']) & a, 0)

    def test_snapshot_rerun_update_delete_and_failed_pointer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generate(root / 'input', days=35, services=300, seed=42)
            first = run(root / 'input', root / 'out')
            second = run(root / 'input', root / 'out')
            self.assertEqual(first['metrics'], second['metrics'])
            self.assertEqual(first['metrics']['service_count'], 300)
            self.assertGreater(first['quality']['rejected'], 0)
            self.assertTrue(first['bitmap']['matches_sql'])
            self.assertEqual(second['changes']['service_records']['deleted'], 0)
            p = root / 'input/service_records.jsonl'
            rows = [json.loads(x) for x in p.read_text().splitlines()]
            victim = next(x for x in rows if x['id'] == 1)
            rows = [x for x in rows if x['id'] != 1]
            next(x for x in rows if x['id'] == 2)['status'] = 1
            p.write_text('\n'.join(json.dumps(x) for x in rows), encoding='utf-8')
            seal_source(root/'input',{'synthetic':True})
            third = run(root / 'input', root / 'out')
            self.assertEqual(third['metrics']['service_count'], 299)
            self.assertEqual(third['changes']['service_records']['deleted'], 1)
            self.assertGreaterEqual(third['changes']['service_records']['updated'], 1)
            pointer = (root / 'out/latest.json').read_bytes()
            with self.assertRaises(ValueError):
                run(root / 'input', root / 'out', max_reject_rate=0)
            self.assertEqual((root / 'out/latest.json').read_bytes(), pointer)


if __name__ == '__main__':
    unittest.main()
