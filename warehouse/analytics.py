from .bitmap import StableBitmapIndex


def bitmap_analysis(conn, clean, start, end, previous_mapping):
    indexes = {name: StableBitmapIndex(previous_mapping.get(name)) for name in ('users','units')}
    daily = {'users':{}, 'units':{}}
    for r in clean['audit_log']:
        if r['operator_name'] != 'UNKNOWN':
            k = r['event_date']
            daily['users'][k] = daily['users'].get(k,0) | indexes['users'].encode([r['operator_name']])
    actions = {}
    for r in clean['audit_log']:
        if start <= r['event_date'] <= end and r['operator_name'] != 'UNKNOWN':
            actions[r['action']] = actions.get(r['action'],0) | indexes['users'].encode([r['operator_name']])
    for r in clean['service_records']:
        if r['status'] != 2 and r['unit_key'] != 'name:UNKNOWN':
            k = r['service_date']
            daily['units'][k] = daily['units'].get(k,0) | indexes['units'].encode([r['unit_key']])
    results = {}
    for name, table, column, datecol, clause in (
        ('users','dwd_audit_log','operator_name','event_date',"operator_name<>'UNKNOWN'"),
        ('units','dwd_service_records','unit_key','service_date',"status<>2 AND unit_key<>'name:UNKNOWN'")):
        union, daily_sum = 0, 0
        for d,bits in daily[name].items():
            if start <= d <= end:
                union |= bits
                daily_sum += bits.bit_count()
        sql_count = conn.execute('SELECT COUNT(DISTINCT '+column+') FROM '+table+
            ' WHERE '+datecol+' BETWEEN ? AND ? AND '+clause,(start,end)).fetchone()[0]
        results[name] = dict(distinct_count=union.bit_count(),sql_count=sql_count,
                              daily_distinct_sum=daily_sum,union_hex=hex(union))
    action_counts = {}
    for action,bits in actions.items():
        expected = conn.execute("SELECT COUNT(DISTINCT operator_name) FROM dwd_audit_log WHERE event_date BETWEEN ? AND ? AND action=? AND operator_name<>'UNKNOWN'",(start,end,action)).fetchone()[0]
        if expected != bits.bit_count():
            raise ValueError('Action bitmap reconciliation failed')
        action_counts[action] = expected
    a,b = actions.get('view',0),actions.get('download',0)
    both = conn.execute("SELECT COUNT(*) FROM (SELECT operator_name FROM dwd_audit_log WHERE event_date BETWEEN ? AND ? AND operator_name<>'UNKNOWN' AND action IN ('view','download') GROUP BY operator_name HAVING COUNT(DISTINCT action)=2)",(start,end)).fetchone()[0]
    only_view = conn.execute("SELECT COUNT(DISTINCT operator_name) FROM dwd_audit_log a WHERE event_date BETWEEN ? AND ? AND action='view' AND operator_name<>'UNKNOWN' AND NOT EXISTS (SELECT 1 FROM dwd_audit_log b WHERE b.operator_name=a.operator_name AND b.action='download' AND b.event_date BETWEEN ? AND ?)",(start,end,start,end)).fetchone()[0]
    if both != (a&b).bit_count() or only_view != (a&~b).bit_count():
        raise ValueError('Bitmap intersection/difference reconciliation failed')
    return dict(start=start,end=end,matches_sql=all(v['distinct_count']==v['sql_count'] for v in results.values()),
        counts=results,action_users=action_counts,view_and_download=(a&b).bit_count(),
        view_without_download=(a&~b).bit_count(),mapping={k:x.mapping for k,x in indexes.items()},
        daily={name:{d:hex(bits) for d,bits in values.items()} for name,values in daily.items()})
