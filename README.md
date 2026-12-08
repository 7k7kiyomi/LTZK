# 陇图智控：地图成果与服务运营数据仓库

[![Warehouse verification](https://github.com/7k7kiyomi/LTZK/actions/workflows/warehouse.yml/badge.svg)](https://github.com/7k7kiyomi/LTZK/actions/workflows/warehouse.yml)

面向地图服务与成果管理的离线数据分析项目。以 PostgreSQL/PostGIS 业务数据为来源，通过分层建模、数据清洗、Spark SQL 聚合和 BitMap 集合运算，构建服务运营与成果管理指标。

## 五分钟演示

需要 Python 3.10+。参考引擎只使用标准库，无需安装 QGIS、数据库或 Spark。

```bash
git clone https://github.com/7k7kiyomi/LTZK.git
cd LTZK
python -m warehouse demo
python -m unittest discover -s warehouse/tests -v
```

命令会生成固定种子的**合成数据**，处理 3,000 条有效服务单，打印 HTML 报告的绝对路径。打开该文件即可查看服务趋势、完成率、单位排行、成果新增和 BitMap 去重对账。

不运行代码也可下载并打开仓库附带的 [合成数据示例报告](docs/warehouse/demo-report.html)，或直接查看 [示例指标 JSON](docs/warehouse/demo-summary.json)。

再次处理同一份快照：

```bash
python -m warehouse run --source var/demo-source --output var/warehouse
```

`demo` 不覆盖已有输入目录。需要新样例时，使用 `--source var/demo-source-2`。所有运行结果在被 Git 忽略的 `var/` 中；`latest.json` 指向最近成功批次。

## 核心链路

```mermaid
flowchart LR
    A[PostgreSQL / PostGIS 业务库] -->|只读一致性快照| B[ODS JSONL + 哈希清单]
    G[固定种子合成数据] --> B
    B --> C[DWD 清洗明细 / DIM 维表]
    C --> D[DWS 日汇总]
    D --> E[ADS 趋势 / 完成率 / 单位排行]
    C --> F[每日 BitMap / 跨日交并差]
    F --> H[COUNT DISTINCT 对账]
    E --> I[独立 HTML 报告]
```

- **分层建模**：服务单、服务明细、成果、成果版本、审计事件分别确定粒度，避免一对多关联放大指标。
- **清洗与质量**：兼容三种服务 JSON 明细；坏日期、未知状态、非法 JSON、孤立版本进入隔离报告；逐源表质量门禁。
- **批次可靠性**：完整快照文件哈希校验、单写入锁、重跑一致、更新/物理删除对账；失败批次不切换成功指针。
- **精确 BitMap**：追加式稳定整数映射，每日集合预计算，按窗口合并；活跃操作人、覆盖服务单位以及动作交集/差集与 SQL 对账。
- **两个执行路径**：SQLite 参考引擎便于阅读和演示；Spark SQL 路径重用 SQL，写入按业务日期分区的 Parquet，并回读逐表对账。

## Spark SQL / Parquet

推荐 Linux/WSL2、Python 3.10 和 Java 17。原生 Windows 的 Hadoop 本地文件系统依赖可能需要额外配置；优先用 Linux 环境复现。

```bash
python -m pip install -r requirements-spark.txt
python -m warehouse demo --source var/spark-source --output var/spark-warehouse --engine spark
```

成功批次包含 `parquet/dwd`、`parquet/dim`、`parquet/dws` 和 `parquet/ads`。DWS/ADS 的 Spark 回读结果必须与 SQLite 参考结果一致。日期分区采用本地文件系统存储。

## PostgreSQL 数据接入

```bash
python -m pip install -r requirements-postgres.txt
# 使用本机环境变量配置 PGHOST、PGPORT、PGDATABASE、PGUSER、PGPASSWORD、PGSSLMODE
python -m warehouse extract --output var/business-source-001
python -m warehouse run --source var/business-source-001 --output var/business-warehouse
```

抽取读取 `public` schema 下的白名单字段，使用专用只读账号和 `REPEATABLE READ READ ONLY` 事务。自定义表结构须核对字段映射。包含单位名称和操作人标识的快照、映射及报表保存在本地运行目录。

## 阅读入口

| 内容 | 位置 |
|---|---|
| 分层模型、指标及身份限制 | [数据字典](docs/warehouse/data-dictionary.md) |
| 快照、失败恢复、执行与测试 | [运行指南](docs/warehouse/operations.md) |
| BitMap 原理与实测边界 | [BitMap 分析](docs/warehouse/bitmap.md) |
| 自动化检查与固定样例 | [测试与验证](docs/warehouse/verification.md) |
| SQL | [warehouse/sql](warehouse/sql) |
| 业务数据库实现 | [map_product_manager_tools/database](map_product_manager_tools/database) |

## 桌面业务系统

桌面系统包括 `LTZK.sln`、`LTZK.vcxproj`、`DataCatalog*`、`Workspace*`、`auth/` 和成果管理模块。构建依赖 Visual Studio 2019 v142、Qt 5、QGIS 3.28.15、GDAL、PostgreSQL/PostGIS，需要配置对应头文件、库和运行环境。数仓模块可独立运行。

## 数据处理约定

采用全量快照、当前状态维度和批次级发布。服务完成率按申请日期及快照时刻状态统计；操作人指标基于日志标识字段。具体粒度、身份限制和指标分母见数据字典。示例与性能实验使用合成数据。
