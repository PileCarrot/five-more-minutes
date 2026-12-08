"""Camera experiment: can the camera tell "working" from "watching videos"?

    .venv/bin/pip install scikit-learn      (once)
    .venv/bin/python analysis/expression.py

Inputs (recorded with `python -m fmm.collect --save-faces`, labels typed live):
  data/private/faces/{work,video}/<unix>.png     64x64 grey face crops
  data/real/collect/camera_*.csv                 per-frame smiles + label

Three analyses:
  1. Smile rate (no training): share of frames with a detected smile, per label
     and per recording segment.
  2. Behaviour model: per-minute features from the camera log only - presence,
     distance (face width), distance variation, head movement, smile rate.
  3. Face-image model: HOG features + logistic regression on face crops.
     Evaluated on recording segments the model never saw (neighbouring frames
     are near-identical, so a random split would leak). Compared with a
     brightness-only model to check it is not just learning the lighting.

Outputs: report/figures/fig7_camera_experiment.(png|pdf), report/figures/camera_experiment.json
"""
from __future__ import annotations

import csv
import glob
import json
import sys
from pathlib import Path

import numpy as np

WINDOW_S = 60
FEATURES = ["presence", "face_width", "face_width_sd", "head_motion", "smile_rate"]
FEATURE_LABEL = {"presence": "In front of camera (%)", "face_width": "Face width (px)\n= closeness",
                 "face_width_sd": "Distance change\n(sd of face width, px)",
                 "head_motion": "Head movement\n(% of face width / s)", "smile_rate": "Frames with smile (%)"}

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


def camera_rows():
    rows = []
    for p in sorted(glob.glob(str(ROOT / "data/real/collect/camera_*.csv"))):
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("label") in LABELS and "face_x" in r:
                    rows.append(r)
    return rows


def window_features(rows):
    """One row per (label segment, 60 s window): behaviour features + brightness."""
    if not rows:
        return None
    t = np.array([float(r["host_unix"]) for r in rows])
    lab = np.array([r["label"] for r in rows])
    order = np.argsort(t)
    rows = [rows[i] for i in order]
    t, lab = t[order], lab[order]
    seg = segments(t, lab)
    out = []
    for s in sorted(set(seg)):
        idx = np.where(seg == s)[0]
        start = t[idx[0]]
        win = ((t[idx] - start) // WINDOW_S).astype(int)
        for w in sorted(set(win)):
            ii = idx[win == w]
            if len(ii) < 5:
                continue
            face = np.array([rows[i]["faces"] not in ("", "0") for i in ii])
            fw = np.array([float(rows[i]["face_w_px"] or 0) for i in ii])
            fx = np.array([float(rows[i]["face_x"]) if rows[i]["face_x"] else np.nan for i in ii])
            fy = np.array([float(rows[i]["face_y"]) if rows[i]["face_y"] else np.nan for i in ii])
            tt = t[ii]
            fwid = float(rows[ii[0]]["frame_w_px"] or 1)
            # head movement: centre displacement between consecutive face frames, in face widths per second
            mv = []
            for a, b in zip(range(len(ii) - 1), range(1, len(ii))):
                if face[a] and face[b] and tt[b] > tt[a]:
                    d = np.hypot(fx[b] - fx[a], fy[b] - fy[a]) * fwid / max((fw[a] + fw[b]) / 2, 1)
                    mv.append(d / (tt[b] - tt[a]))
            out.append({
                "segment": int(s), "label": str(lab[ii[0]]), "y": int(lab[ii[0]] == "video"),
                "presence": float(face.mean()) * 100,
                "face_width": float(fw[face].mean()) if face.any() else 0.0,
                "face_width_sd": float(fw[face].std()) if face.sum() > 1 else 0.0,
                "head_motion": float(np.median(mv)) * 100 if mv else 0.0,
                "smile_rate": float(np.mean([int(rows[i]["smiles"] or 0) > 0 for i in ii if
                                              rows[i]["faces"] not in ("", "0")] or [0])) * 100,
                "brightness": float(np.mean([float(rows[i]["brightness"]) for i in ii])),
            })
    return out


def behaviour_model(win):
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import balanced_accuracy_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    seg = np.array([w["segment"] for w in win])
    labels = np.array([w["label"] for w in win])
    y = np.array([w["y"] for w in win])
    Xb = np.array([[w[f] for f in FEATURES] for w in win])
    Xc = np.array([[w["brightness"]] for w in win])
    scores = {"behaviour": [], "brightness": []}
    coefs = []
    for train, test in folds(seg, labels):
        if len(set(y[train])) < 2 or len(set(y[test])) < 2:
            continue
        for key, X in (("behaviour", Xb), ("brightness", Xc)):
            m = make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=3000))
            m.fit(X[train], y[train])
            scores[key].append(balanced_accuracy_score(y[test], m.predict(X[test])))
            if key == "behaviour":
                coefs.append(m[-1].coef_[0])
    weight = dict(zip(FEATURES, np.round(np.mean(coefs, axis=0), 2).tolist())) if coefs else {}
    means = {L: {f: round(float(np.mean([w[f] for w in win if w["label"] == L])), 2) for f in FEATURES}
             for L in LABELS if any(w["label"] == L for w in win)}
    return {k: {"fold_balanced_accuracy": [round(v, 3) for v in vs],
                "mean": round(float(np.mean(vs)), 3) if vs else None} for k, vs in scores.items()}, weight, means


def smile_rates():
    rows = []  # noqa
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


def figure(win, acc):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    COL = {"work": "#257de0", "video": "#f47230"}
    INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
    plt.rcParams.update({"font.size": 7, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.labelcolor": INK2, "savefig.dpi": 300, "pdf.fonttype": 42})
    fig, axes = plt.subplots(1, len(FEATURES) + 1, figsize=(6.93, 1.9),
                             gridspec_kw={"width_ratios": [1] * len(FEATURES) + [1.9]})
    rng = np.random.default_rng(0)
    for ax, f in zip(axes, FEATURES):
        for k, L in enumerate(LABELS):
            v = np.array([w[f] for w in win if w["label"] == L])
            if not len(v):
                continue
            ax.scatter(k + rng.uniform(-0.18, 0.18, len(v)), v, s=8, color=COL[L], alpha=0.55, lw=0)
            ax.plot([k - 0.28, k + 0.28], [np.median(v)] * 2, color=INK, lw=1.2)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(LABELS)
        ax.set_xlim(-0.6, 1.6)
        ax.set_title(FEATURE_LABEL[f], fontsize=6.5, color=INK, loc="left")
        ax.yaxis.grid(True, color=GRID, lw=0.6)
        ax.set_axisbelow(True)
    b = axes[-1]
    names = ["Behaviour", "Face\nimage", "Bright-\nness", "Chance"]
    vals = [acc.get("behaviour"), acc.get("faces"), acc.get("brightness"), 0.5]
    for i, v in enumerate(vals):
        if v is None:
            continue
        b.bar(i, v * 100, color=["#257de0", "#6a4ce2", "#9c9c9c", "#d9d9d9"][i], width=0.65)
        b.text(i, v * 100 + 2, f"{v * 100:.0f}%", ha="center", fontsize=6.5, color=INK)
    b.set_xticks(range(4))
    b.set_xticklabels(names, fontsize=6)
    b.set_ylim(0, 112)
    b.set_title("Balanced accuracy,\nunseen segments", fontsize=6.5, color=INK, loc="left")
    b.yaxis.grid(True, color=GRID, lw=0.6)
    b.set_axisbelow(True)
    fig.tight_layout(w_pad=0.6)
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"fig7_camera_experiment.{ext}", bbox_inches="tight", facecolor="white")


def main() -> int:
    result = {}
    acc = {}
    win = window_features(camera_rows())
    if win and len({w["label"] for w in win}) == 2:
        beh, weights, means = behaviour_model(win)
        result["windows"] = {L: sum(w["label"] == L for w in win) for L in LABELS}
        result["behaviour_model"] = beh
        result["feature_weights_toward_video"] = weights
        result["feature_means"] = means
        acc["behaviour"] = beh["behaviour"]["mean"]
        acc["brightness"] = beh["brightness"]["mean"]
    X, B, y, t = load_faces()
    counts = {"work": int((y == 0).sum()), "video": int((y == 1).sum())}
    result["crops"] = counts
    if min(counts.values()) >= 20:
        clf, n_seg = classify(X, B, y, t)
        result["face_image_model"] = clf
        acc["faces"] = clf["faces"]["mean"]
    result["smiles"] = smile_rates()
    if not acc:
        print("还没有足够的标注数据：工作和看视频各录一段（--save-faces，输入 w / v）", file=sys.stderr)
        print(json.dumps(result, indent=2))
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "camera_experiment.json").write_text(json.dumps(result, indent=2))
    figure(win or [], acc)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
