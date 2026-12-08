"""Deterministic synthetic data: no original records or real names."""
import datetime as dt
import json
import random
from pathlib import Path


def generate(destination, days=60, services=3000, seed=42):
    if days < 2 or services < 2:
        raise ValueError('days and services must be >= 2')
    rng = random.Random(seed)
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=True)
    start = dt.date(2026, 1, 1)
    def date():
        return (start + dt.timedelta(days=rng.randrange(days))).isoformat()
    data = {'service_records': [], 'product_metadata': [], 'version_records': [], 'audit_log': []}
    for i in range(1, services + 1):
        unit = rng.randrange(1, 41)
        item = {'kind': 'map', 'quantity': rng.randrange(1, 8)}
        forms = ([item], {'items': [item]}, [{'mapName': 'synthetic-map', 'items': [item]}])
        data['service_records'].append(dict(id=i, service_number='DEMO-%06d' % i,
            record_date=date(), unit_id=unit, unit_name='demo-unit-%02d' % unit,
            category=rng.choice(['map_compilation', 'data_service', 'map_printing']),
            service_level=rng.choice(['standard', 'priority']), status=(0 if i == 2 else rng.randrange(4)),
            compilation_details=json.dumps(forms[i % 3]), updated_at='2026-03-01T00:00:00'))
    count = max(20, services // 10)
    for i in range(1, count + 1):
        data['product_metadata'].append(dict(id=i, product_type=rng.choice(['vector', 'raster', 'document']),
            created_at=date() + 'T09:00:00', file_size=rng.randrange(1024, 1000000)))
        for v in (1, 2):
            data['version_records'].append(dict(id=len(data['version_records']) + 1,
                product_id=i, version_number=v, changed_at=date() + 'T10:00:00'))
    for i in range(1, services * 2 + 1):
        data['audit_log'].append(dict(id=i, operator_name='demo-user-%03d' % rng.randrange(1, 201),
            action=rng.choice(['view', 'download', 'update']), created_at=date() + 'T12:00:00'))
    data['service_records'].extend([
        dict(data['service_records'][0]),  # duplicate source delivery
        dict(data['service_records'][0], id=services + 1, record_date='bad-date'),
        dict(data['service_records'][0], id=services + 2, compilation_details='{broken'),
    ])
    for name, rows in data.items():
        (root / (name + '.jsonl')).write_text(''.join(json.dumps(r, sort_keys=True) + '\n' for r in rows), encoding='utf-8')
    from .snapshot import seal_source
    seal_source(root, {'synthetic':True,'seed':seed,'days':days,
        'services':services,'timezone':'Asia/Shanghai'})
    return data
