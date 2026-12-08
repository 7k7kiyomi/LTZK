"""Synthetic microbenchmark; construction and query timings reported separately."""
import argparse
import json
import platform
import random
import sys
import time
from .bitmap import StableBitmapIndex


def benchmark(events=100000,users=10000,days=30,queries=100,seed=42):
    if min(events,users,days,queries)<1:
        raise ValueError('All sizes must be positive')
    rng=random.Random(seed)
    rows=[(rng.randrange(days),'demo-user-'+str(rng.randrange(users))) for _ in range(events)]
    begin=time.perf_counter()
    index=StableBitmapIndex()
    daily={}
    for d,u in rows:
        daily[d]=daily.get(d,0)|index.encode([u])
    build_seconds=time.perf_counter()-begin
    windows=[]
    for _ in range(queries):
        a=rng.randrange(days)
        windows.append((a,rng.randrange(a,days)))
    begin=time.perf_counter()
    baseline=[len({u for d,u in rows if a<=d<=b}) for a,b in windows]
    scan_seconds=time.perf_counter()-begin
    begin=time.perf_counter()
    answers=[]
    for a,b in windows:
        union=0
        for d in range(a,b+1):
            union|=daily.get(d,0)
        answers.append(union.bit_count())
    bitmap_seconds=time.perf_counter()-begin
    if baseline!=answers:
        raise ValueError('Benchmark answers differ')
    return dict(synthetic=True,events=events,users=users,days=days,queries=queries,seed=seed,
        python=sys.version.split()[0],platform=platform.platform(),
        daily_bitmap_build_seconds=build_seconds,raw_set_query_seconds=scan_seconds,
        precomputed_bitmap_query_seconds=bitmap_seconds,matches_baseline=True,
        bitmap_payload_bytes=sum((v.bit_length()+7)//8 for v in daily.values()),
        mapping_json_bytes=len(json.dumps(index.mapping).encode()),
        note='Compares raw event scans with precomputed daily sets. Includes separate build timing. Payload excludes Python object overhead. Not a SQL-engine or production benchmark.')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--events',type=int,default=100000)
    p.add_argument('--users',type=int,default=10000)
    p.add_argument('--days',type=int,default=30)
    p.add_argument('--queries',type=int,default=100)
    args=p.parse_args()
    print(json.dumps(benchmark(**vars(args)),indent=2))
