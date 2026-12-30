"""Train and evaluate supervised Issue-routing baselines on the time split."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    top_k_accuracy_score,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from complaint_triage.embeddings import Embedder  # noqa: E402
from complaint_triage.io_utils import read_json, write_json  # noqa: E402


def parquet_rows(path: Path) -> int:
    return sum(pq.ParquetFile(f).metadata.num_rows for f in sorted(path.glob("*.parquet")))


def sample_split(
    path: Path,
    max_rows: int,
    seed: int,
    columns: list[str],
) -> pd.DataFrame:
    total = parquet_rows(path)
    if total <= max_rows:
        return pd.concat(
            [pd.read_parquet(f, columns=columns) for f in sorted(path.glob("*.parquet"))],
            ignore_index=True,
        )
    fraction = max_rows / total
    rng = np.random.default_rng(seed)
    parts = []
    for file in sorted(path.glob("*.parquet")):
        pf = pq.ParquetFile(file)
        for batch in pf.iter_batches(batch_size=50_000, columns=columns):
            frame = batch.to_pandas()
            keep = rng.random(len(frame)) < fraction
            if keep.any():
                parts.append(frame.loc[keep])
    out = pd.concat(parts, ignore_index=True)
    if len(out) > max_rows:
        out = out.sample(n=max_rows, random_state=seed).reset_index(drop=True)
    return out


def load_full_split(path: Path, columns: list[str]) -> pd.DataFrame:
    return pd.concat(
        [pd.read_parquet(f, columns=columns) for f in sorted(path.glob("*.parquet"))],
        ignore_index=True,
    )


def metrics_for(
    y_true: np.ndarray,
    proba: np.ndarray | None,
    pred: np.ndarray,
    label_names: list[str],
    labels: np.ndarray,
) -> dict:
    out = {
        "accuracy": float(accuracy_score(y_true, pred)),
        "macro_f1": float(f1_score(y_true, pred, labels=labels, average="macro", zero_division=0)),
        "weighted_f1": float(
            f1_score(y_true, pred, labels=labels, average="weighted", zero_division=0)
        ),
    }
    if proba is not None:
        out["top3_accuracy"] = float(
            top_k_accuracy_score(y_true, proba, k=min(3, len(labels)), labels=labels)
        )
    else:
        out["top3_accuracy"] = None
    report = classification_report(
        y_true,
        pred,
        labels=labels,
        target_names=label_names,
        output_dict=True,
        zero_division=0,
    )
    out["per_class"] = {
        name: {
            "precision": float(report[name]["precision"]),
            "recall": float(report[name]["recall"]),
            "f1": float(report[name]["f1-score"]),
            "support": int(report[name]["support"]),
        }
        for name in label_names
    }
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data" / "processed" / "narratives")
    parser.add_argument("--artifacts-dir", type=Path, default=ROOT / "artifacts")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--train-sample", type=int, default=180_000)
    parser.add_argument("--test-limit", type=int, default=150_000)
    parser.add_argument("--tfidf-train-sample", type=int, default=180_000)
    parser.add_argument("--embedding-train-sample", type=int, default=100_000)
    parser.add_argument("--max-features", type=int, default=60_000)
    parser.add_argument("--embedding-model", default="BAAI/bge-small-en-v1.5")
    parser.add_argument("--skip-embeddings", action="store_true")
    parser.add_argument("--reuse-b2-embeddings", action="store_true")
    args = parser.parse_args()
    started = time.time()
    metrics_dir = args.artifacts_dir / "metrics"
    models_dir = args.artifacts_dir / "models"
    pred_dir = args.artifacts_dir / "predictions"
    for directory in (metrics_dir, models_dir, pred_dir):
        directory.mkdir(parents=True, exist_ok=True)
    label_map = read_json(metrics_dir / "label_mapping.json")
    label_names = label_map["labels"]
    label_to_id = label_map["label_to_id"]
    labels = np.arange(len(label_names), dtype=int)
    columns = ["complaint_id", "narrative", "product", "label", "issue", "word_count"]

    train = sample_split(args.data_dir / "train.parquet", args.tfidf_train_sample, args.seed, columns)
    test = sample_split(args.data_dir / "test.parquet", args.test_limit, args.seed + 1, columns)
    test = test.loc[test["label"].isin(label_to_id)].reset_index(drop=True)
    train = train.loc[train["label"].isin(label_to_id)].reset_index(drop=True)
    train["y"] = train["label"].map(label_to_id).astype(int)
    test["y"] = test["label"].map(label_to_id).astype(int)
    print(f"train rows={len(train):,}, test rows={len(test):,}, labels={len(label_names)}", flush=True)

    results: dict[str, dict] = {}
    # B0: majority class
    majority = int(train["y"].value_counts().idxmax())
    pred_b0 = np.full(len(test), majority, dtype=int)
    results["B0_majority"] = metrics_for(test["y"].to_numpy(), None, pred_b0, label_names, labels)
    results["B0_majority"]["majority_label"] = label_names[majority]
    print("B0 done", flush=True)

    text_train = (
        "product: "
        + train["product"].fillna("").astype(str)
        + " narrative: "
        + train["narrative"].fillna("").astype(str)
    )
    text_test = (
        "product: "
        + test["product"].fillna("").astype(str)
        + " narrative: "
        + test["narrative"].fillna("").astype(str)
    )

    # B1: TF-IDF + linear SGD (log-loss)
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import SGDClassifier

    t0 = time.time()
    vectorizer = TfidfVectorizer(
        max_features=args.max_features,
        ngram_range=(1, 2),
        min_df=3,
        max_df=0.5,
        sublinear_tf=True,
        strip_accents="unicode",
        dtype=np.float32,
    )
    x_train = vectorizer.fit_transform(text_train)
    print(f"TF-IDF fitted: shape={x_train.shape}, {time.time() - t0:.1f}s", flush=True)
    clf = SGDClassifier(
        loss="log_loss",
        alpha=1e-5,
        max_iter=20,
        tol=1e-3,
        class_weight="balanced",
        random_state=args.seed,
        n_jobs=-1,
    )
    t0 = time.time()
    clf.fit(x_train, train["y"].to_numpy())
    print(f"B1 fitted: {time.time() - t0:.1f}s", flush=True)
    x_test = vectorizer.transform(text_test)
    proba_b1 = clf.predict_proba(x_test)
    pred_b1 = clf.predict(x_test)
    results["B1_tfidf_sgd"] = metrics_for(test["y"].to_numpy(), proba_b1, pred_b1, label_names, labels)
    results["B1_tfidf_sgd"]["vectorizer_features"] = int(x_train.shape[1])
    results["B1_tfidf_sgd"]["train_rows"] = int(len(train))
    joblib.dump(
        {
            "vectorizer": vectorizer,
            "model": clf,
            "labels": label_names,
            "label_to_id": label_to_id,
        },
        models_dir / "b1_tfidf_sgd.joblib",
        compress=3,
    )
    pd.DataFrame(
        {
            "complaint_id": test["complaint_id"].astype(str),
            "product": test["product"].fillna("").astype(str),
            "true_label": test["label"].astype(str),
            "predicted_label": [label_names[i] for i in pred_b1],
            "confidence": proba_b1.max(axis=1),
        }
    ).to_csv(pred_dir / "b1_test_predictions.csv", index=False)
    print("B1 done", flush=True)

    if not args.skip_embeddings:
        # B2: local document embedding + logistic regression
        train_b2 = sample_split(
            args.data_dir / "train.parquet", args.embedding_train_sample, args.seed + 2, columns
        )
        train_b2 = train_b2.loc[train_b2["label"].isin(label_to_id)].reset_index(drop=True)
        train_b2["y"] = train_b2["label"].map(label_to_id).astype(int)
        embedder = None
        if not (
            args.reuse_b2_embeddings
            and (args.artifacts_dir / "b2_train_embeddings.npy").exists()
            and (args.artifacts_dir / "b2_test_embeddings.npy").exists()
        ):
            embedder = Embedder(
                model_name=args.embedding_model, cache_folder=ROOT / "models" / "hf"
            )
            print(f"B2 embedder device={embedder.device} dim={embedder.dimension}", flush=True)

        def b2_text(frame: pd.DataFrame) -> list[str]:
            return (
                "Product: "
                + frame["product"].fillna("").astype(str)
                + "\nNarrative: "
                + frame["narrative"].fillna("").astype(str)
            ).tolist()

        t0 = time.time()
        if args.reuse_b2_embeddings and (args.artifacts_dir / "b2_train_embeddings.npy").exists():
            emb_train = np.load(args.artifacts_dir / "b2_train_embeddings.npy")
            print(f"B2 train embeddings: reused {emb_train.shape}", flush=True)
        else:
            emb_train = embedder.encode(b2_text(train_b2), batch_size=256)
            np.save(args.artifacts_dir / "b2_train_embeddings.npy", emb_train)
            print(f"B2 train embeddings: {emb_train.shape}, {time.time() - t0:.1f}s", flush=True)
        t0 = time.time()
        if args.reuse_b2_embeddings and (args.artifacts_dir / "b2_test_embeddings.npy").exists():
            emb_test = np.load(args.artifacts_dir / "b2_test_embeddings.npy")
            print(f"B2 test embeddings: reused {emb_test.shape}", flush=True)
        else:
            emb_test = embedder.encode(b2_text(test), batch_size=256)
            np.save(args.artifacts_dir / "b2_test_embeddings.npy", emb_test)
            print(f"B2 test embeddings: {emb_test.shape}, {time.time() - t0:.1f}s", flush=True)
        if len(emb_train) != len(train_b2) or len(emb_test) != len(test):
            raise ValueError(
                f"Embedding row mismatch: train {len(emb_train)} vs {len(train_b2)}; "
                f"test {len(emb_test)} vs {len(test)}"
            )
        from sklearn.linear_model import LogisticRegression

        t0 = time.time()
        clf2 = LogisticRegression(
            C=4.0,
            max_iter=250,
            class_weight="balanced",
            random_state=args.seed,
        )
        clf2.fit(emb_train, train_b2["y"].to_numpy())
        print(f"B2 fitted: {time.time() - t0:.1f}s", flush=True)
        proba_b2 = clf2.predict_proba(emb_test)
        pred_b2 = clf2.predict(emb_test)
        results["B2_embedding_logreg"] = metrics_for(
            test["y"].to_numpy(), proba_b2, pred_b2, label_names, labels
        )
        results["B2_embedding_logreg"]["train_rows"] = int(len(train_b2))
        results["B2_embedding_logreg"]["embedding_model"] = args.embedding_model
        results["B2_embedding_logreg"]["embedding_dimension"] = int(emb_train.shape[1])
        joblib.dump(
            {
                "model": clf2,
                "labels": label_names,
                "label_to_id": label_to_id,
                "embedding_model": args.embedding_model,
            },
            models_dir / "b2_embedding_logreg.joblib",
            compress=3,
        )
        pd.DataFrame(
            {
                "complaint_id": test["complaint_id"].astype(str),
                "product": test["product"].fillna("").astype(str),
                "true_label": test["label"].astype(str),
                "predicted_label": [label_names[i] for i in pred_b2],
                "confidence": proba_b2.max(axis=1),
            }
        ).to_csv(pred_dir / "b2_test_predictions.csv", index=False)

    results["_meta"] = {
        "stage": "classifier_baselines",
        "seed": args.seed,
        "train_sample_requested": args.train_sample,
        "tfidf_train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "label_names": label_names,
        "elapsed_seconds": round(time.time() - started, 1),
    }
    metrics_path = metrics_dir / "classifier_metrics.json"
    write_json(metrics_path, results)
    for name, value in results.items():
        if name.startswith("_") or not isinstance(value, dict):
            continue
        print(
            f"{name}: accuracy={value['accuracy']:.4f} macro_f1={value['macro_f1']:.4f} "
            f"weighted_f1={value['weighted_f1']:.4f} top3={value['top3_accuracy']}",
            flush=True,
        )


if __name__ == "__main__":
    main()
