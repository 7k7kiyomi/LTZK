# 测试与验证

## 自动化检查

[GitHub Actions](https://github.com/7k7kiyomi/LTZK/actions/workflows/warehouse.yml) 包含三个独立作业：

| 作业 | 环境 | 检查内容 |
|---|---|---|
| reference | Python 3.10 | 清洗、业务指标、集合计算、快照保护及完整演示 |
| spark | Python 3.10 / Java 17 / Spark 3.5.3 | 日期分区 Parquet 写入与回读、空表处理、Spark/SQLite 结果一致性 |
| postgres | Python 3.10 / PostgreSQL 16 | 白名单抽取、完整快照标记、事务隔离级别与只读状态、账号权限 |

参考引擎测试：

```bash
python -m unittest discover -s warehouse/tests -v
```

Spark 集成测试：

```bash
python -m pip install -r requirements-spark.txt
LTZK_TEST_SPARK=1 python -m unittest discover -s warehouse/tests -p test_spark.py -v
```

PostgreSQL 集成测试需要一次性空数据库。配置 PG* 环境变量后运行：

```bash
python -m pip install -r requirements-postgres.txt
LTZK_TEST_POSTGRES=1 python -m unittest discover -s warehouse/tests -p test_postgres.py -v
```

该测试创建业务测试表和临时只读角色，仅适用于隔离测试环境。

## 覆盖范围

- 三种服务 JSON 结构、非法数据隔离、未知状态、北京时间日期边界。
- 手工预期值核对服务量、完成率及一对多明细处理。
- BitMap 并集、交集、差集、稳定身份映射与 SQL 精确结果对账。
- 重复重跑、更新、物理删除、失败保持旧批次指针。
- 缺失快照完成标记、文件篡改、逐表质量门禁及并发锁。
- Spark 正常表与空可选表的持久化回读。
- PostgreSQL repeatable read、read only 实际状态断言。

## 固定样例

随机种子 42，60 天，3,000 条有效服务单：

| 指标 | 预期值 |
|---|---:|
| 服务申请量 | 3,000 |
| 有效服务量 | 2,291 |
| 完成量（含归档） | 1,533 |
| 取消量 | 709 |
| 归档量 | 772 |
| 完成率 | 66.9140% |

质量报告应隔离 2 条异常记录，并记录 1 条重复主键警告。样例结果见 [demo-summary.json](demo-summary.json)。
