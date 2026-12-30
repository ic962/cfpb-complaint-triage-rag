# 数据字典与口径说明

本文件记录本项目实际使用的 CFPB 数据字段、时间口径、噪声处理与重要限制。所有统计以 2026-12-30 本机快照为准，报告中的数字必须能追溯到 `artifacts/metrics/` 下的指标文件。

## 1. 两个官方来源

1. **实时结构化快照**：<a href="https://files.consumerfinance.gov/ccdb/complaints.csv.zip">complaints.csv.zip</a>（下载后 382,805,930 字节；SHA-256 `76a2d0c2ae03dc4d11a73eebd060e8b02797e4ad0db4a10f97192f10d8e5de7a`）。本机快照覆盖 2011-12-01 至 2026-12-29，共 **20,121,541** 条唯一 Complaint ID。当前实时导出为 16 列，**不包含消费者叙述**。
2. **FOIA 叙述档案**：<a href="https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/">CFPB Consumer Complaint Database Narratives Archive</a>。项目下载官方 `CCDB_Export_1` 至 `CCDB_Export_21` 共 21 个 ZIP（合计约 1.43 GB），抽取含叙述的行后得到 **3,851,415** 条叙述，日期范围 2015-03-19 至 2026-08-11。叙述日期端早于结构化快照日期端，是源数据发布政策差异，不是抽取错误。

两份数据均来自 CFPB；本项目没有使用第三方转售的投诉数据。

## 2. 主要字段

| 本项目字段 | CFPB 原始字段 | 用途 | 备注 |
|---|---|---|---|
| `complaint_id` | `Complaint ID` | 唯一标识/连接键 | 字符串保存 |
| `date_received` | `Date received` | 时间切分 | ISO 日期 |
| `product` | `Product` | 业务分层/提示 | CFPB 产品分类曾更名，存在两个相近的 credit reporting 标签 |
| `sub_product` | `Sub-product` | 描述，不做模型特征 | 有缺失 |
| `issue` | `Issue` | 监督标签 | 长尾类别多 |
| `sub_issue` | `Sub-issue` | 描述，不作为主标签 | 缺失较多 |
| `narrative` | `Consumer complaint narrative` | NLP 文本 | 仅 FOIA 档案含此字段 |
| `company` | `Company` | 描述 | 不作为主要模型特征，避免公司规模偏差 |
| `state`/`tags`/`submitted_via` | 同名字段 | 描述/审计 | 有缺失 |
| `company_response` | `Company response to consumer` | **不参与模型** | 事后结果，易导致标签泄漏 |
| `timely_response` | `Timely response?` | **不参与模型** | 事后结果 |

## 3. 清洗与口径

- 全量结构化数据：字符串修剪空值、接收/发送日期转日期、按 `Complaint ID` 去重，Spark 写出 Parquet 与质量摘要。
- 叙述数据：仅保留 `Consumer complaint narrative` 非空行；统一 Unicode/HTML/空白；保留 CFPB 已脱敏的 `XXXX` 占位；去除少于 10 个空白分隔词的极短叙述。
- 精确去重：对 `lower(regexp_replace(narrative, "\\s+", " "))` 做 SHA-256，仅保留日期最早的一条；去重后 **2,513,656** 条。全量叙述中共有 1,308,884 条重复记录（在最短长度过滤后口径为 3,822,540 条，去重后）。
- 建模范围：只在训练期出现频次最高的 15 个 `Issue` 上训练/评估；其他标签记为 `label = null`，不参与主监督任务，但保留在数据中用于解释覆盖边界。
- 训练：2024-01-01 至 2025-06-30；验证：2025-07-01 至 2025-09-30；测试：2025-10-01 至 2025-12-31；2026-01-01 至 2026-08-14 为独立的叙述发布变化/时间漂移观察集。
- 历史向量库：仅测试期之前的、属于头部 15 类的去重叙述，共 **1,580,121** 条（2015–2023 历史库 780,205 + 训练集 667,745 + 验证集 132,171）；不使用测试期样本作为证据。

## 4. 重要限制

- CFPB 数据是消费者单方投诉，不是随机样本，也不代表产品/公司的总体服务质量；投诉数量不能直接解释为公司质量排名。
- 叙述公开需消费者同意；公开叙述约占全部结构化投诉的 19%（3,851,415 / 20,121,541），存在自选择偏差。
- CFPB 在 2026 年停止在实时数据库主动发布叙述；2026 年档案叙述数明显减少，故 2026 仅作漂移检查，不与 2025 主测试混写。
- 叙述经 CFPB 脱敏，但可能仍含个人/账户细节；原始文本和完整样本只保存在本地忽略目录，不入 Git。
- 本研究仅用于课程方法演示，不用于真实信贷、保险、就业等高风险决策，也不提供法律意见。

## 5. 可复现入口

- `configs/cfpb_sources.json`：21 个叙述档案和结构化快照的来源 URL、固定 SHA-256。
- `data/raw/download_manifest.json`：实际下载大小、哈希、时间。
- `artifacts/metrics/extraction_manifest.json`：逐档案抽取行数。
- `artifacts/metrics/structured_profile.json`、`narratives_profile.json`、`narratives_split_summary.json`、`label_mapping.json`：数据质量与切分口径。
