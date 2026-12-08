"""Expression experiment: can the camera tell "working" from "watching videos"?

    .venv/bin/pip install scikit-learn      (once)
    .venv/bin/python analysis/expression.py

Inputs (recorded with `python -m fmm.collect --save-faces`, labels typed live):
  data/private/faces/{work,video}/<unix>.png     64x64 grey face crops
  data/real/collect/camera_*.csv                 per-frame smiles + label

Two analyses:
  1. Smile rate (no training): share of frames with a detected smile, per label
     and per recording segment.
  2. Personal classifier: HOG features + logistic regression on face crops.
     Evaluated on recording segments the model never saw (neighbouring frames
     are near-identical, so a random split would leak). Compared with a
     brightness-only model to check it is not just learning the lighting.

Outputs: report/figures/fig7_expression.(png|pdf), report/figures/expression.json
"""
from __future__ import annotations

import csv
import glob
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
OUT = ROOT / "report" / "figures"
GAP_S = 60  # a pause longer than this starts a new recording segment
LABELS = ("work", "video")


def segments(times: np.ndarray, labels: np.ndarray) -> np.ndarray:
    """Segment id per sample: new segment on label change or a gap > GAP_S."""
    order = np.argsort(times)
    seg = np.zeros(len(times), int)
    s = 0
    for k in range(1, len(order)):
        i, j = order[k - 1], order[k]
        if labels[j] != labels[i] or times[j] - times[i] > GAP_S:
            s += 1
        seg[j] = s
    return seg


def folds(seg: np.ndarray, labels: np.ndarray):
    """Pair the k-th work segment with the k-th video segment; leave one pair out.
    With a single segment per label, split each segment into first/second half."""
    per = {lab: sorted(set(seg[labels == lab])) for lab in LABELS}
    n = min(len(per["work"]), len(per["video"]))
    group = np.full(len(seg), -1)
    if n >= 2:
        for lab in LABELS:
            for k, s in enumerate(per[lab][:n]):
                group[seg == s] = k
    else:
        for lab in LABELS:
            idx = np.where(labels == lab)[0]
            half = len(idx) // 2
            group[idx[:half]], group[idx[half:]] = 0, 1
    for g in sorted(set(group) - {-1}):
        test = group == g
        train = (group != g) & (group != -1)
        yield train, test


def load_faces():
    import cv2

    hog = cv2.HOGDescriptor((64, 64), (16, 16), (8, 8), (8, 8), 9)
    X, B, y, t = [], [], [], []
    for lab in LABELS:
        for p in sorted(glob.glob(str(ROOT / "data/private/faces" / lab / "*.png"))):
            img = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            X.append(hog.compute(img).ravel())
            B.append([img.mean(), img.std()])
            y.append(1 if lab == "video" else 0)
            t.append(float(Path(p).stem))
    return np.array(X), np.array(B), np.array(y), np.array(t)


def classify(X, B, y, t):
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import balanced_accuracy_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    labels = np.where(y == 1, "video", "work")
    seg = segments(t, labels)
    res = {"faces": "HOG + logistic regression", "brightness": "brightness only (control)"}
    scores = {k: [] for k in res}
    for train, test in folds(seg, labels):
        if len(set(y[train])) < 2 or len(set(y[test])) < 2:
            continue
        for key, feats in (("faces", X), ("brightness", B)):
            m = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=3000))
            m.fit(feats[train], y[train])
            scores[key].append(balanced_accuracy_score(y[test], m.predict(feats[test])))
    return {k: {"model": res[k], "fold_balanced_accuracy": [round(s, 3) for s in v],
                "mean": round(float(np.mean(v)), 3) if v else None} for k, v in scores.items()}, \
        int(len(set(seg)))


def smile_rates():
    rows = []
    for p in sorted(glob.glob(str(ROOT / "data/real/collect/camera_*.csv"))):
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("label") in LABELS and r.get("faces") not in (None, "", "0"):
                    rows.append((float(r["host_unix"]), r["label"], int(r["smiles"] or 0) > 0))
    if not rows:
        return None
    t = np.array([r[0] for r in rows])
    lab = np.array([r[1] for r in rows])
    sm = np.array([r[2] for r in rows])
    seg = segments(t, lab)
    per_seg = []
    for s in sorted(set(seg)):
        m = seg == s
        per_seg.append({"segment": int(s), "label": str(lab[m][0]), "frames": int(m.sum()),
                        "minutes": round(float(t[m].max() - t[m].min()) / 60, 1),
                        "smile_rate": round(float(sm[m].mean()), 3)})
    overall = {L: round(float(sm[lab == L].mean()), 3) for L in LABELS if (lab == L).any()}
    return {"overall_smile_rate": overall, "segments": per_seg}


def figure(smiles, clf):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    COL = {"work": "#257de0", "video": "#f47230"}
    INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
    plt.rcParams.update({"font.size": 7.5, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.labelcolor": INK2, "savefig.dpi": 300, "pdf.fonttype": 42})
    fig, (a, b) = plt.subplots(1, 2, figsize=(6.93, 1.9), gridspec_kw={"width_ratios": [1.4, 1]})
    if smiles:
        segs = smiles["segments"]
        x = np.arange(len(segs))
        a.bar(x, [s["smile_rate"] * 100 for s in segs], color=[COL[s["label"]] for s in segs],
              width=0.6, edgecolor="white", linewidth=1.5)
        a.set_xticks(x)
        a.set_xticklabels([f'{s["label"]}\n{s["minutes"]:.0f} min' for s in segs], fontsize=6.5)
        a.set_ylabel("frames with a smile (%)")
        a.yaxis.grid(True, color=GRID, lw=0.6)
        a.set_axisbelow(True)
        a.set_title("Smile rate per recording segment", fontsize=7.5, color=INK, loc="left")
    names = ["Face model", "Brightness\ncontrol", "Chance"]
    vals = [clf["faces"]["mean"] or 0, clf["brightness"]["mean"] or 0, 0.5]
    b.bar(range(3), [v * 100 for v in vals], color=["#257de0", "#9c9c9c", "#d9d9d9"], width=0.6)
    for i, v in enumerate(vals):
        b.text(i, v * 100 + 2, f"{v * 100:.0f}%", ha="center", fontsize=7, color=INK)
    b.set_xticks(range(3))
    b.set_xticklabels(names, fontsize=6.5)
    b.set_ylim(0, 110)
    b.set_ylabel("balanced accuracy (%)")
    b.yaxis.grid(True, color=GRID, lw=0.6)
    b.set_axisbelow(True)
    b.set_title("Work vs video on unseen segments", fontsize=7.5, color=INK, loc="left")
    fig.tight_layout()
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"fig7_expression.{ext}", bbox_inches="tight", facecolor="white")


def main() -> int:
    X, B, y, t = load_faces()
    counts = {"work": int((y == 0).sum()), "video": int((y == 1).sum())}
    print("face crops:", counts)
    if min(counts.values()) < 20:
        print("每类至少要 20 张人脸图（工作和看视频各录一段）", file=sys.stderr)
        return 1
    clf, n_seg = classify(X, B, y, t)
    smiles = smile_rates()
    result = {"crops": counts, "segments": n_seg, "classifier": clf, "smiles": smiles}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "expression.json").write_text(json.dumps(result, indent=2))
    figure(smiles, clf)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
