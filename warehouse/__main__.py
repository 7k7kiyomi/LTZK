import argparse
import json
from pathlib import Path
from .demo import generate
from .pipeline import run


def main():
    parser = argparse.ArgumentParser(description='LTZK service/product warehouse')
    sub = parser.add_subparsers(dest='command',required=True)
    for command in ('demo','run'):
        p = sub.add_parser(command)
        p.add_argument('--source',type=Path,default=Path('var/demo-source'))
        p.add_argument('--output',type=Path,default=Path('var/warehouse'))
        p.add_argument('--engine',choices=['sqlite','spark'],default='sqlite')
        p.add_argument('--start')
        p.add_argument('--end')
        p.add_argument('--max-reject-rate',type=float,default=0.05)
        if command == 'demo':
            p.add_argument('--days',type=int,default=60)
            p.add_argument('--services',type=int,default=3000)
            p.add_argument('--seed',type=int,default=42)
    p = sub.add_parser('extract',help='Read-only PostgreSQL full snapshot; uses PG* environment variables')
    p.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    if args.command == 'extract':
        from .extract import extract
        extract(args.output)
        print('Snapshot complete:',args.output)
        return
    if args.command == 'demo':
        # Never overwrite a user-selected source directory with synthetic records.
        if args.source.exists():
            parser.error('Demo source already exists; use run to rerun, or choose a new --source')
        generate(args.source,args.days,args.services,args.seed)
    result = run(args.source,args.output,args.max_reject_rate,args.start,args.end,args.engine)
    print(json.dumps({'status':result['status'],'metrics':result['metrics'],
        'bitmap_matches_sql':result['bitmap']['matches_sql'],
        'report':str((args.output/'batches'/result['batch_id']/'report.html').resolve())},ensure_ascii=True,indent=2))


if __name__ == '__main__':
    main()
