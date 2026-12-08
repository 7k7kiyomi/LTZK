"""Full snapshots; quality failures cannot advance the published pointer."""
import datetime as dt
import hashlib
import json
import os
import sqlite3
import uuid
from pathlib import Path
from .normalize import TABLES, normalize, day
from .analytics import bitmap_analysis

SCHEMAS = {
 'service_records': 'id INTEGER,service_number TEXT,service_date TEXT,unit_key TEXT,unit_name TEXT,category TEXT,service_level TEXT,status INTEGER',
 'service_items': 'service_id INTEGER,form TEXT,position INTEGER,kind TEXT,quantity INTEGER',
 'product_metadata': 'id INTEGER,product_type TEXT,created_date TEXT,file_size INTEGER',
 'version_records': 'id INTEGER,product_id INTEGER,version_number INTEGER,changed_date TEXT',
 'audit_log': 'id INTEGER,operator_name TEXT,action TEXT,event_date TEXT',
}
SQL_TABLES = ('dws_service_daily','dws_product_daily','dws_version_daily',
              'ads_service_trend','ads_unit_ranking','ads_overview')
SQL_ROOT = Path(__file__).parent / 'sql'


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')


def read_rows(path):
    rows = [json.loads(x) for x in path.read_text(encoding='utf-8').splitlines() if x.strip()]
    if not all(isinstance(x, dict) for x in rows):
        raise ValueError('Input rows must be JSON objects')
    return rows


def build_reference(batch, raw, clean):
    conn = sqlite3.connect(str(batch / 'warehouse.sqlite'))
    conn.row_factory = sqlite3.Row
    try:
        for table, rows in raw.items():
            conn.execute('CREATE TABLE ods_' + table + '(payload TEXT)')
            conn.executemany('INSERT INTO ods_' + table + ' VALUES (?)', [(json.dumps(x, sort_keys=True),) for x in rows])
        for name, schema in SCHEMAS.items():
            columns = [x.split()[0] for x in schema.split(',')]
            conn.execute('CREATE TABLE dwd_' + name + '(' + schema + ')')
            conn.executemany('INSERT INTO dwd_' + name + ' VALUES (' + ','.join('?' for _ in columns) + ')',
                             [tuple(row[x] for x in columns) for row in clean[name]])
        conn.executescript('''
         CREATE TABLE dim_unit AS SELECT unit_key, MAX(unit_name) unit_name FROM dwd_service_records GROUP BY unit_key;
         CREATE TABLE dim_category AS SELECT DISTINCT category FROM dwd_service_records;
         CREATE TABLE dim_product_type AS SELECT DISTINCT product_type FROM dwd_product_metadata;
         CREATE TABLE dim_date AS SELECT service_date business_date FROM dwd_service_records
          UNION SELECT created_date FROM dwd_product_metadata UNION SELECT changed_date FROM dwd_version_records
          UNION SELECT event_date FROM dwd_audit_log;
        ''')
        for table in SQL_TABLES:
            conn.execute('CREATE TABLE ' + table + ' AS ' + (SQL_ROOT / (table + '.sql')).read_text(encoding='utf-8'))
        total = conn.execute('SELECT COALESCE(SUM(service_count),0) FROM dws_service_daily').fetchone()[0]
        if total != len(clean['service_records']):
            raise ValueError('Service fact reconciliation failed')
        conn.commit()
        return conn
    except Exception:
        conn.close()
        raise


def snapshot_changes(raw, previous):
    def keyed(rows):
        chosen = {}
        for row in rows:
            k = str(row.get('id'))
            rank = (str(row.get('updated_at') or row.get('changed_at') or row.get('created_at') or ''), json.dumps(row, sort_keys=True))
            if k not in chosen or rank > chosen[k][0]:
                chosen[k] = (rank, row)
        return {k: v[1] for k, v in chosen.items()}
    changes = {}
    for table in TABLES:
        before, after = keyed(previous.get(table, [])), keyed(raw[table])
        changes[table] = dict(inserted=len(after.keys()-before.keys()), deleted=len(before.keys()-after.keys()),
          updated=sum(before[k] != after[k] for k in before.keys() & after.keys()))
    return changes


def run(source, output, max_reject_rate=0.05, start=None, end=None, engine='sqlite'):
    if not 0 <= max_reject_rate <= 1 or engine not in ('sqlite', 'spark'):
        raise ValueError('Invalid quality threshold or engine')
    source, output = Path(source).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    lock = output / '.run.lock'
    fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    batch, conn = None, None
    try:
        batch_id = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S') + '-' + uuid.uuid4().hex[:12]
        batch = output / 'batches' / batch_id
        (batch / 'ods').mkdir(parents=True)
        raw, previous, previous_mapping, sources = {}, {}, {}, {}
        marker = source/'source.json'
        if not marker.is_file():
            raise ValueError('Missing complete snapshot manifest')
        source_metadata = json.loads(marker.read_text(encoding='utf-8'))
        if source_metadata.get('complete') is not True or set(source_metadata.get('files',{})) != set(TABLES):
            raise ValueError('Incomplete source snapshot manifest')
        pointer = output / 'latest.json'
        if pointer.exists():
            old = output / json.loads(pointer.read_text(encoding='utf-8'))['batch']
            previous_mapping = json.loads((old / 'bitmap.json').read_text(encoding='utf-8'))['mapping']
            previous = {t: read_rows(old / 'ods' / (t + '.jsonl')) for t in TABLES}
        for table in TABLES:
            p = source / (table + '.jsonl')
            data = p.read_bytes()
            (batch / 'ods' / p.name).write_bytes(data)
            raw[table] = read_rows(batch / 'ods' / p.name)
            sources[table] = dict(rows=len(raw[table]), sha256=hashlib.sha256(data).hexdigest())
            if sources[table] != source_metadata['files'][table]:
                raise ValueError('Source snapshot checksum mismatch: '+table)
        if (source / 'source.json').exists():
            (batch / 'ods/source.json').write_bytes((source / 'source.json').read_bytes())
        clean, rejected, warnings = normalize(raw)
        quality = dict(rejected=len(rejected), warnings=len(warnings), input_rows=sum(len(x) for x in raw.values()),
                       details=rejected, warning_details=warnings)
        quality['reject_rate'] = len(rejected) / max(quality['input_rows'], 1)
        quality['tables'] = {t:{'input_rows':len(raw[t]),
            'rejected':sum(r['table']==t for r in rejected),
            'reject_rate':sum(r['table']==t for r in rejected)/max(len(raw[t]),1)} for t in TABLES}
        dump(batch / 'quality.json', quality)
        if any(v['reject_rate'] > max_reject_rate for v in quality['tables'].values()):
            raise ValueError('Quality gate rejected batch; see quality.json')
        if not clean['service_records']:
            raise ValueError('No valid service facts')
        conn = build_reference(batch, raw, clean)
        all_dates = [r['service_date'] for r in clean['service_records']] + [r['event_date'] for r in clean['audit_log']]
        end = day(end) if end else max(all_dates)
        start = day(start) if start else (dt.date.fromisoformat(end)-dt.timedelta(days=29)).isoformat()
        if start > end:
            raise ValueError('start must not exceed end')
        bitmap = bitmap_analysis(conn, clean, start, end, previous_mapping)
        if not bitmap['matches_sql']:
            raise ValueError('Bitmap and SQL results differ')
        dump(batch / 'bitmap.json', bitmap)
        for name, rows in clean.items():
            dump(batch / ('dwd_' + name + '.json'), rows)
        tables = {name: [dict(x) for x in conn.execute('SELECT * FROM ' + name)] for name in SQL_TABLES}
        dump(batch / 'tables.json', tables)
        manifest = dict(batch_id=batch_id, status='success', engine=engine, sources=sources,
            quality=quality, metrics=tables['ads_overview'][0],
            bitmap={k:v for k,v in bitmap.items() if k not in ('mapping','daily')},
            changes=snapshot_changes(raw, previous), strategy='full_snapshot', timezone='Asia/Shanghai')
        if engine == 'spark':
            from .spark import build_spark
            manifest['spark'] = build_spark(batch, clean, tables)
        from .report import render
        render(batch, manifest, tables)
        dump(batch / 'manifest.json', manifest)
        temporary = output / ('latest-' + batch_id + '.tmp')
        dump(temporary, {'batch': 'batches/' + batch_id})
        os.replace(str(temporary), str(pointer))
        return manifest
    except Exception as exc:
        if batch:
            dump(batch / 'failure.json', {'status':'failed', 'error_type':type(exc).__name__})
        raise
    finally:
        if conn:
            conn.close()
        lock.unlink()
