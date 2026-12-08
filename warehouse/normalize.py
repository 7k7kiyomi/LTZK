import datetime as dt
import json

DETAILS = ('compilation_details', 'print_details', 'mounting_details',
           'product_details', 'data_details', 'other_details')
TABLES = ('service_records', 'product_metadata', 'version_records', 'audit_log')


def form_items(value):
    value = json.loads(value) if isinstance(value, str) and value.strip() else value
    if value in (None, '', [], {}):
        return []
    if isinstance(value, dict):
        if 'items' not in value:
            raise ValueError('Non-empty detail object must contain items')
        value = value['items']
    if not isinstance(value, list) or not all(isinstance(x, dict) for x in value):
        raise ValueError('Service details must be objects in an array')
    if any('items' in x for x in value):
        result = []
        for group in value:
            items = group.get('items')
            if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
                raise ValueError('Mixed or invalid grouped details')
            result.extend(items)
        return result
    return value


def day(value):
    # Fixed business timezone: Asia/Shanghai. Naive source timestamps are local time.
    text = str(value or '').strip()
    if len(text) == 10:
        return dt.date.fromisoformat(text).isoformat()
    parsed = dt.datetime.fromisoformat(text.replace('Z', '+00:00'))
    if parsed.tzinfo:
        parsed = parsed.astimezone(dt.timezone(dt.timedelta(hours=8)))
    return parsed.date().isoformat()


def positive_id(value):
    if isinstance(value, bool) or str(value) != str(int(value)) or int(value) <= 0:
        raise ValueError('Primary key must be a positive integer')
    return int(value)


def text(value, fallback='UNKNOWN'):
    return str(value).strip() if value is not None and str(value).strip() else fallback


def normalize(raw):
    clean = {name: [] for name in TABLES}
    clean['service_items'] = []
    rejected, warnings = [], []
    for table in TABLES:
        # Deterministic last-write wins by source update timestamp, then canonical payload.
        chosen = {}
        for r in raw[table]:
            try:
                key = positive_id(r.get('id'))
                rank = (str(r.get('updated_at') or r.get('changed_at') or r.get('created_at') or ''),
                        json.dumps(r, sort_keys=True))
                if key in chosen:
                    warnings.append({'table': table, 'id': key, 'reason': 'duplicate_primary_key'})
                if key not in chosen or rank > chosen[key][0]:
                    chosen[key] = (rank, r)
            except (ValueError, TypeError, OverflowError) as exc:
                rejected.append({'table': table, 'id': r.get('id'), 'reason': str(exc)})
        for key, (_, r) in sorted(chosen.items()):
            try:
                if table == 'service_records':
                    status = int(r['status'])
                    if str(status) != str(r['status']) or status not in (0, 1, 2, 3):
                        raise ValueError('Unknown service status')
                    items = []
                    for field in DETAILS:
                        for n, item in enumerate(form_items(r.get(field))):
                            quantity = int(item.get('quantity', 0))
                            if str(quantity) != str(item.get('quantity', 0)) or quantity < 0:
                                raise ValueError('Quantity must be a non-negative integer')
                            items.append({'service_id': key, 'form': field, 'position': n,
                                          'kind': text(item.get('kind')), 'quantity': quantity})
                    unit_id = r.get('unit_id')
                    unit_name = text(r.get('unit_name'))
                    # ID namespace separates true unit IDs from fallback names.
                    unit_key = 'id:' + str(positive_id(unit_id)) if unit_id and int(unit_id) > 0 else 'name:' + unit_name
                    row = dict(id=key, service_number=text(r.get('service_number')),
                               service_date=day(r.get('record_date')), unit_key=unit_key,
                               unit_name=unit_name, category=text(r.get('category')),
                               service_level=text(r.get('service_level')), status=status)
                elif table == 'product_metadata':
                    row = dict(id=key, product_type=text(r.get('product_type')),
                               created_date=day(r.get('created_at')), file_size=int(r.get('file_size') or 0))
                    if row['file_size'] < 0:
                        raise ValueError('Negative file size')
                elif table == 'version_records':
                    row = dict(id=key, product_id=positive_id(r['product_id']),
                               version_number=positive_id(r['version_number']),
                               changed_date=day(r.get('changed_at')))
                else:
                    # operator_name is the only available source user identity, not a global account ID.
                    row = dict(id=key, operator_name=text(r.get('operator_name')),
                               action=text(r.get('action')), event_date=day(r.get('created_at')))
                clean[table].append(row)
                if table == 'service_records':
                    clean['service_items'].extend(items)
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                rejected.append({'table': table, 'id': key, 'reason': str(exc)})
    products = {x['id'] for x in clean['product_metadata']}
    versions, seen = [], set()
    for r in clean['version_records']:
        k = (r['product_id'], r['version_number'])
        if r['product_id'] not in products or k in seen:
            rejected.append({'table': 'version_records', 'id': r['id'], 'reason': 'orphan_or_duplicate_version'})
        else:
            versions.append(r)
            seen.add(k)
    clean['version_records'] = versions
    return clean, rejected, warnings
