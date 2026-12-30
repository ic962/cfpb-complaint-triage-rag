"""Generate report figures from recorded metrics.

All figures are deterministic and read only from artifacts/metrics or
artifacts/eval.  Complaint narratives are never included in figures.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
FIG_DIR = ROOT / "reports" / "figures"
MET = ROOT / "artifacts" / "metrics"
FIG_DIR.mkdir(parents=True, exist_ok=True)

LABEL_ZH = {
    "Incorrect information on your report": "报告信息不正确",
    "Improper use of your report": "不当使用报告",
    "Problem with a company's investigation into an existing problem": "公司调查处理问题",
    "Attempts to collect debt not owed": "催收不存在的债务",
    "Managing an account": "账户管理",
    "Other transaction problem": "其他交易问题",
    "Written notification about debt": "债务书面通知",
    "Problem with a purchase shown on your statement": "账单所示购买问题",
    "False statements or representation": "虚假陈述或表述",
    "Trouble during payment process": "支付过程问题",
    "Dealing with your lender or servicer": "与放贷/服务商交涉",
    "Took or threatened to take negative or legal action": "负面/法律行动威胁",
    "Closing an account": "关闭账户",
    "Fraud or scam": "欺诈或诈骗",
    "Problem caused by your funds being low": "资金不足问题",
}


def load(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def box(ax, x, y, w, h, title, body, color="#E8F1FB", edge="#2F5597"):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.008,rounding_size=0.018",
        linewidth=1.4, edgecolor=edge, facecolor=color,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h * 0.70, title, ha="center", va="center", fontsize=10.5, weight="bold")
    ax.text(x + w / 2, y + h * 0.34, body, ha="center", va="center", fontsize=8.6, linespacing=1.35)


def arrow(ax, x1, y1, x2, y2, color="#555555"):
    ax.add_patch(
        FancyArrowPatch(
            (x1, y1), (x2, y2),
            arrowstyle="-|>", mutation_scale=13, linewidth=1.2, color=color,
            shrinkA=1, shrinkB=1,
        )
    )


def fig_architecture() -> None:
    fig, ax = plt.subplots(figsize=(12, 6.2))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    box(ax, 0.02, 0.69, 0.20, 0.24, "数据来源", "CFPB 实时结构化快照\n20,121,541 条\n+\nFOIA 叙述档案 3,851,415 条", "#FFF2CC", "#BF9000")
    box(ax, 0.28, 0.69, 0.20, 0.24, "PySpark 大数据处理", "字段清洗 / 空值处理\n精确去重 2,513,656 条\n时间切分与标签集合", "#DDEBF7", "#2F5597")
    box(ax, 0.54, 0.69, 0.20, 0.24, "历史证据库", "测试期前头部 15 类\n1,580,121 条去重叙述\n仅用测试期前数据", "#E2EFDA", "#548235")
    box(ax, 0.80, 0.69, 0.18, 0.24, "本地向量索引", "BGE-small-en-v1.5\n384 维归一化嵌入\nQdrant（磁盘向量）", "#E2EFDA", "#548235")
    arrow(ax, 0.22, 0.81, 0.28, 0.81)
    arrow(ax, 0.48, 0.81, 0.54, 0.81)
    arrow(ax, 0.74, 0.81, 0.80, 0.81)

    box(ax, 0.02, 0.22, 0.18, 0.24, "新投诉输入", "英文消费者叙述\n已知产品类别\n（脱敏后）", "#FCE4D6", "#C55A11")
    box(ax, 0.25, 0.22, 0.19, 0.24, "监督分类基线", "B1: TF-IDF + SGD\nB2: 句嵌入 + 逻辑回归\n输出 Top-3 Issue", "#DDEBF7", "#2F5597")
    box(ax, 0.49, 0.22, 0.19, 0.24, "检索", "BGE 查询嵌入\nQdrant Top-K\n相似历史投诉", "#E2EFDA", "#548235")
    box(ax, 0.73, 0.22, 0.23, 0.24, "本地大模型 RAG", "Ollama qwen2.5:7b\n结构化 JSON 建议\n理由 + 历史投诉引用", "#EDE7F6", "#5B3C88")
    arrow(ax, 0.20, 0.34, 0.25, 0.34)
    arrow(ax, 0.44, 0.34, 0.49, 0.34)
    arrow(ax, 0.68, 0.34, 0.73, 0.34)
    box(ax, 0.73, 0.035, 0.23, 0.11, "人工复核", "输出仅供辅助，禁止替代人工/法律判断", "#FFF2CC", "#BF9000")
    arrow(ax, 0.845, 0.22, 0.845, 0.145)
    ax.text(
        0.5, 0.565,
        "历史证据库 → BGE 嵌入 → Qdrant 索引；在线阶段：查询嵌入与 Top-K 相似案例",
        ha="center", va="center", fontsize=8.8, color="#548235", style="italic",
    )
    ax.text(0.5, 0.99, "项目总体技术路线", ha="center", va="top", fontsize=14, weight="bold")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig01_architecture.png", dpi=230, bbox_inches="tight")
    plt.close(fig)


def fig_data_volume() -> None:
    s = load(MET / "structured_profile.json")
    n = load(MET / "narratives_profile.json")
    years = sorted(int(y) for y in s["year_counts"])
    years = [y for y in years if y >= 2015]
    complaint = [s["year_counts"].get(str(y), 0) / 1e6 for y in years]
    narrative = [n["year_counts"].get(str(y), 0) / 1e6 for y in years]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.bar([str(y) for y in years], complaint, color="#4472C4", label="全部结构化投诉")
    ax.set_ylabel("全部投诉（百万条）", color="#2F5597")
    ax.tick_params(axis="y", labelcolor="#2F5597")
    ax.set_xlabel("接收年份")
    ax.grid(axis="y", alpha=0.25)
    ax2 = ax.twinx()
    ax2.plot([str(y) for y in years], narrative, color="#C55A11", marker="o", linewidth=2.0, label="有公开叙述")
    ax2.set_ylabel("有公开叙述（百万条）", color="#C55A11")
    ax2.tick_params(axis="y", labelcolor="#C55A11")
    lines, labels = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines + lines2, labels + labels2, loc="upper left", fontsize=9)
    ax.set_title("2015–2026 年投诉量与公开叙述量", fontsize=13, weight="bold")
    fig.text(
        0.01, -0.03,
        "注：2026 年结构化数据截至 12-29；叙述档案截至 08-11，且 CFPB 在 2026 年停止主动发布叙述，因此叙述数不可与往年直接比较。",
        fontsize=8, color="#555555",
    )
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig02_data_volume.png", dpi=230, bbox_inches="tight")
    plt.close(fig)


def fig_label_balance() -> None:
    d = load(MET / "narratives_split_summary.json")
    lm = load(MET / "label_mapping.json")
    labels = lm["labels"]
    train = np.array([d["train_label_counts"].get(x, 0) for x in labels], dtype=float)
    test = np.array([d["test_label_counts"].get(x, 0) for x in labels], dtype=float)
    train = train / train.sum() * 100
    test = test / test.sum() * 100
    order = np.argsort(train)
    y = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(10, 6.4))
    ax.barh(y - 0.19, train[order], height=0.38, color="#4472C4", label="训练期占比")
    ax.barh(y + 0.19, test[order], height=0.38, color="#ED7D31", label="测试期占比")
    ax.set_yticks(y)
    ax.set_yticklabels([LABEL_ZH[labels[i]] for i in order], fontsize=9)
    ax.set_xlabel("在已标注头部 15 类中的占比（%）")
    ax.grid(axis="x", alpha=0.25)
    ax.legend(loc="lower right", fontsize=9)
    ax.set_title("头部 15 类 Issue 的训练集与测试集分布", fontsize=13, weight="bold")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig03_label_balance.png", dpi=230, bbox_inches="tight")
    plt.close(fig)


def fig_model_comparison() -> None:
    d = load(MET / "classifier_metrics.json")
    names = ["B0 多数类", "B1 TF-IDF+SGD", "B2 句嵌入+LR"]
    keys = ["B0_majority", "B1_tfidf_sgd", "B2_embedding_logreg"]
    metrics = ["accuracy", "macro_f1", "weighted_f1", "top3_accuracy"]
    metric_labels = ["Accuracy", "Macro-F1", "Weighted-F1", "Top-3 Accuracy"]
    x = np.arange(len(metrics))
    width = 0.25
    fig, ax = plt.subplots(figsize=(10, 4.8))
    colors = ["#A6A6A6", "#4472C4", "#ED7D31"]
    for j, (name, key, color) in enumerate(zip(names, keys, colors)):
        vals = [d[key][m] if d[key].get(m) is not None else np.nan for m in metrics]
        bars = ax.bar(x + (j - 1) * width, vals, width, label=name, color=color)
        for bar, val in zip(bars, vals):
            if not np.isnan(val):
                ax.text(bar.get_x() + bar.get_width() / 2, val + 0.015, f"{val:.2f}", ha="center", fontsize=7.5)
    ax.set_xticks(x)
    ax.set_xticklabels(metric_labels)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("分数")
    ax.grid(axis="y", alpha=0.25)
    ax.legend(fontsize=8.5, loc="upper left", ncol=3)
    ax.set_title("监督基线的总体指标（测试集 90,261 条）", fontsize=13, weight="bold")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig04_model_comparison.png", dpi=230, bbox_inches="tight")
    plt.close(fig)


def fig_confusion_matrix() -> None:
    d = load(MET / "narratives_split_summary.json")
    lm = load(MET / "label_mapping.json")
    labels = lm["labels"]
    pred_path = ROOT / "artifacts" / "predictions" / "b1_test_predictions.csv"
    frame = pd.read_csv(pred_path)
    cm = pd.crosstab(frame["true_label"], frame["predicted_label"], normalize="index").reindex(
        index=labels, columns=labels, fill_value=0
    )
    fig, ax = plt.subplots(figsize=(8.0, 7.0))
    im = ax.imshow(cm.values, interpolation="nearest", cmap="Blues", vmin=0, vmax=1)
    for i in range(len(labels)):
        for j in range(len(labels)):
            value = cm.values[i, j]
            ax.text(j, i, f"{value:.2f}" if value >= 0.01 else "", ha="center", va="center", fontsize=5.2, color="black")
    ax.set_xticks(range(len(labels)))
    ax.set_yticks(range(len(labels)))
    ax.set_xticklabels([str(i) for i in range(len(labels))])
    ax.set_yticklabels([str(i) for i in range(len(labels))])
    ax.set_xlabel("预测类别编号")
    ax.set_ylabel("真实类别编号")
    ax.set_title("B1 在测试集上的归一化混淆矩阵", fontsize=12, weight="bold")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="按真实类别归一化的比例")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig05_confusion_matrix.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def fig_retrieval() -> None:
    r = load(MET / "retrieval_metrics.json")
    fig, ax = plt.subplots(figsize=(8.8, 4.4))
    ks = [1, 3, 5, 10]
    vals = [r["same_issue_rate_at"][str(k)] for k in ks]
    bars = ax.bar([f"@{k}" for k in ks], vals, color=["#70AD47", "#70AD47", "#70AD47", "#A9D18E"])
    for bar, val in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 0.02, f"{val:.1%}", ha="center", fontsize=9)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("同 Issue 命中率")
    ax.set_title(f"历史案例检索的同 Issue 命中率（n={r['n']}，MRR={r['mrr']:.3f}）", fontsize=12, weight="bold")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig06_retrieval.png", dpi=230, bbox_inches="tight")
    plt.close(fig)


def fig_rag_comparison() -> None:
    d = load(MET / "rag_metrics.json")
    r, n = d["rag"], d["no_rag"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    ax = axes[0]
    labels = ["Top-1 准确率", "Top-3 命中率", "JSON 合法率"]
    rv = [r["top1_accuracy_overall"], r["top3_hit_rate_overall"], r["json_valid_rate"]]
    nv = [n["top1_accuracy_overall"], n["top3_hit_rate_overall"], n["json_valid_rate"]]
    x = np.arange(len(labels))
    w = 0.36
    ax.bar(x - w / 2, nv, w, label="无检索 LLM", color="#A6A6A6")
    ax.bar(x + w / 2, rv, w, label="RAG LLM", color="#5B3C88")
    for i in range(len(labels)):
        ax.text(x[i] - w / 2, nv[i] + 0.02, f"{nv[i]:.1%}", ha="center", fontsize=8)
        ax.text(x[i] + w / 2, rv[i] + 0.02, f"{rv[i]:.1%}", ha="center", fontsize=8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=8.5)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("比例")
    ax.grid(axis="y", alpha=0.25)
    ax.legend(fontsize=8.5, loc="lower left")
    ax.set_title("分单指标：无检索 vs RAG", fontsize=11.5, weight="bold")
    ax = axes[1]
    labels2 = ["检索同 Issue@5", "引用 ID 有效", "引用与建议同标签"]
    vals2 = [
        r.get("retrieval_same_issue_at_k") or 0,
        r.get("citation_valid_id_rate") or 0,
        r.get("citation_matches_suggestion_share") or 0,
    ]
    bars = ax.bar(range(len(labels2)), vals2, color=["#70AD47", "#4472C4", "#ED7D31"])
    for bar, val in zip(bars, vals2):
        ax.text(bar.get_x() + bar.get_width() / 2, val + 0.02, f"{val:.1%}", ha="center", fontsize=9)
    ax.set_xticks(range(len(labels2)))
    ax.set_xticklabels(labels2, fontsize=8.5)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("比例")
    ax.grid(axis="y", alpha=0.25)
    ax.set_title("RAG 检索与引用核查", fontsize=11.5, weight="bold")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig07_rag_comparison.png", dpi=230, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    fig_architecture()
    fig_data_volume()
    fig_label_balance()
    if (MET / "classifier_metrics.json").exists():
        fig_model_comparison()
        fig_confusion_matrix()
    if (MET / "retrieval_metrics.json").exists():
        fig_retrieval()
    if (MET / "rag_metrics.json").exists():
        fig_rag_comparison()
    print(f"wrote figures to {FIG_DIR}")


if __name__ == "__main__":
    main()
