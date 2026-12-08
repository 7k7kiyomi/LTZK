"""Spark SQL parity execution, partitioned Parquet, and read-back reconciliation."""
import json
import os
from pathlib import Path


def build_spark(batch, clean, reference):
    from pyspark.sql import SparkSession, types as T, functions as F
    from .pipeline import SCHEMAS, SQL_TABLES, SQL_ROOT
    spark = (SparkSession.builder.master(os.environ.get('LTZK_SPARK_MASTER','local[2]'))
        .appName('LTZK-Warehouse').config('spark.sql.shuffle.partitions','2')
        .config('spark.sql.sources.partitionColumnTypeInference.enabled','false')
        .config('spark.ui.enabled','false').config('spark.sql.session.timeZone','Asia/Shanghai')
        .config('spark.sql.warehouse.dir',(batch/'spark-catalog').resolve().as_uri())
        .getOrCreate())
    spark.sparkContext.setLogLevel('WARN')
    root = batch/'parquet'
    counts = {}
    try:
        partitions = {'service_records':'service_date','product_metadata':'created_date',
                      'version_records':'changed_date','audit_log':'event_date'}
        for name,schema in SCHEMAS.items():
            fields = [T.StructField(s.split()[0],T.LongType() if s.split()[1]=='INTEGER' else T.StringType()) for s in schema.split(',')]
            df = spark.createDataFrame([tuple(r[f.name] for f in fields) for r in clean[name]],T.StructType(fields))
            writer = df.write.mode('error')
            if name in partitions:
                writer = writer.partitionBy(partitions[name])
            path = (root/'dwd'/name).resolve().as_uri()
            writer.parquet(path)
            # Queries read the persisted DWD, not only in-memory frames.
            spark.read.schema(df.schema).parquet(path).createOrReplaceTempView('dwd_'+name)
        dims = {
          'dim_unit':'SELECT unit_key, MAX(unit_name) unit_name FROM dwd_service_records GROUP BY unit_key',
          'dim_category':'SELECT DISTINCT category FROM dwd_service_records',
          'dim_product_type':'SELECT DISTINCT product_type FROM dwd_product_metadata',
          'dim_date':'SELECT service_date business_date FROM dwd_service_records UNION SELECT created_date FROM dwd_product_metadata UNION SELECT changed_date FROM dwd_version_records UNION SELECT event_date FROM dwd_audit_log',
        }
        for name,query in dims.items():
            spark.sql(query).write.mode('error').parquet((root/'dim'/name).resolve().as_uri())
        def canonical(rows):
            def norm(v):
                return round(float(v),10) if isinstance(v,float) or type(v).__name__=='Decimal' else v
            return sorted(json.dumps({k:norm(v) for k,v in r.items()},sort_keys=True) for r in rows)
        for table in SQL_TABLES:
            df = spark.sql((SQL_ROOT/(table+'.sql')).read_text(encoding='utf-8'))
            path = (root/table[:3]/table).resolve().as_uri()
            writer = df.write.mode('error')
            datecol = next((x for x in ('service_date','business_date') if x in df.columns),None)
            if datecol:
                writer = writer.partitionBy(datecol)
            writer.parquet(path)
            loaded = spark.read.schema(df.schema).parquet(path)
            rows = [r.asDict() for r in loaded.collect()]
            if canonical(rows) != canonical(reference[table]):
                raise ValueError('Spark/SQLite mismatch: '+table)
            loaded.createOrReplaceTempView(table)
            counts[table] = len(rows)
        return {'version':spark.version,'parquet_readback_matches_sqlite':True,'table_rows':counts}
    finally:
        spark.stop()
