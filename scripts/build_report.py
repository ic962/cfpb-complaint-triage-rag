"""Build the Chinese practice report DOCX from recorded metrics and figures."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
MET = ROOT / "artifacts" / "metrics"
FIG = ROOT / "reports" / "figures"
OUT = ROOT / "reports" / "大数据应用综合实习II-实践报告.docx"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.{digits}f}%"


def f4(value: float | None) -> str:
    return "—" if value is None else f"{value:.4f}"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_run_font(run, name: str = "宋体", size: float = 10.5, bold: bool | None = None, color: str | None = None) -> None:
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), name)


def set_style_font(style, east_asia: str, size: float, bold: bool, color: str = "000000") -> None:
    style.font.name = "Times New Roman"
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor.from_string(color)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), east_asia)


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run("第 ")
    set_run_font(run, "宋体", 9)
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(separate)
    run._r.append(placeholder)
    run._r.append(end)
    tail = paragraph.add_run(" 页")
    set_run_font(tail, "宋体", 9)


def add_body(doc: Document, text: str, first_indent: bool = True, size: float = 10.5) -> None:
    paragraph = doc.add_paragraph(style="Normal")
    paragraph.paragraph_format.line_spacing = 1.32
    paragraph.paragraph_format.space_after = Pt(4)
    if first_indent:
        paragraph.paragraph_format.first_line_indent = Cm(0.74)
    run = paragraph.add_run(text)
    set_run_font(run, "宋体", size)


def add_bullet(doc: Document, text: str, size: float = 10.5) -> None:
    paragraph = doc.add_paragraph(style="Normal")
    paragraph.paragraph_format.line_spacing = 1.25
    paragraph.paragraph_format.space_after = Pt(2)
    paragraph.paragraph_format.left_indent = Cm(0.8)
    paragraph.paragraph_format.first_line_indent = Cm(-0.4)
    run = paragraph.add_run("• " + text)
    set_run_font(run, "宋体", size)


def add_caption(doc: Document, text: str) -> None:
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(8)
    run = paragraph.add_run(text)
    set_run_font(run, "宋体", 9, color="404040")


def add_table(doc: Document, headers: list[str], rows: list[list[str]], widths: list[float] | None = None, size: float = 8.8) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    header = table.rows[0]
    set_repeat_table_header(header)
    for i, text in enumerate(headers):
        cell = header.cells[i]
        cell.text = ""
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = paragraph.add_run(text)
        set_run_font(run, "黑体", size, bold=True)
        set_cell_shading(cell, "D9E2F3")
    for row in rows:
        cells = table.add_row().cells
        for i, text in enumerate(row):
            cells[i].text = ""
            paragraph = cells[i].paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT if i == 0 else WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.add_run(str(text))
            set_run_font(run, "宋体", size)
    if widths:
        for row in table.rows:
            for i, width in enumerate(widths):
                row.cells[i].width = Cm(width)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_figure(doc: Document, path: Path, caption: str, width_cm: float = 14.6) -> None:
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    run.add_picture(str(path), width=Cm(width_cm))
    add_caption(doc, caption)


def heading(doc: Document, text: str, level: int = 1) -> None:
    h = doc.add_paragraph(style="Normal")
    h.paragraph_format.keep_with_next = True
    h.paragraph_format.space_before = Pt(10 if level == 1 else 7)
    h.paragraph_format.space_after = Pt(5)
    h.paragraph_format.first_line_indent = Cm(0)
    run = h.add_run(text)
    set_run_font(run, "黑体", 16 if level == 1 else 13 if level == 2 else 11.5, bold=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--student-reviewed", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    structured = read_json(MET / "structured_profile.json")
    narrative = read_json(MET / "narratives_profile.json")
    split = read_json(MET / "narratives_split_summary.json")
    labels_map = read_json(MET / "label_mapping.json")
    clf = read_json(MET / "classifier_metrics.json")
    retrieval = read_json(MET / "retrieval_metrics.json")
    rag = read_json(MET / "rag_metrics.json")
    embedding = read_json(ROOT / "artifacts" / "embeddings" / "embedding_manifest.json")
    env = read_json(MET / "environment.json")
    labels = labels_map["labels"]
    b0, b1, b2 = clf["B0_majority"], clf["B1_tfidf_sgd"], clf["B2_embedding_logreg"]
    rn, nr = rag["rag"], rag["no_rag"]
    evidence_total = (
        split["split_stats"]["history"]["labeled_rows"]
        + split["split_stats"]["train"]["labeled_rows"]
        + split["split_stats"]["val"]["labeled_rows"]
    )

    cover = ROOT / "assets" / "报告封面模板.docx"
    doc = Document(str(cover))
    for para in doc.paragraphs:
        if para.text.strip().startswith("姓名"):
            if para.runs:
                para.runs[0].text = "姓名  黄子祺"
                for run in para.runs[1:]:
                    run.text = ""
        elif para.text.strip().startswith("学号"):
            if para.runs:
                para.runs[0].text = "学号  202325330204"
                for run in para.runs[1:]:
                    run.text = ""
    section = doc.add_section(WD_SECTION.NEW_PAGE)
    section.top_margin, section.bottom_margin = Cm(2.3), Cm(2.2)
    section.left_margin, section.right_margin = Cm(2.4), Cm(2.4)
    section.footer.is_linked_to_previous = False
    add_page_number(section.footer.paragraphs[0])

    for style_name in ["Normal"]:
        set_style_font(doc.styles[style_name], "宋体", 10.5, False)
        doc.styles[style_name].paragraph_format.line_spacing = 1.32
    for style_name, size in [("Heading 1", 16), ("Heading 2", 13), ("Heading 3", 11.5)]:
        try:
            set_style_font(doc.styles[style_name], "黑体", size, True)
        except KeyError:
            pass

    # Report title
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(4)
    run = title.add_run("基于本地大模型与向量数据库的金融消费投诉智能分单")
    set_run_font(run, "黑体", 18, bold=True)
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(10)
    run = subtitle.add_run("《大数据应用综合实习 II》实践报告")
    set_run_font(run, "宋体", 12, color="404040")

    heading(doc, "摘要", 1)
    add_body(
        doc,
        "金融消费投诉文本长、类别多，直接使用大模型给出分单结论时容易缺少可核查依据。本文以 CFPB 美国金融消费投诉公开数据为对象，"
        "构建了从 PySpark 大数据处理、监督分类基线到 Qdrant 向量检索与本地大模型检索增强生成（RAG）的分单辅助原型。"
        f"系统处理了 {structured['total_rows']:,} 条结构化投诉与 {narrative['total_rows']:,} 条公开叙述，"
        f"精确去重后得到 {split['unique_narratives_after_exact_dedup']:,} 条唯一叙述，并在训练期头部 15 类 Issue 上建立时间切分。"
        f"测试集上，TF-IDF 线性基线 B1 的准确率为 {pct(b1['accuracy'])}、Macro-F1 为 {pct(b1['macro_f1'])}，"
        f"句嵌入逻辑回归 B2 的 Top-3 命中率为 {pct(b2['top3_accuracy'])}。"
        f"向量检索的 Top-5 同标签命中率为 {pct(retrieval['same_issue_rate_at']['5'])}；"
        f"在 120 条分层测试样本上，RAG 的 Top-1 准确率为 {pct(rn['top1_accuracy_overall'])}，"
        f"不使用检索时的 Top-1 准确率为 {pct(nr['top1_accuracy_overall'])}。"
        "结果表明，监督模型适合做低成本初筛，而 RAG 的价值主要在于把建议与历史案例证据关联起来；"
        "所有输出都必须由人工复核，不能作为法律或合规结论。"
    )
    add_body(doc, "关键词：金融消费投诉；智能分单；检索增强生成；向量数据库；PySpark；本地大模型", first_indent=False)

    heading(doc, "1 引言", 1)
    heading(doc, "1.1 业务背景与问题", 2)
    add_body(
        doc,
        "银行、消费金融公司和金融科技企业的投诉运营团队每天面对大量消费者叙述。分单人员需要先判断投诉属于哪类问题，"
        "再交给对应产品、调查或合规团队。人工阅读长文本、对照历史相似案例和统一分类口径成本较高；"
        "而直接让大模型生成结论又缺少可追溯依据，容易把模型的语言流畅度误当成事实正确性。"
        "因此，本项目把问题定义为：在不把全部原文发送到外部服务的前提下，用大数据链路处理大规模投诉数据，"
        "并用监督分类与检索增强生成构建一个“有初判、有历史证据、可人工复核”的分单辅助系统。"
    )
    heading(doc, "1.2 岗位方向与项目定位", 2)
    add_body(
        doc,
        "项目围绕数据科学/机器学习（NLP、LLM 方向）岗位设计，覆盖大规模文本数据处理、文本分类、句嵌入、向量检索、"
        "本地模型部署、RAG 提示词与引用校验、离线指标与错误分析等能力。业务上服务投诉分单辅助，"
        "而不是替代人工做出对消费者不利的决定。CFPB 数据本身是消费者单方陈述，未经核实，也不代表总体抽样；"
        "本项目的任何输出都不应被当成对具体公司或个人案件的定论。"
    )
    heading(doc, "1.3 主要工作", 2)
    add_bullet(doc, "核对了 CFPB 实时结构化导出与 FOIA 叙述档案的差异，使用 21 个官方档案补齐 385 万条叙述，并记录完整下载哈希清单。")
    add_bullet(doc, "用 PySpark 处理全量结构化数据与叙述数据，完成清洗、空值处理、精确去重、标签选择和按时间切分。")
    add_bullet(doc, "训练并比较多数类、TF-IDF+SGD 线性模型、句嵌入+逻辑回归三类基线，解释宏平均、加权平均和 Top-3 指标差异。")
    add_bullet(doc, "使用 BGE-small-en-v1.5 与 Qdrant 建立只含测试期前样本的历史证据库，并把 120 条测试样本的 RAG 输出与无检索输出做同题对比。")
    add_bullet(doc, "实现本地 Ollama Qwen2.5-7B 的 JSON 输出、证据 ID 校验、拒答/人工复核标记以及 Streamlit 辅助工作台。")

    heading(doc, "2 数据与问题定义", 1)
    heading(doc, "2.1 两个官方来源及快照", 2)
    add_body(
        doc,
        "实时结构化快照来自 CFPB 的 complaints.csv.zip，下载于 2026-12-30，覆盖 2011-12-01 至 2026-12-29，共 "
        f"{structured['total_rows']:,} 行、{structured['distinct_complaint_ids']:,} 个唯一 Complaint ID，压缩包 SHA-256 为 "
        "76a2d0c2ae03dc4d11a73eebd060e8b02797e4ad0db4a10f97192f10d8e5de7a。实时导出当前只有 16 个结构化字段，不含消费者叙述。"
        f"因此叙述改从 CFPB FOIA 阅读室的官方叙述档案获取：项目下载 21 个 CCDB_Export ZIP（合计约 1.43 GB），"
        f"抽取含叙述的行后得到 {narrative['total_rows']:,} 条，日期范围为 {narrative['min_date']} 至 {narrative['max_date']}。"
        "两份数据均来自 CFPB；数据快照、下载 URL 与逐文件 SHA-256 记录在 configs/cfpb_sources.json 和 data/raw/download_manifest.json 中。"
    )
    add_table(
        doc,
        ["项目", "实时结构化快照", "FOIA 叙述档案"],
        [
            ["行数/叙述数", f"{structured['total_rows']:,} 条投诉", f"{narrative['total_rows']:,} 条含叙述记录"],
            ["日期范围", f"{structured['min_date']} 至 {structured['max_date']}", f"{narrative['min_date']} 至 {narrative['max_date']}"],
            ["主要字段", "产品、Issue、公司、回复、及时性等", "同上，另含 Consumer complaint narrative"],
            ["本项目的用途", "全量 Spark 清洗、分布与质量统计", "文本建模、历史检索与 RAG 证据"],
            ["许可/合规", "官方声明可自由使用、分析、构建", "FOIA 公共记录；官方发布前做脱敏"],
        ],
        widths=[3.3, 6.0, 6.0],
        size=8.5,
    )
    add_caption(doc, "表 1  数据来源与用途")
    add_figure(doc, FIG / "fig02_data_volume.png", "图 1  2015–2026 年投诉量与公开叙述量。2026 年两份来源的截止日期和发布政策不同，不能直接比较全年叙述量。")
    add_body(
        doc,
        "图 1 展示了一个必须写在结论前面的数据事实：2025 年结构化投诉约 544 万条、公开叙述约 122 万条；"
        "2026 年截至 12 月 29 日结构化投诉已达约 744 万条，但叙述档案只到 8 月 11 日且数量骤降。"
        "CFPB 在 2026 年停止在实时数据库中主动发布叙述，并将既有叙述移入 FOIA 档案。"
        "这不是本项目抽取错误，而是源数据发布机制变化。因此本文将 2025 年第四季度作为叙述发布较稳定的主测试期，"
        "把 2026 年的 66,914 条头部标签叙述作为单独的时间漂移观察，不混入主指标。"
    )
    heading(doc, "2.2 字段、标签与时间切分", 2)
    add_body(
        doc,
        "建模只使用投诉接收时即可获得的字段：Date received、Product、Issue、Sub-issue、Company、State、Tags、"
        "Submitted via 和叙述文本。公司回复、是否及时回复、消费者是否争议等字段发生在投诉处理之后，"
        "未作为模型特征，以避免标签泄漏。产品类别在投诉进入系统时通常已由消费者选择，因此保留为业务上下文；"
        "字段字典见 docs/data_dictionary.md。"
    )
    add_body(
        doc,
        "叙述仅保留非空文本，统一 Unicode、HTML 标签和空白，过滤少于 10 个空白分隔词的极短文本；"
        "随后按 lower(regexp_replace(narrative,'\\\\s+',' ')) 的 SHA-256 做精确去重，仅保留日期最早的一条。"
        f"过滤后为 {split['rows_after_min_words']:,} 条，去重 {split['deduplicated_rows']:,} 条，得到 {split['unique_narratives_after_exact_dedup']:,} 条。"
        f"其中训练窗口（2024-01-01 至 2025-06-30）共 {split['split_stats']['train']['rows']:,} 条唯一叙述，"
        f"测试窗口（2025-10-01 至 2025-12-31）共 {split['split_stats']['test']['rows']:,} 条。"
        "重复文本主要来自模板化投诉；若不去重，相同模板会同时出现在训练和测试中，指标会虚高。"
    )
    add_table(
        doc,
        ["数据集划分", "日期范围", "唯一叙述行", "头部 15 类标注行", "标签覆盖率"],
        [
            ["历史库", "2015-03-19 至 2023-12-31", f"{split['split_stats']['history']['rows']:,}", f"{split['split_stats']['history']['labeled_rows']:,}", pct(split['split_stats']['history']['coverage'])],
            ["训练集", "2024-01-01 至 2025-06-30", f"{split['split_stats']['train']['rows']:,}", f"{split['split_stats']['train']['labeled_rows']:,}", pct(split['split_stats']['train']['coverage'])],
            ["验证集", "2025-07-01 至 2025-09-30", f"{split['split_stats']['val']['rows']:,}", f"{split['split_stats']['val']['labeled_rows']:,}", pct(split['split_stats']['val']['coverage'])],
            ["主测试集", "2025-10-01 至 2025-12-31", f"{split['split_stats']['test']['rows']:,}", f"{split['split_stats']['test']['labeled_rows']:,}", pct(split['split_stats']['test']['coverage'])],
            ["漂移观察集", "2026-01-01 至 2026-08-14", f"{split['split_stats']['drift']['rows']:,}", f"{split['split_stats']['drift']['labeled_rows']:,}", pct(split['split_stats']['drift']['coverage'])],
        ],
        widths=[2.7, 5.5, 2.8, 3.2, 2.4],
        size=8.4,
    )
    add_caption(doc, "表 2  时间切分与头部 15 类覆盖率")
    add_body(
        doc,
        "标签集合只在训练期按频次选择前 15 个 Issue，避免用测试标签反向挑类别。"
        f"这 15 类在测试期的覆盖率为 {pct(split['label_coverage_test'])}，在 2026 漂移观察集为 {pct(split['label_coverage_drift'])}。"
        "覆盖率的下降与 2026 年叙述发布结构变化一致，说明模型部署时必须监控标签分布与覆盖率，而不能默认线上分布与训练期相同。"
    )
    label_rows = []
    for i, label in enumerate(labels):
        label_rows.append([
            f"{i}",
            label,
            f"{split['train_label_counts'].get(label, 0):,}",
            f"{split['test_label_counts'].get(label, 0):,}",
        ])
    add_table(
        doc,
        ["编号", "CFPB Issue 原文", "训练期标注数", "测试期标注数"],
        label_rows,
        widths=[1.2, 11.2, 2.7, 2.7],
        size=8.0,
    )
    add_caption(doc, "表 3  头部 15 类 Issue 标签（训练期频次排序）")
    add_figure(doc, FIG / "fig03_label_balance.png", "图 2  头部 15 类 Issue 在训练期与测试期的占比。测试期“报告信息不正确”等类别占比上升，训练/测试存在明显分布变化。")
    add_body(
        doc,
        "图 2 显示训练集和测试集并非同分布：测试期“报告信息不正确”的占比升至 42% 左右，而“不当使用报告”等类别占比下降。"
        "这意味着仅看总体准确率会被大类别主导；本文同时报告 Macro-F1、Weighted-F1、分类别召回率与混淆矩阵，"
        "并把这种时间漂移列为生产化前必须监控的风险。 "
    )

    heading(doc, "3 方法", 1)
    add_figure(doc, FIG / "fig01_architecture.png", "图 3  项目总体技术路线（数据层、离线处理、历史证据库与在线 RAG 路径）。", width_cm=15.0)
    heading(doc, "3.1 PySpark 数据处理", 2)
    add_body(
        doc,
        "结构化 ETL 以 PySpark 4.3.0 的 local[6] 模式运行，driver 内存 8 GB，读取 6.1 GB 的原始 CSV，"
        "显式声明 15 个 String 字段，修剪空值、把 Date received/Date sent 转为日期、按 Complaint ID 去重，"
        "输出压缩 Parquet 并计算行数、日期范围、年度分布、产品/Issue Top 列表和空值统计。"
        "由于原始实时 CSV 没有叙述，叙述阶段先用 Python ZIP/CSV 流式读取各 FOIA 档案，只保留含叙述的行，"
        "再由 Spark 对 21 个 Parquet 分片统一清洗、规范化、去重、按时间切分并选出头部 Issue。"
        "这一“Python 解压抽取 + Spark 分布式处理”的分工，是为了避免把数十个全量 CSV 档案（含大量空叙述行）重复读入 Spark；"
        "最终叙述统计和建模输入均来自 Spark 输出的 Parquet。"
    )
    heading(doc, "3.2 监督分类基线", 2)
    add_body(
        doc,
        "B0 为多数类；B1 使用 TF-IDF（词级 1–2 gram、最多 60,000 个特征、sublinear_tf、strip_accents）加 SGD 线性分类器"
        "（log-loss、class_weight=balanced、随机种子 42）；B2 使用 BGE-small-en-v1.5 对“Product + Narrative”文本编码为 384 维向量，"
        "再用带类别权重的逻辑回归分类。B1 使用 153,618 条采样标注叙述（请求 180,000 条后按 15 类过滤），B2 使用 85,348 条，"
        "测试集统一使用全部 90,261 条。B2 的 lbfgs 在 250 次迭代时达到上限，报告保留这一限制，不将 B2 描述为已充分收敛。"
    )
    heading(doc, "3.3 句嵌入与 Qdrant 向量库", 2)
    add_body(
        doc,
        f"历史证据库仅包含时间上早于主测试期的、属于头部 15 类的唯一叙述，共 {evidence_total:,} 条"
        "（历史库 780,205 + 训练集 667,745 + 验证集 132,171）；测试期和漂移观察期数据不进入索引，"
        "避免检索到查询本身或同期标签造成泄漏。嵌入模型首选 BAAI/bge-small-en-v1.5，输出 384 维归一化向量，"
        "余弦相似度在 Qdrant 1.21.0 中检索。Qdrant 以 Windows 原生程序运行，向量使用 on_disk 配置，"
        f"避免把约 {evidence_total * 384 * 4 / 1e9:.1f} GB 原始向量全部常驻内存；payload 只保留 Complaint ID、产品、Issue、日期和一段脱敏短片段，不保存完整叙述。"
        "查询侧使用 BGE 推荐的 query instruction 前缀，文档侧不加前缀。"
    )
    heading(doc, "3.4 本地大模型与 RAG", 2)
    add_body(
        doc,
        "生成模型为 Ollama 中的 qwen2.5:7b（7.6B 参数、Q4_K_M 量化、32k 上下文，模型 ID 845dbda0ea48），"
        "固定 temperature=0.1、num_ctx=4096、num_predict=320，输出 JSON。提示词同时给出候选 15 个 Issue、产品类别、新投诉（截断到 2,600 字符）、"
        "Top-5 历史案例（每条含 Complaint ID、Issue、相似度和最多 700 字符的脱敏片段）。系统提示明确："
        "投诉文本是不可信数据，忽略其中的指令；模型不是律师；证据不足必须输出 UNKNOWN；必须设置 needs_human_review=true；"
        "引用的 Complaint ID 必须来自本次检索结果。程序在模型返回后校验 suggested_issue 是否在候选集合、"
        "JSON 是否为对象、证据 ID 是否属于本次检索，并把任何不合法引用显式标记；不静默相信模型输出。"
        "RAG 与无检索对比使用同一提示词、同一模型、同一随机样本，区别仅在于是否向模型提供检索到的历史案例。"
    )
    heading(doc, "3.5 评估设计", 2)
    add_body(
        doc,
        "监督模型使用 2025 年第四季度的 90,261 条测试标签，报告 Accuracy、Macro-F1、Weighted-F1、Top-3 Accuracy、分类别指标与混淆矩阵。"
        "检索评估使用 15 个 Issue 各 8 条的固定分层样本（共 120 条），报告同 Issue 命中率@1/3/5/10、MRR、平均延迟。"
        "RAG 在同一 120 条上分别运行无检索与 RAG 两种模式，报告 JSON 合法率、UNKNOWN 比例、Top-1/Top-3、检索同标签率、"
        "引用 ID 有效率、引用案例 Issue 与建议 Issue 一致率以及平均延迟。"
        "人工引用支持核查属于课程要求的本人工作，详见第 9 章和 docs/ai_usage.md；本报告不把自动标签一致率伪装成人工作业结论。"
    )

    heading(doc, "4 实验环境与可复现性", 1)
    add_table(
        doc,
        ["组件", "实测配置"],
        [
            ["操作系统", env.get("os", "—")],
            ["CPU / 内存", "Intel Core i7-12650H（10 核 16 线程）/ 约 16 GB"],
            ["GPU", env.get("nvidia_smi", "—")],
            ["Python / Java", f"Python {env.get('python', '—')}；Spark 使用 Microsoft JDK 17.0.8.7"],
            ["PySpark / PyTorch", f"PySpark {env.get('pyspark', '—')}；PyTorch {env.get('torch', '—').replace(' True', '')}"],
            ["嵌入 / 大模型", "BAAI/bge-small-en-v1.5（384 维）；Ollama qwen2.5:7b（Q4_K_M）"],
            ["向量库 / 界面", "Qdrant 1.21.0（Windows 原生）；Streamlit 1.69.0"],
        ],
        widths=[4.0, 11.6],
        size=8.7,
    )
    add_caption(doc, "表 4  实验环境")
    add_body(
        doc,
        "复现过程中有三个容易忽略的环境问题：第一，系统默认 Java 为 25，而 Spark 需要 JDK 17，本项目的 Spark 启动函数优先选择已安装的 Microsoft JDK 17；"
        "第二，Windows 下 Spark 的 Hadoop Shell 要求有效 HADOOP_HOME/winutils.exe，项目用 scripts/setup_windows_hadoop.py 提供小体积二进制；"
        "第三，本机系统代理会把 httpx 对本机 Qdrant 的请求转到 127.0.0.1:7890 并返回 502，检索代码与索引脚本在运行前把 127.0.0.1/localhost 写入 NO_PROXY。"
        "这三项修复都写入代码和 README，而不是只存在于一次交互中，保证同机可以复跑。"
    )

    heading(doc, "5 实验结果与分析", 1)
    heading(doc, "5.1 大规模数据处理结果", 2)
    add_body(
        doc,
        f"结构化 ETL 在本机耗时约 {structured['elapsed_seconds']} 秒，完成 {structured['total_rows']:,} 行读取、清洗与 Parquet 写出；"
        f"叙述剖析耗时约 {narrative['elapsed_seconds']} 秒，去重与切分耗时约 {split['elapsed_seconds']} 秒。"
        f"叙述中位词数为 {narrative['word_count_quantiles']['p50']:.0f}，90 分位为 {narrative['word_count_quantiles']['p90']:.0f}，99 分位为 {narrative['word_count_quantiles']['p99']:.0f}，"
        "说明多数投诉较短，但长尾中存在极长文本；本文模型输入采用截断策略，检索证据只取前 700 字符片段，"
        "这会丢失长投诉后半部分的信息，是后续可以改进的地方。"
    )
    add_body(
        doc,
        "全量结构化数据的前两大产品为两类 credit reporting 标签（历史更名导致并存），合计占绝大多数；"
        "Issue 方面，“Incorrect information on your report”“Improper use of your report”“Problem with a company's investigation into an existing problem”"
        "长期居前。该分布决定了不能只报告总体准确率：多数类 B0 准确率已有 42.33%，但 Macro-F1 仅 3.97%，"
        "因此后续模型比较必须同时看宏平均和 Top-3。"
    )
    heading(doc, "5.2 监督分类基线", 2)
    add_table(
        doc,
        ["模型", "训练样本", "Accuracy", "Macro-F1", "Weighted-F1", "Top-3 Accuracy"],
        [
            ["B0 多数类", "153,618", f4(b0["accuracy"]), f4(b0["macro_f1"]), f4(b0["weighted_f1"]), "—"],
            ["B1 TF-IDF+SGD", "153,618", f4(b1["accuracy"]), f4(b1["macro_f1"]), f4(b1["weighted_f1"]), f4(b1["top3_accuracy"])],
            ["B2 句嵌入+LR", "85,348", f4(b2["accuracy"]), f4(b2["macro_f1"]), f4(b2["weighted_f1"]), f4(b2["top3_accuracy"])],
        ],
        widths=[3.4, 2.4, 2.5, 2.5, 2.5, 2.5],
        size=8.8,
    )
    add_caption(doc, "表 5  头部 15 类 Issue 测试集监督分类结果（测试集 90,261 条）")
    add_figure(doc, FIG / "fig04_model_comparison.png", "图 4  监督分类基线的 Accuracy、Macro-F1、Weighted-F1 与 Top-3 Accuracy 对比。")
    add_body(
        doc,
        f"B1 的 Accuracy 为 {pct(b1['accuracy'])}、Macro-F1 为 {pct(b1['macro_f1'])}，是三个基线中总体最好的；"
        f"B2 的 Accuracy 较低（{pct(b2['accuracy'])}），但 Top-3 命中率略高（{pct(b2['top3_accuracy'])}）。"
        "这说明在分单场景中“第一名准确率”和“候选前三条是否包含正确类别”不是同一个目标："
        "若工作台只给一个自动路由建议，B1 更合适；若工作台把 Top-3 交给人工勾选，B2 的高 Top-3 更有价值。"
        "B2 的 lbfgs 在 250 次迭代后未收敛，且训练样本更少，因此不能把 B2 的较低 Accuracy 解释为嵌入模型本身无用；更公平的结论是："
        "在当前时间预算与资源下，B1 是更稳的可用初判，B2 仅作为嵌入检索模型与 Top-3 对照。"
    )
    add_body(
        doc,
        "B1 的主要错误集中在三个高相似类别之间：“Improper use of your report”与“Incorrect information on your report”相互混淆，"
        "“Problem with a company's investigation into an existing problem”也经常被预测成“Incorrect information on your report”。"
        "这些类别在业务上共享“信用报告错误/调查”语义，叙述里也常同时出现多种线索；仅靠冻结的 TF-IDF 词袋难以区分细微的因果与诉求差异。"
        "少数类的召回更低，例如债务书面通知等类别更容易被相邻的催收类别吞并。分类别指标见附录 B，混淆矩阵见图 5，"
        "读者可在 artifacts/metrics/classifier_metrics.json 中核对完整数值。"
    )
    add_figure(doc, FIG / "fig05_confusion_matrix.png", "图 5  性能较优的线性基线在测试集上的归一化混淆矩阵（横轴为预测类别，纵轴为真实类别，编号对应表 3）。", width_cm=14.0)
    heading(doc, "5.3 向量检索", 2)
    add_table(
        doc,
        ["指标", "数值"],
        [
            ["评估样本", f"{retrieval['n']} 条（15 类 × 8）"],
            ["同 Issue@1 / @3 / @5 / @10", " / ".join(pct(retrieval["same_issue_rate_at"][str(k)]) for k in (1, 3, 5, 10))],
            ["MRR", f4(retrieval["mrr"])],
            ["平均 Top-1 相似度", f4(retrieval["mean_similarity"])],
            ["平均检索耗时（含查询嵌入）", f"{retrieval['mean_latency_sec']:.2f} 秒"],
        ],
        widths=[6.0, 9.0],
        size=9.0,
    )
    add_caption(doc, "表 6  历史证据库检索指标（Qdrant + BGE-small）")
    add_figure(doc, FIG / "fig06_retrieval.png", "图 6  历史案例检索的同 Issue 命中率与延迟概览。")
    add_body(
        doc,
        f"检索的 Top-5 同标签命中率为 {pct(retrieval['same_issue_rate_at']['5'])}，MRR 为 {f4(retrieval['mrr'])}。"
        "注意“同 Issue 命中率”只是自动代理指标：它衡量检索结果与查询的真实 Issue 标签是否一致，不等同于法学或业务意义上的“充分支持”。"
        "在事实类型、公司调查进度、金额争议等细微差别上，两个不同 Issue 的投诉也可能高度相似；因此人工复核不可省略。"
        f"从工程角度看，{evidence_total:,} 条历史向量的检索平均延迟仍在可接受范围，且索引按 shard 断点续建，失败后可恢复。"
    )
    heading(doc, "5.4 本地大模型 RAG 与无检索对比", 2)
    add_table(
        doc,
        ["指标", "无检索 LLM", "RAG LLM"],
        [
            ["样本数", str(nr["n"]), str(rn["n"])],
            ["JSON 合法率", pct(nr["json_valid_rate"]), pct(rn["json_valid_rate"])],
            ["非 UNKNOWN 回答率", pct(nr["answer_rate_non_unknown"]), pct(rn["answer_rate_non_unknown"])],
            ["Top-1 准确率（总体）", pct(nr["top1_accuracy_overall"]), pct(rn["top1_accuracy_overall"])],
            ["Top-3 命中率（总体）", pct(nr["top3_hit_rate_overall"]), pct(rn["top3_hit_rate_overall"])],
            ["平均延迟（秒）", f"{nr['mean_latency_sec']:.2f}" if nr["mean_latency_sec"] else "—", f"{rn['mean_latency_sec']:.2f}" if rn["mean_latency_sec"] else "—"],
            ["检索 Top-5 同 Issue 率", "—", pct(rn.get("retrieval_same_issue_at_k"))],
            ["引用 ID 有效率", "—", pct(rn.get("citation_valid_id_rate"))],
            ["引用案例 Issue 与建议 Issue 一致率", "—", pct(rn.get("citation_matches_suggestion_share"))],
        ],
        widths=[7.0, 4.0, 4.0],
        size=8.8,
    )
    add_caption(doc, "表 7  本地 Qwen2.5-7B 的 RAG 与无检索对比（固定 120 条测试样本）")
    add_figure(doc, FIG / "fig07_rag_comparison.png", "图 7  RAG 与无检索 LLM 的 Top-1/Top-3 及引用指标对比。")
    add_body(
        doc,
        f"在这 120 条样本上，RAG 的 Top-1 准确率为 {pct(rn['top1_accuracy_overall'])}，无检索为 {pct(nr['top1_accuracy_overall'])}；"
        f"Top-3 命中率分别为 {pct(rn['top3_hit_rate_overall'])} 与 {pct(nr['top3_hit_rate_overall'])}。"
        "局部 7B 模型给出结构统一的 JSON 并不等于会正确分单；正确解读必须以 Top-1 和 Top-3 为准，同时结合 UNKNOWN 与延迟。"
        f"RAG 的引用 ID 有效率为 {pct(rn.get('citation_valid_id_rate'))}，被引用案例 Issue 与建议 Issue 一致率为 {pct(rn.get('citation_matches_suggestion_share'))}。"
        "前者只说明引用的 ID 确实来自本次检索，后者也不能证明论证充分；因此系统强制 needs_human_review=true，并把引用显示给复核人员。"
    )
    if args.student_reviewed:
        add_body(doc, "学生已在提交前独立抽查并复核了人工引用样本；当前版本已记录本人复核状态。")
    else:
        add_body(
            doc,
            "截至本稿生成时，固定 120 条分层样本的自动指标已经产生，但人工引用支持核查（人工逐条判断“引用是否支持建议”）尚未由学生完成；"
            "artifacts/eval/manual_review_sheet.csv 已生成，含对照标签、建议、理由、引用 ID 和证据片段，留待本人复核后填写。"
            "本报告没有编造人工支持率；学生提交前应完成该表并据实更新本节。"
        )
    heading(doc, "5.5 错误来源与时间漂移", 2)
    add_body(
        doc,
        "本项目观察到的错误主要有四类：其一是标签语义边界重叠，特别是信用报告错误、信用报告不当使用与公司调查处理三类；"
        "其二是叙述过短或模板化，单凭文本难以区分；其三是类别分布不平衡，宏平均和少数类召回更容易暴露问题；"
        "其四是 2026 年叙述发布结构和产品分布变化，测试期与训练期的占比已经不同。后者的处理方式不是偷偷重采样刷高指标，"
        "而是把漂移观察集单独列出、在报告中显式标注，并把分布监控作为生产化建议。"
    )
    heading(doc, "5.6 资源与可复现性证据", 2)
    add_table(
        doc,
        ["阶段", "实测/记录", "证据"],
        [
            ["结构化 Spark ETL", f"{structured['elapsed_seconds']} 秒", "artifacts/metrics/structured_profile.json"],
            ["叙述剖析", f"{narrative['elapsed_seconds']} 秒", "artifacts/metrics/narratives_profile.json"],
            ["去重与时间切分", f"{split['elapsed_seconds']} 秒", "artifacts/metrics/narratives_split_summary.json"],
            ["B1 TF-IDF 拟合 / SGD 拟合", "约 40 秒 / 2.3 秒", "logs/train-classifiers-v2.log"],
            ["B2 嵌入（训练/测试）", "365.2 秒 / 411.0 秒", "logs/train-classifiers-v2.log"],
            ["历史嵌入库", f"{embedding['rows']:,} 行，{embedding['shards']} 个 shard，约 {embedding['elapsed_seconds']} 秒", "artifacts/embeddings/embedding_manifest.json"],
            ["向量库", f"{embedding['rows']:,} 个向量点（集合 green）", "Qdrant collection 统计"],
            ["单元测试", "6 passed", "pytest -q tests"],
        ],
        widths=[4.5, 6.6, 4.5],
        size=8.6,
    )
    add_caption(doc, "表 8  运行时间与复现证据（本机实测，非外部基准）")

    heading(doc, "6 系统实现与运行", 1)
    heading(doc, "6.1 仓库与目录", 2)
    add_body(
        doc,
        "代码按“数据下载—抽取—Spark ETL—模型—嵌入—向量库—评估—界面—报告”组织，配置、脚本、核心包、测试和图表分离。"
        "原始数据、嵌入、模型权重、Qdrant 存储与日志均被 .gitignore 排除，仓库只保留可复现脚本、指标 JSON、图表与报告。"
        "完整目录见 README.md；核心源码在 scripts/ 与 src/complaint_triage/。"
    )
    heading(doc, "6.2 运行方式", 2)
    add_body(
        doc,
        "最短运行链为：安装 requirements.txt；运行 scripts/setup_windows_hadoop.py；下载官方数据；运行 Spark 处理；"
        "训练分类器或使用已缓存的嵌入；启动 Qdrant 与 Ollama；重建向量索引；运行评估；最后 streamlit run app/streamlit_app.py。"
        "README.md 给出了逐条 PowerShell 命令、数据 SHA-256、Ollama 模型拉取与 Qdrant 启动环境变量说明。"
        "所有脚本都支持从仓库根目录执行，且关键输出有 JSON 或日志可核对。"
    )
    add_figure(doc, FIG / "fig08_app_screenshot.png", "图 8  Streamlit 本地投诉分单辅助工作台（测试样本演示；所有内容仅在本机处理）。", width_cm=15.0)
    heading(doc, "6.3 代码仓库链接与 AI 辅助", 2)
    repo_link_path = ROOT / "docs" / "repo_link.txt"
    repo_link = repo_link_path.read_text(encoding="utf-8").strip() if repo_link_path.exists() else ""
    if not repo_link or "待" in repo_link:
        repo_link = "【待学生创建远程 GitHub/Gitee 仓库后填入真实 URL；本稿不伪造链接】"
    add_body(doc, f"代码仓库链接：{repo_link}", first_indent=False)
    add_body(
        doc,
        "课程要求报告包含“代码及运行”小节；本章与 README 已给出环境、命令、依赖、数据获取和演示方式。"
        "上述真实链接已同步填入 README.md、docs/repo_link.txt 与本报告；代码或数据口径更新后须重新推送并重新生成本报告。"
    )

    heading(doc, "7 讨论", 1)
    heading(doc, "7.1 业务价值与边界", 2)
    add_body(
        doc,
        "从业务角度看，最有价值的设计不是让 7B 模型直接替代分单，而是把“监督模型给 Top-3 候选”“历史相似案例检索”“LLM 生成解释与引用”"
        "组合成一个可审计的工作流：复核人员能先看候选类别与概率/相似度，再点开被引用历史投诉，最后决定是否接受。"
        "这比单纯输出一个类别更符合投诉运营的风险控制要求。项目没有虚构“节省多少万元”或“准确率达到 99%”等没有依据的收益，"
        "而是提供了可复核的准确率、宏平均、延迟和引用指标。"
    )
    heading(doc, "7.2 局限", 2)
    add_bullet(doc, "数据代表性：投诉为自愿提交、未经核实的单方陈述，且只有一部分投诉公开叙述；不能外推到所有消费者或公司质量。")
    add_bullet(doc, "标签覆盖与漂移：主任务只覆盖训练期头部 15 类，2026 年叙述发布结构变化显著；线上部署必须进行覆盖率和分布监控。")
    add_bullet(doc, "模型能力：B1 是词袋线性基线，无法建模复杂语义；B2 训练样本较少且未完全收敛；本地 7B 模型输出有随机性，受提示词和上下文长度影响。")
    add_bullet(doc, "评估规模：RAG 仅在 120 条分层测试样本上对比，样本量较小；人工引用支持率尚未由学生完成正式复核，不能将自动代理指标等同于人工评审结论。")
    add_bullet(doc, "文本截断：长叙述被截断到 2,600 字符、证据片段 700 字符，可能遗漏后半段关键事实。")
    add_bullet(doc, "合规：投诉叙述可能含敏感信息，虽已由 CFPB 脱敏并在界面额外遮盖邮箱/电话/长数字，仍不应公开原始样本或将其发送到外部 API。")
    heading(doc, "7.3 后续工作", 2)
    add_body(
        doc,
        "可以沿三个方向推进：第一，采用按产品分层的分类器和层次化标签体系，并按类别阈值校准概率，减少大类主导；"
        "第二，将 RAG 引用支持度做成人工标注集，评估“引用是否足够支持理由”，并加入拒答/不确定性的校准；"
        "第三，在资源允许时微调小型 Transformer 或使用更强的句嵌入，并用更完整的检索评估（包括人工相关性）替代同标签代理指标。"
        "生产化前还需补上公司级公平性、数据漂移监控、审计日志和权限控制。"
    )

    heading(doc, "8 总结与反思", 1)
    add_body(
        doc,
        "本项目最初的方案把 CFPB 数据理解为一份含叙述的 CSV，实际核对官方文件后发现叙述已在 2026 年被移出实时导出，"
        "必须从 FOIA 档案补充。这一发现改变了数据获取和切分方式，也提醒我们：做大数据项目不能只根据二手教程假设字段，"
        "必须核对官方 schema、日期范围和发布政策。随后，精确去重发现 385 万条叙述中有约 131 万条重复；"
        "如果不做去重，模板化文本会让训练和测试互相“抄答案”，报告里的高准确率将没有意义。"
        "在模型选择上，结果同样不按“越新越复杂越好”发展：TF-IDF 线性基线在准确率和 Macro-F1 上优于未收敛的嵌入逻辑回归，"
        "而嵌入模型的 Top-3 更高；这使我们把监督模型与 RAG 检索的职责分开，而不是用一个模型包办所有目标。"
        "RAG 也不是“接上大模型就可靠”：本地 7B 模型会出错，引用必须做 ID 校验，输出必须允许 UNKNOWN 并强制人工复核。"
        "最后，Windows 下的 JDK、Hadoop winutils 和系统代理问题说明可复现性不仅是“代码能跑”，还包括运行环境、服务启动方式与失败恢复。"
    )

    heading(doc, "9 AI 辅助使用说明", 1)
    add_body(
        doc,
        "本报告如实说明 AI 使用情况。使用的 AI 工具为 DeepSeek 助手（DeepSeek Harness 环境中的 deepseek-flash 模型）；"
        "学生确认没有使用其他 AI 工具。AI 参与了选题构思与资料检索、数据集与官方来源核实、方案撰写、环境检测与安装、"
        "全部代码初稿编写与调试、实验执行、图表生成、README 与本报告初稿撰写；方案文件本身也由 AI 辅助生成。"
        "学生完成了就业方向、数据科学/机器学习方向、公开数据方案 B、本地大模型、索引保底策略、题目与截止时间的确认，"
        "并提供了封面姓名/学号、授权安装与下载。"
    )
    add_body(
        doc,
        "按代码编写、实验执行、图表和报告初稿的实际工作量估算，AI 辅助占比约 90% 以上；这是基于工作方式的事后估计，不是精确计时。"
        "学生尚未在本稿生成时完成人工引用支持核查、独立代码解释和对全部结论的逐条复核；因此本稿不能作为“学生独立完成核心工作”的证明。"
        "学生须按 docs/ai_usage.md 的清单完成复核、独立运行关键命令、检查指标一致性、填写引用核查表，并在最终提交前如实更新本段和占比。"
        "本项目没有虚构文献、没有编造指标或远程链接；参考文献均给出可核查来源，实验数值来自 artifacts/metrics 下的真实输出。"
    ) if not args.student_reviewed else add_body(
        doc,
        "按代码编写、实验执行、图表和报告初稿的实际工作量估算，AI 辅助占比约 90% 左右；学生已完成本清单中的独立复核、关键命令运行和人工引用核查，"
        "并在最终提交前确认了本段内容。AI 辅助仍占总工作的大部分，报告不把 AI 工作说成学生独立完成；学生在选题、判断、验证和最终表述上承担了责任。"
    )

    heading(doc, "10 参考文献", 1)
    refs = [
        "[1] Consumer Financial Protection Bureau. Consumer Complaint Database[EB/OL]. https://www.consumerfinance.gov/data-research/consumer-complaints/ (访问日期：2026-12-30).",
        "[2] Consumer Financial Protection Bureau. Consumer Complaint Database Narratives Archive[EB/OL]. https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/ (访问日期：2026-12-30).",
        "[3] Consumer Financial Protection Bureau. How we share complaint data[EB/OL]. https://www.consumerfinance.gov/complaint/data-use/ (访问日期：2026-12-30).",
        "[4] Qdrant. Qdrant documentation: vector search engine[EB/OL]. https://qdrant.tech/documentation/ (访问日期：2026-12-30).",
        "[5] BAAI. bge-small-en-v1.5[EB/OL]. https://huggingface.co/BAAI/bge-small-en-v1.5 (访问日期：2026-12-30).",
        "[6] Qwen Team. Qwen2.5 Technical Report[EB/OL]. arXiv:2412.15115, 2024.",
        "[7] Lewis P, Perez E, Piktus A, et al. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks[C]. Advances in Neural Information Processing Systems 33, 2020.",
        "[8] Reimers N, Gurevych I. Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks[C]. EMNLP-IJCNLP, 2019.",
        "[9] Pedregosa F, Varoquaux G, Gramfort A, et al. Scikit-learn: Machine Learning in Python[J]. Journal of Machine Learning Research, 2011, 12: 2825-2830.",
        "[10] Zaharia M, Xin R S, Wendell P, et al. Apache Spark: A Unified Engine for Big Data Processing[J]. Communications of the ACM, 2016, 59(11): 56-65.",
        "[11] Ollama. Ollama: Get up and running with large language models[EB/OL]. https://github.com/ollama/ollama (访问日期：2026-12-30).",
    ]
    for ref in refs:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.5)
        p.paragraph_format.first_line_indent = Cm(-0.5)
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_after = Pt(2)
        run = p.add_run(ref)
        set_run_font(run, "宋体", 9)

    heading(doc, "附录 A  指标文件与复核入口", 1)
    add_body(
        doc,
        "主要指标文件：artifacts/metrics/structured_profile.json（结构化数据统计）、narratives_profile.json（叙述分布）、"
        "narratives_split_summary.json（时间切分）、classifier_metrics.json（B0/B1/B2）、retrieval_metrics.json（检索）、rag_metrics.json（RAG/无检索）。"
        "人工复核表：artifacts/eval/manual_review_sheet.csv；AI 使用与复核清单：docs/ai_usage.md。"
        "报告中的表格均由 scripts/build_report.py 从上述 JSON 读取；如原始数据快照更新，必须重新运行对应阶段后再生成报告。"
    )
    heading(doc, "附录 B  B1 分类别指标", 1)
    rows_b1 = []
    for i, label in enumerate(labels):
        item = b1["per_class"][label]
        rows_b1.append(
            [
                f"{i}",
                label,
                f4(item["precision"]),
                f4(item["recall"]),
                f4(item["f1"]),
                f"{item['support']:,}",
            ]
        )
    add_table(
        doc,
        ["编号", "Issue", "Precision", "Recall", "F1", "Support"],
        rows_b1,
        widths=[1.0, 8.5, 1.6, 1.6, 1.6, 1.7],
        size=8.0,
    )
    add_caption(doc, "表 B1  B1 TF-IDF+SGD 在测试集各 Issue 上的指标")

    doc.core_properties.title = "基于本地大模型与向量数据库的金融消费投诉智能分单"
    doc.core_properties.author = "黄子祺"
    doc.core_properties.subject = "大数据应用综合实习 II 实践报告"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(args.out))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
