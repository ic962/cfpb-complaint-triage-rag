# 金融消费投诉智能分单辅助

**《大数据应用综合实习 II》实践项目**  
作者：课程项目作者（姓名、学号见报告统一封面）  
方向：就业岗位相关场景 / 数据科学、机器学习（NLP、LLM）

本项目用 **PySpark + 句嵌入 + Qdrant + 本地 Ollama 大模型**，在 CFPB 美国金融消费投诉数据上构建一个可审计的投诉分单辅助原型：监督模型给出 Top-3 Issue 初判，Qdrant 检索测试期前的相似历史投诉，本地 `qwen2.5:7b` 在检索证据的约束下输出结构化建议、理由和引用。所有结果都要求人工复核，不提供法律意见。

> **仓库不含原始数据文件或批量叙述样本。** 数据下载、完整派生数据、模型权重和向量索引均被 `.gitignore` 排除；仓库保存代码、配置、汇总指标 JSON/CSV、图表和报告。唯一可见的示例是报告界面截图中的一条 CFPB 已公开脱敏测试投诉。完整说明见 [docs/data_dictionary.md](docs/data_dictionary.md) 与 [docs/选题与方案.md](docs/选题与方案.md)。

## 结果摘要

| 模型 | Accuracy | Macro-F1 | Weighted-F1 | Top-3 Accuracy |
|---|---:|---:|---:|---:|
| B0 多数类 | 0.4233 | 0.0397 | 0.2518 | — |
| B1 TF-IDF + SGD（线性） | **0.6543** | **0.6537** | **0.6504** | 0.9629 |
| B2 句嵌入 + 逻辑回归 | 0.5634 | 0.6300 | 0.5786 | **0.9746** |

测试集为 2025 年第四季度的 90,261 条头部 15 类叙述；B2 的训练仅使用 85,348 条采样叙述且 `lbfgs` 在 250 次迭代时未完全收敛，因此 B2 不是最终唯一依据。工作台默认展示 B1 的监督初判，B2 作为嵌入模型对照保留在指标中。

- 结构化数据：**20,121,541** 条（2011-12-01 至 2026-12-29，CFPB 实时导出）。
- 公开叙述：**3,851,415** 条，来自 21 个 CFPB FOIA 官方档案；精确去重后 **2,513,656** 条（去重 1,308,884 条）。
- 建模：头部 15 类 Issue；训练 2024-01-01 至 2025-06-30；验证 2025-07-01 至 2025-09-30；主测试 2025-10-01 至 2025-12-31；2026 数据仅作发布变化/漂移观察。
- 历史向量库：测试期前、头部 15 类、去重后 **1,580,121** 条叙述（2015–2023 历史库 780,205 + 训练集 667,745 + 验证集 132,171），未把测试期样本放进索引。
- 检索（120 条分层样本）：同 Issue@1/3/5/10 为 51.7% / 74.2% / 80.0% / 90.8%，MRR 0.6447，平均检索耗时约 0.033 秒。
- 本地 LLM 对比（同一 120 条）：无检索 Top-1 23.3%、Top-3 35.0%、平均延迟 2.96 秒；RAG Top-1 **63.3%**、Top-3 **76.7%**、平均延迟 5.02 秒。两者 JSON 合法率均为 100%；RAG 引用 ID 有效率 100%，引用案例 Issue 与建议 Issue 一致率 85.2%。
- 完整指标：见 [artifacts/metrics/retrieval_metrics.json](artifacts/metrics/retrieval_metrics.json) 与 [artifacts/metrics/rag_metrics.json](artifacts/metrics/rag_metrics.json)。

## 目录结构

```text
.
├─ README.md
├─ requirements.txt / requirements-lock.txt
├─ configs/
│  └─ cfpb_sources.json
├─ scripts/
│  ├─ download_cfpb.py
│  ├─ setup_windows_hadoop.py
│  ├─ extract_narratives.py
│  ├─ etl_structured_spark.py
│  ├─ profile_narratives_spark.py
│  ├─ prepare_narratives_spark.py
│  ├─ train_classifiers.py
│  ├─ build_embeddings.py
│  ├─ index_qdrant.py
│  ├─ make_eval_sample.py
│  ├─ eval_retrieval.py
│  ├─ run_rag_eval.py
│  ├─ evaluate_rag.py
│  ├─ make_figures.py
│  └─ build_report.py
├─ src/complaint_triage/
│  ├─ embeddings.py / retrieval.py
│  ├─ ollama_client.py / prompts.py / rag_core.py
│  ├─ text.py / io_utils.py
├─ app/streamlit_app.py
├─ tests/
├─ docs/
├─ reports/
│  ├─ figures/
│  └─ 大数据应用综合实习II-实践报告.pdf
├─ assets/报告封面模板.docx
├─ data/                 # 本地，不入库
├─ artifacts/            # 本地派生指标/索引，不入库
└─ tools/                # Qdrant / Hadoop Windows 二进制，不入库
```

## 环境（本机已实测）

| 组件 | 实测版本/配置 |
|---|---|
| OS | Windows 11 Pro (10.0.26300) |
| CPU | Intel Core i7-12650H，10 核 16 线程 |
| RAM | 约 16 GB |
| GPU | NVIDIA GeForce RTX 4060 Laptop，8 GB 显存 |
| Python | 3.12.14（项目 `.venv`） |
| Java | Microsoft JDK 17.0.8.7（Spark 用；系统默认 Java 25 不用于 Spark） |
| PySpark | 4.3.0，`local[6]`，driver 8 GB |
| PyTorch | 2.9.1+cu130 |
| 嵌入模型 | `BAAI/bge-small-en-v1.5`（384 维） |
| 大模型 | Ollama `qwen2.5:7b`，7.6B，Q4_K_M，Ollama 0.40.25 |
| 向量库 | Qdrant 1.21.0 Windows 原生程序（无 Docker） |

PowerShell 中激活虚拟环境并安装：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Windows 下 PySpark 需要可用的 `HADOOP_HOME`（包含 `winutils.exe`）。仓库提供一个下载脚本，文件写入被忽略的 `tools/hadoop/bin/`：

```powershell
python scripts\setup_windows_hadoop.py
```

> 本机系统代理会把 `httpx` 的 `127.0.0.1` 请求转发到代理（返回 502）；`src/complaint_triage/retrieval.py` 与 `scripts/index_qdrant.py` 已在代码中自动把 `127.0.0.1,localhost` 写入 `NO_PROXY`，无需手工修改系统代理。

## 一键式核心流程（按顺序）

以下命令均从仓库根目录执行。

### 1. 下载数据

```powershell
python scripts\download_cfpb.py --workers 4
python -m zipfile -e data\raw\complaints.csv.zip data\raw\
python scripts\extract_narratives.py
```

`download_cfpb.py` 把 21 个叙述档案放到 `data/raw/narratives/`，把实时结构化快照放到 `data/raw/`，并写 `data/raw/download_manifest.json`（文件大小、SHA-256、时间）。  
结构化快照当前 SHA-256：`76a2d0c2ae03dc4d11a73eebd060e8b02797e4ad0db4a10f97192f10d8e5de7a`。

### 2. Spark 处理

```powershell
python scripts\etl_structured_spark.py --driver-memory 8g --cores 6
python scripts\profile_narratives_spark.py
python scripts\prepare_narratives_spark.py --driver-memory 8g --cores 6
```

- ETL 读取 20,121,541 行结构化 CSV，按 Complaint ID 去重，写 `data/processed/structured_clean.parquet`。
- 叙述阶段抽取 3,851,415 行，统一空白、过滤少于 10 词、按规范化叙述 SHA-256 去重，得 2,513,656 条。
- 切分规则与标签集合写入 `artifacts/metrics/narratives_split_summary.json`、`label_mapping.json`。

### 3. 模型、嵌入与向量库

```powershell
python scripts\train_classifiers.py --tfidf-train-sample 180000 --embedding-train-sample 100000 --test-limit 150000
python scripts\build_embeddings.py
```

启动 Qdrant（另开终端）：

```powershell
New-Item -ItemType Directory -Force artifacts\qdrant\storage,artifacts\qdrant\snapshots | Out-Null
$env:QDRANT__STORAGE__STORAGE_PATH = (Resolve-Path artifacts\qdrant\storage).Path
$env:QDRANT__STORAGE__SNAPSHOTS_PATH = (Resolve-Path artifacts\qdrant\snapshots).Path
$env:QDRANT__TELEMETRY_DISABLED = "true"
.\tools\qdrant\qdrant.exe --disable-telemetry
```

检查并开始 Ollama（若已安装 Ollama 服务，通常已自动监听 11434）：

```powershell
ollama pull qwen2.5:7b
ollama list
```

建索引（可重复运行，按 shard 断点续建）：

```powershell
python scripts\index_qdrant.py
```

Qdrant 必须先于索引/评估/Streamlit 启动；`BuildEmbeddings` 与 `train_classifiers` 的嵌入部分不要同时运行，以免 8 GB 显存不足。重跑 `train_classifiers.py` 时如果已有 `artifacts/b2_*_embeddings.npy`，可加 `--reuse-b2-embeddings` 跳过重复嵌入。

### 4. 评估与 RAG

```powershell
python scripts\make_eval_sample.py --per-label 8
python scripts\eval_retrieval.py
python scripts\run_rag_eval.py --mode no_rag
python scripts\run_rag_eval.py --mode rag
python scripts\evaluate_rag.py
```

`run_rag_eval.py` 按 Complaint ID 追加运行、支持中断后续跑。`artifacts/eval/rag_sample.parquet` 与 `manual_review_sheet.csv` 含投诉原文/片段，只在本机保留，不在 Git 中。

### 5. 界面

```powershell
streamlit run app\streamlit_app.py
```

打开默认 `http://localhost:8501`。界面需要 Qdrant、Ollama 和 `artifacts/models` 已就绪；选择本地测试样本或粘贴脱敏英文叙述后点击“运行分析”。

### 6. 图表与报告

```powershell
python scripts\make_figures.py
python scripts\collect_environment.py
python scripts\build_report.py
```

报告由 `assets/报告封面模板.docx` 生成，PDF 输出在 `reports/`。封面姓名与学号已按学生提供信息填写；远程仓库链接由学生在创建仓库后补入，**不伪造链接**。

## 关键结果

### 结构化数据与叙述

| 项目 | 数值 | 出处 |
|---|---:|---|
| 结构化投诉总行数 | 20,121,541 | `artifacts/metrics/structured_profile.json` |
| 日期范围 | 2011-12-01 至 2026-12-29 | 同上 |
| 公开叙述总数 | 3,851,415 | `artifacts/metrics/narratives_profile.json` |
| 叙述日期范围 | 2015-03-19 至 2026-08-11 | 同上 |
| 叙述精确重复行 | 1,308,884（最短词数过滤后口径） | `narratives_split_summary.json` |
| 去重后唯一叙述 | 2,513,656 | 同上 |
| 历史检索库（头部 15 类，测试期前合计） | 1,580,121（历史 780,205 + 训练 667,745 + 验证 132,171） | 同上 |
| 主测试集（头部 15 类） | 90,261（覆盖率 80.71%） | 同上 |

### 检索与 RAG

检索 Top-5 同标签命中率 80.0%，MRR 0.6447；RAG Top-1 63.3%，无检索 Top-1 23.3%；RAG Top-3 76.7%，无检索 Top-3 35.0%。RAG 引用 ID 有效率为 100%，引用案例 Issue 与建议 Issue 一致率为 85.2%。完整指标见 [artifacts/metrics/retrieval_metrics.json](artifacts/metrics/retrieval_metrics.json)、[artifacts/metrics/rag_metrics.json](artifacts/metrics/rag_metrics.json)，报告第 5 章给出对比表。RAG 评测样本为测试期 15 类各 8 条（共 120 条），不参与索引与训练。

## 已知限制

- CFPB 投诉是消费者单方指控，不是随机样本，未经核实；数据库不代表产品/公司质量排名。
- 公开叙述只覆盖约 19% 的结构化投诉（自选择偏差）；2026 年 CFPB 停止主动发布叙述，2026 数据只作漂移观察。
- 监督与 RAG 主任务只覆盖训练期头部 15 类 Issue；其他 Issue 在数据中保留但不参与主指标。
- B1/B2 是指标基线，不是生产级模型；B2 的 `lbfgs` 在 250 次迭代达到上限（ConvergenceWarning），报告如实记录。
- 人工引用核查是本研究的计划环节，`docs/ai_usage.md` 列出学生必须完成但尚未完成的复核项；提交前应由本人完成。
- RAG 输出受本地 7B 模型能力、提示词与检索召回限制，不能替代合规、法律或风控人员的判断；不应把演示输出当作真实个案结论。

## 代码仓库

远程仓库链接：<https://github.com/ic962/cfpb-complaint-triage-rag>

本地 Git 仓库已初始化并关联该远程地址；如后续需要重新推送，可按 `docs/repo_setup.md` 操作。
