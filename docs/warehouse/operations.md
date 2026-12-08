# 执行、产物与恢复

## 快照完整性

四个 JSONL 与 source.json 构成一次完整输入。source.json 必须 complete=true，并包含四表的 SHA-256 与非空行数。只有提取器完全成功才写入该标记；run 在复制进 ODS 后按实际字节再次校验。手改输入用于实验时，需显式调用 warehouse.snapshot.seal_source 重新封口，不要对失败的业务抽取手动封口。

每次任务生成独立 batches/<UTC时间-随机ID>。逻辑内容可重跑，批次目录不会复用。发布前执行逐表质量门禁、DWS 服务行数对账、BitMap SQL 集合对账；Spark 路径还执行 Parquet 回读结果对账。所有检查通过后通过 os.replace 切换 latest.json。

产物：ods/*.jsonl、quality.json、warehouse.sqlite、dwd_*.json、tables.json、bitmap.json、manifest.json、report.html。Spark 额外写 parquet/ 下的分层表。SQLite 文件含可直接查询的 ODS/DWD/DIM/DWS/ADS 实体表。

## 质量与恢复

默认每个来源表的拒绝比例上限为 5%，任何一个表超限均失败；--max-reject-rate 0 可启用零容忍。重复投递以警告记录、确定性去重。门禁通过仍会隔离少量坏行，报告不代表业务数据已全部合法。

无效 JSONL 或非对象 JSON 为输入结构错误，整批失败；字段错误逐行隔离。失败批次保留 quality.json（若已到清洗阶段）和 failure.json（仅错误类型）。latest.json 不变。ODS 和隔离报告可能含业务字段，应按数据权限保管。

单个输出根目录通过 .run.lock 拒绝并发写入，保护位图映射和批次指针。进程正常异常均自动清理锁；若进程被强制终止，先确认无任务仍运行，再人工移除对应输出目录的 .run.lock 并重跑。发布协议适用于单机本地文件系统。

## 更新与删除

manifest.changes 比较前后原始快照主键与负载，分别记录 inserted/updated/deleted。全量快照覆盖物理删除与迟到修改，每批重新构建 DWD。

每次批次从上一个成功批次继承 BitMap 映射并追加新实体；映射不复用已删除实体的整数位置。每日集合从当前快照重新构建，因此删除的事件不会残留在当前位图中。历史批次各自保持可追溯。

## 测试

```bash
python -m unittest discover -s warehouse/tests -v
# Linux / WSL2 + Java17 + PySpark
LTZK_TEST_SPARK=1 python -m unittest discover -s warehouse/tests -p test_spark.py -v
```

PostgreSQL 集成测试只在一次性空数据库运行，LTZK_TEST_POSTGRES=1 会创建测试业务表与测试只读角色。extract 命令使用只读事务；测试表由集成测试创建。

GitHub Actions 包含参考引擎、Spark 分区回读、一次性 PostgreSQL 只读抽取三个作业。CI 口令是容器内临时测试值，不是业务凭证。工作流仅授予 contents:read；合成报告产物保留 7 天。

## 发布范围

提交 warehouse/、SQL、文档、依赖声明与 CI。var/、虚拟环境、真实源数据、映射文件、业务报表、私人 ini/env、数据库密码不提交。原平台已有第三方资源与依赖遵循其原许可；新增模块不重新授予整个仓库许可。
