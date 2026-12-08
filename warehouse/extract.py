"""Read-only snapshot. Excludes contacts, private paths and geometry; identities remain local."""
import json
from pathlib import Path

FIELDS = {
 'service_records': ('id','service_number','record_date','unit_id','unit_name','category','service_level','status',
    'compilation_details','print_details','mounting_details','product_details','data_details','other_details','created_at','updated_at'),
 'product_metadata': ('id','product_type','created_at','updated_at','file_size'),
 'version_records': ('id','product_id','version_number','changed_at'),
 'audit_log': ('id','operator_name','action','created_at'),
}


def extract(destination):
    import psycopg
    from psycopg import sql
    from psycopg.rows import dict_row
    root = Path(destination)
    root.mkdir(parents=True,exist_ok=False)
    # libpq reads PGHOST/PGPORT/PGDATABASE/PGUSER/PGPASSWORD/PGSSLMODE.
    # Production credentials stay out of command arguments and files.
    with psycopg.connect('',row_factory=dict_row) as conn:
        conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        conn.read_only = True
        conn.execute("SET LOCAL TIME ZONE 'Asia/Shanghai'")
        conn.execute("SET LOCAL statement_timeout='5min'")
        isolation = conn.execute('SHOW transaction_isolation').fetchone()['transaction_isolation']
        readonly = conn.execute('SHOW transaction_read_only').fetchone()['transaction_read_only']
        if isolation != 'repeatable read' or readonly != 'on':
            raise RuntimeError('Source transaction must be repeatable-read and read-only')
        for table, fields in FIELDS.items():
            query = sql.SQL('SELECT {} FROM {}.{} ORDER BY id').format(
                sql.SQL(',').join(map(sql.Identifier,fields)),sql.Identifier('public'),sql.Identifier(table))
            with conn.cursor(name='extract_'+table) as cursor, (root/(table+'.jsonl')).open('w',encoding='utf-8') as target:
                cursor.execute(query)
                for row in cursor:
                    target.write(json.dumps(row,default=str,ensure_ascii=False)+'\n')
    # Only complete snapshots can be consumed by the normal published workflow.
    from .snapshot import seal_source
    seal_source(root, {'synthetic':False,'strategy':'full_snapshot',
        'isolation':isolation,'read_only':readonly,'timezone':'Asia/Shanghai'})
