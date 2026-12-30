"""Minimal local demo for the CFPB complaint triage assistant.

Run from the repository root:
    streamlit run app/streamlit_app.py

Qdrant and Ollama must be running. All complaint text stays on this machine.
"""

from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from complaint_triage.embeddings import Embedder  # noqa: E402
from complaint_triage.io_utils import read_json  # noqa: E402
from complaint_triage.ollama_client import OllamaClient, OllamaError  # noqa: E402
from complaint_triage.rag_core import run_rag_case  # noqa: E402
from complaint_triage.retrieval import QdrantRetriever  # noqa: E402
from complaint_triage.text import redact_for_display, truncate_chars  # noqa: E402

st.set_page_config(
    page_title="金融消费投诉智能分单辅助",
    page_icon="📝",
    layout="wide",
)


@st.cache_resource
def load_resources():
    label_map = read_json(ROOT / "artifacts" / "metrics" / "label_mapping.json")
    b1 = joblib.load(ROOT / "artifacts" / "models" / "b1_tfidf_sgd.joblib")
    embedder = Embedder(
        model_name="BAAI/bge-small-en-v1.5",
        cache_folder=ROOT / "models" / "hf",
    )
    retriever = QdrantRetriever()
    return label_map, b1, embedder, retriever


def supervised_predict(text: str, product: str, b1, labels: list[str]):
    query = f"product: {product} narrative: {text}"
    matrix = b1["vectorizer"].transform([query])
    model = b1["model"]
    proba = model.predict_proba(matrix)[0]
    order = np.argsort(proba)[::-1][:3]
    return [
        {"label": labels[int(i)], "probability": float(proba[i])}
        for i in order
        if i < len(labels)
    ]


def main() -> None:
    st.title("金融消费投诉智能分单辅助")
    st.caption(
        "PySpark 数据处理 · Qdrant 历史案例检索 · 本地 Ollama 大模型 RAG · "
        "所有文本在本机处理，结果仅供人工复核"
    )
    try:
        label_map, b1, embedder, retriever = load_resources()
        labels = label_map["labels"]
        llm = OllamaClient()
        llm.require_model()
    except Exception as exc:  # noqa: BLE001
        st.error(
            "本地依赖尚未就绪：请先启动 Qdrant 与 Ollama、下载模型，并完成 "
            "`artifacts/models` 构建。\n\n"
            f"错误：{exc}"
        )
        st.stop()

    with st.sidebar:
        st.header("使用说明")
        st.markdown(
            "1. 选择或输入一条投诉叙述。\n"
            "2. 确认消费者已选择的产品类别。\n"
            "3. 查看监督模型初判、相似历史案例与 RAG 建议。\n"
            "4. **所有建议都必须由人工复核**；系统不提供法律意见。"
        )
        st.divider()
        st.caption(f"模型：{llm.model}")
        st.caption("候选 Issue 标签来自训练期频次最高的 15 类。")
        st.caption("历史检索库只包含测试期之前的有标注案例。")

    sample_path = ROOT / "artifacts" / "eval" / "rag_sample.parquet"
    sample = pd.read_parquet(sample_path) if sample_path.exists() else None
    auto_demo = str(st.query_params.get("demo", "")) == "1" and sample is not None
    use_sample = st.checkbox(
        "使用本地测试样本（仅用于本地演示，不随仓库提交）",
        value=sample is not None,
        disabled=sample is None,
    )
    if use_sample and sample is not None:
        display = sample.reset_index(names="row")
        display["标签"] = display["label"]
        idx = st.selectbox(
            "选择测试样本",
            display.index,
            format_func=lambda i: f"#{display.loc[i, 'row']}  {display.loc[i, '标签']}",
        )
        narrative = st.text_area(
            "投诉叙述（已做基础脱敏展示）",
            value=redact_for_display(truncate_chars(str(display.loc[idx, "narrative"]), 5000)),
            height=260,
        )
        product = st.text_input("产品类别", value=str(display.loc[idx, "product"]))
        true_issue = str(display.loc[idx, "label"])
    else:
        narrative = st.text_area("投诉叙述", height=260, placeholder="粘贴脱敏后的英文投诉叙述")
        product = st.text_input(
            "产品类别",
            value="Credit reporting or other personal consumer reports",
        )
        true_issue = None

    k = st.slider("检索历史案例数 Top-K", 3, 8, 5)
    if st.button("运行分析", type="primary", disabled=not narrative.strip()) or auto_demo:
        with st.spinner("正在嵌入、检索并调用本地大模型……"):
            try:
                preds = supervised_predict(narrative, product, b1, labels)
                record = run_rag_case(
                    narrative=narrative,
                    product=product,
                    candidate_labels=labels,
                    retriever=retriever,
                    embedder=embedder,
                    llm=llm,
                    use_retrieval=True,
                    k=k,
                )
            except (OllamaError, Exception) as exc:  # noqa: BLE001
                st.error(f"运行失败：{exc}")
                st.stop()
        if true_issue:
            st.info(f"测试样本真实标签（仅用于演示对照）：{true_issue}")
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("监督模型初判 (Top-3)")
            for item in preds:
                st.progress(min(1.0, item["probability"]), text=f"{item['label']} — {item['probability']:.1%}")
            st.caption("模型：TF-IDF + SGD 线性分类器（B1）；该结果未使用历史案例检索。")
        with col2:
            st.subheader("本地大模型 RAG 建议")
            if record["valid_json"] and "parsed" in record:
                parsed = record["parsed"]
                st.metric("建议 Issue", parsed["suggested_issue"])
                st.write(f"**置信度：** {parsed['confidence']}")
                st.write(f"**需人工复核：** {'是' if parsed['needs_human_review'] else '否'}")
                st.write("**理由：**")
                st.write(parsed["rationale"])
                st.write("**引用历史投诉 ID：** " + (", ".join(parsed["evidence_case_ids"]) or "无"))
                if not record["citation_ids_valid"]:
                    st.warning("模型引用了未提供的投诉 ID，已标记为无效引用。")
                if record["meta"]:
                    st.caption(
                        f"耗时 {record['meta']['elapsed_seconds']:.1f} s；"
                        f"模型 {record['meta']['model']}"
                    )
            else:
                st.error(f"模型输出未能解析：{record.get('error')}")
        st.subheader(f"Qdrant 相似历史案例（Top-{k}）")
        for i, item in enumerate(record.get("retrieved", []), start=1):
            payload = item
            with st.expander(
                f"案例 {i} · {payload['issue']} · 相似度 {payload['score']:.3f} · ID {payload['complaint_id']}"
            ):
                st.write(f"**产品：** {payload.get('product', '')}")
                st.write(f"**日期：** {payload.get('date_received', '')}")
                st.write(f"**证据片段：** {payload.get('snippet', '')}")

    st.divider()
    st.caption(
        "免责声明：投诉是消费者单方陈述，数据库不是代表性抽样；"
        "模型建议可能出错，必须由受训人员复核。"
    )


if __name__ == "__main__":
    main()
