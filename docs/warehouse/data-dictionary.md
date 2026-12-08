# 分层模型与指标口径

业务时区：Asia/Shanghai。带时区时间先转北京时间；源库无时区时间按北京时间解释。默认 BitMap 窗口是所有有效服务/审计日期中最大日期结束的 30 个自然日，包含首尾；可用 --start / --end 明确指定。业务概览统计整个快照，窗口只作用于 BitMap 部分。

## 表与粒度

| 分层 | 表 | 一行的含义 |
|---|---|---|
| ODS | ods_service_records/product_metadata/version_records/audit_log | 原始 JSON 记录；JSONL 另保存字节原样快照 |
| DWD | dwd_service_records | 一个来源 service_records.id 的当前服务单 |
| DWD | dwd_service_items | 服务单 × 明细字段 form × 数组位置；不连接到服务单聚合 SQL |
| DWD | dwd_product_metadata | 一个 product_metadata.id 的当前成果 |
| DWD | dwd_version_records | 一个成果的一个 version_number；拒绝孤立成果引用与重复版本 |
| DWD | dwd_audit_log | 一条审计事件，不按用户去重 |
| DIM | dim_date | 出现过的业务日期，不是连续日期日历 |
| DIM | dim_unit/category/product_type | 当前快照中出现的维度成员，不是历史缓慢变化维度 |
| DWS | dws_service_daily | 申请日期 × 单位标识 × 服务类别 |
| DWS | dws_product_daily | 成果创建日期 × 成果类型 |
| DWS | dws_version_daily | 版本变更日期 × 当前成果类型 |
| ADS | ads_service_trend/unit_ranking/overview | 日趋势、有效服务单位排行、整个快照的业务概览 |

重复主键先按来源 updated_at（否则 changed_at/created_at）字符串、再按规范 JSON 选择最大记录并警告。来源时间字符串须使用一致 ISO 本地格式；并列冲突采用确定性规则，不保证反映真实事务顺序。应在源库维持主键唯一性。

## 服务指标

服务状态定义：0 处理中，1 已完成，2 已取消，3 已归档。统计口径将归档计入完成量。

| 指标 | 公式与范围 |
|---|---|
| 服务申请量 service_count | DWD 有效服务单行数，包含取消；不包含被隔离记录 |
| 有效服务量 eligible_count | status != 2 的服务单数 |
| 完成量 completed_count | status IN (1,3) 的服务单数 |
| 取消量 cancelled_count | status = 2 |
| 归档量 archived_count | status = 3，是完成量的子集，不能再次相加 |
| 完成率 completion_rate | 完成量 / 有效服务量；分母为 0 时 NULL |
| 有效服务单位数 | 窗口内 status != 2 的 unit_key 精确去重，排除 name:UNKNOWN |
| 新增成果量 | 按 created_at 日期统计成果表行数，不代表新增版本量或历史库存 |
| 版本量 | 按 changed_at 日期统计版本表行数，包含原版本记录，非仅“更新次数” |

完成量按申请日期归属，状态取快照时刻当前状态。因此补录或状态更新会重述历史日期统计。本系统没有可靠完成事件时间时，不提供“当日完成量”或履约耗时。成果类型也取当前值，未实现历史维度回溯。

## 身份与空值

- 单位优先使用 `id:<unit_id>`；无正整数 ID 时使用 `name:<去除首尾空格的单位名>`。同名单位可能合并，同一单位 ID 与手工名称可能分裂，名称改动也会改变回退标识；数据治理前不得称为严格法人单位数。
- 日志只提供 operator_name，指标准确名称为“去重操作人标识数”，不能宣称真实账户 UV。空操作人排除。演示中的 view/download 是合成动作；接业务库时实际动作名以源数据为准，没有对应事件时动作集合为空。
- 文本空值归为 UNKNOWN；未知服务状态、非法日期/JSON/数量及版本引用错误隔离。
- 字符串 UNKNOWN 是约定保留值，源库不应将它作为真实单位/人员名。
- 明细 quantity 默认 0，必须非负整数；不同服务形式的数量单位不同，不汇总成无业务含义的“总产量”。
