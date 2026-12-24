"""Score a trained student (neural/distil/README.md, part 2).

1. Cosine to the teacher on the test and holdout splits (mean, 1st percentile, minimum).
2. The label check: the label check's 685 wrong meaning answers labelled by practice-sink's
   labels.py (its rules and thresholds, loaded from the file itself) twice: with the terrain
   pipeline's vector for each typed answer (the reference, what the sink serves) and with the
   student's. Item vectors are always the terrain file's stored ones. "As served" keeps
   labels.py's shortcut (a typed answer that is itself a stored string uses the stored vector);
   "forced" sends every typed answer through the model. Every disagreement is listed with both
   cosines, and the answers whose asked-item cosine sits within 0.005 of a threshold are counted.
3. Size on disk and CPU speed, one string per call.

Run with neural/.venv/bin/python (torch and onnxruntime):

    neural/.venv/bin/python neural/distil/eval.py dist/distil/runs/bge-small/epoch-5
"""

import argparse
import importlib.util
import json
import sqlite3
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import torch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(REPO))
from student import Embedder, Student, load_embedder, load_tokenizer  # noqa: E402

CONFIG = "qwen3-embedding-0.6b-instruct"
BAND = 0.005


def ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def load_labels(path):
    spec = importlib.util.spec_from_file_location("sink_labels", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def answers(sink):
    rows = ro(sink).execute(
        "SELECT attempt_id, subject_id, text FROM trial_wrong WHERE link = 'meaning' "
        "UNION SELECT attempt_id, subject_id, text FROM wrong_answer WHERE axis = 'meaning' "
        "ORDER BY attempt_id").fetchall()
    seen, out = set(), []
    for a, s, t in rows:
        if a not in seen:
            seen.add(a)
            out.append((a, s, t))
    return out


def is_frozen(student_dir):
    return json.loads((Path(student_dir) / "student.json").read_text()).get("kind") == "frozen"


def frozen_split_cosines(student_dir, data, rows, vectors):
    """A frozen student's test and holdout cosines from its precomputed features."""
    from safetensors.numpy import load_file
    meta = json.loads((Path(student_dir) / "student.json").read_text())
    feats = np.load(data / "frozen" / meta["configuration"] / "features.f16.npy")
    index = np.load(data / "frozen" / meta["configuration"] / "index.npy")
    w = load_file(str(Path(student_dir) / "projection.safetensors"))
    out = {}
    for split in ("test", "holdout"):
        sel = np.array([k for k, i in enumerate(index) if rows[i]["split"] == split])
        s = feats[sel].astype(np.float32) @ w["weight"].T + w["bias"]
        s /= np.linalg.norm(s, axis=1, keepdims=True)
        t = vectors[index[sel]].astype(np.float32)
        t /= np.linalg.norm(t, axis=1, keepdims=True)
        cos = (s * t).sum(1)
        by_source = {}
        for src in sorted({rows[index[k]]["source"] for k in sel}):
            c = cos[[rows[index[k]]["source"] == src for k in sel]]
            by_source[src] = {"n": int(len(c)), "mean": round(float(c.mean()), 5),
                              "p1": round(float(np.percentile(c, 1)), 5)}
        out[split] = {"n": int(len(cos)), "mean": float(cos.mean()),
                      "p1": float(np.percentile(cos, 1)), "min": float(cos.min()),
                      "by_source": by_source}
    return out


@torch.no_grad()
def split_cosines(student_dir, data, device):
    rows = [json.loads(line) for line in (data / "strings.jsonl").read_text().splitlines()]
    vectors = np.load(data / "vectors.f16.npy", mmap_mode="r")
    if is_frozen(student_dir):
        return frozen_split_cosines(student_dir, data, rows, vectors)
    model = Student.load(student_dir, device)
    tok = load_tokenizer(student_dir)
    # As in training and in Embedder: the prompt first, 32 tokens of the string on top of it.
    limit = 32 + (len(tok.encode(model.prefix).ids) if model.prefix else 0)
    out = {}
    for split in ("test", "holdout"):
        idx = [i for i, r in enumerate(rows) if r["split"] == split]
        cos = []
        for k in range(0, len(idx), 512):
            b = idx[k:k + 512]
            enc = [e.ids if len(e.ids) <= limit else e.ids[:limit - 1] + [e.ids[-1]]
                   for e in tok.encode_batch([model.prefix + rows[i]["text"] for i in b])]
            n = max(len(e) for e in enc)
            x = torch.zeros((len(b), n), dtype=torch.long)
            m = torch.zeros((len(b), n), dtype=torch.long)
            for j, e in enumerate(enc):
                x[j, :len(e)] = torch.tensor(e)
                m[j, :len(e)] = 1
            s = model(x.to(device), m.to(device)).float().cpu().numpy()
            t = vectors[b].astype(np.float32)
            t /= np.linalg.norm(t, axis=1, keepdims=True)
            cos.extend((s * t).sum(1).tolist())
        cos = np.array(cos)
        by_source = {}
        for src in sorted({rows[i]["source"] for i in idx}):
            c = cos[[rows[i]["source"] == src for i in idx]]
            by_source[src] = {"n": int(len(c)), "mean": round(float(c.mean()), 5),
                              "p1": round(float(np.percentile(c, 1)), 5)}
        out[split] = {"n": int(len(cos)), "mean": float(cos.mean()),
                      "p1": float(np.percentile(cos, 1)), "min": float(cos.min()),
                      "by_source": by_source}
    return out


class Fixed:
    def __init__(self, vectors):
        self.v = vectors
        self.calls = 0

    def embed(self, text):
        self.calls += 1
        return self.v[text]


class NoShortcut(dict):
    def get(self, key, default=None):
        return default


def label_check(L, terrain, typed_ref, typed_student, ans, learnt):
    def key(lab):
        return None if lab is None else (lab["text"], lab["class"], lab.get("subject"))

    def own_and_other(vec, subject):
        asked = terrain.meanings.get(subject) or []
        own = max((float(vec @ terrain.vectors[n]), m) for m, n in asked) if asked else (None, None)
        c = terrain.matrix @ vec
        i = int(np.argmax(c))
        return own, (float(c[i]), terrain.texts[i])

    ref, stu = Fixed(typed_ref), Fixed(typed_student)
    results = {}
    original = terrain.vectors
    for mode in ("as_served", "forced"):
        if mode == "forced":
            terrain.vectors = NoShortcut(original)
        agree, diffs, through, band_ref, band_stu = 0, [], 0, 0, 0
        # Agreement inside and outside the unsure band. The phone can only see its own cosine,
        # so "by student" is the split it could act on (defer to the sink inside the band).
        split = {by: {"inside": [0, 0], "outside": [0, 0]} for by in ("student", "reference")}
        for attempt, subject, typed in ans:
            before = ref.calls
            a = L.label(terrain, ref, subject, typed, learnt)
            b = L.label(terrain, stu, subject, typed, learnt)
            text = L.normalize_meaning(typed)
            used = ref.calls > before
            in_ref = in_stu = False
            if used:
                through += 1
                (ro_, _), _ = own_and_other(typed_ref[text], subject)
                (so_, _), _ = own_and_other(typed_student[text], subject)
                in_ref = any(abs(ro_ - th) < BAND for th in (L.NEAR, L.FAR))
                in_stu = any(abs(so_ - th) < BAND for th in (L.NEAR, L.FAR))
                band_ref += in_ref
                band_stu += in_stu
            same = key(a) == key(b)
            for by, inside in (("student", in_stu), ("reference", in_ref)):
                cell = split[by]["inside" if inside else "outside"]
                cell[0] += same
                cell[1] += 1
            if same:
                agree += 1
                continue
            (ro_, rm), (rn, rt) = own_and_other(typed_ref[text], subject)
            (so_, sm), (sn, st) = own_and_other(typed_student[text], subject)
            diffs.append({"in_band_student": in_stu, "in_band_reference": in_ref,
                          "subject": subject, "characters": terrain.characters.get(subject),
                          "typed": text, "reference": a and a["text"],
                          "student": b and b["text"], "asked_meaning": rm,
                          "asked_cos_reference": round(ro_, 4), "asked_cos_student": round(so_, 4),
                          "nearest_reference": [rt, round(rn, 4)],
                          "nearest_student": [st, round(sn, 4)],
                          "student_vs_reference": round(float(typed_ref[text] @ typed_student[text]), 4)})
        terrain.vectors = original
        results[mode] = {"answers": len(ans), "through_model": through, "agree": agree,
                         "agreement": agree / len(ans),
                         "asked_cosine_in_band": {"reference": band_ref, "student": band_stu},
                         "agreement_by_band": {by: {k: {"agree": v[0], "answers": v[1]}
                                                    for k, v in d.items()}
                                               for by, d in split.items()},
                         "differences": diffs}
    return results


def cpu_speed(student_dir, texts, threads):
    torch.set_num_threads(threads)
    e = load_embedder(student_dir, "cpu", threads=threads)
    for t in texts[:20]:
        e.embed(t)
    times = []
    for t in texts:
        s = time.perf_counter()
        e.embed(t)
        times.append(time.perf_counter() - s)
    return {"threads": threads, "median_ms": round(statistics.median(times) * 1e3, 2),
            "p95_ms": round(float(np.percentile(times, 95)) * 1e3, 2)}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("student")
    p.add_argument("--data", default=str(REPO / "dist/distil"))
    p.add_argument("--terrain", default=str(REPO / "dist/terrain-v1-d4fadf3eea74.sqlite"))
    p.add_argument("--sink", default=str(REPO.parent / "practice-sink/data/sink-20261120T044313Z.sqlite"))
    p.add_argument("--labels", default=str(REPO.parent / "practice-sink/embedder/labels.py"))
    p.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    a = p.parse_args(argv)
    student, data = Path(a.student), Path(a.data)

    report = {"student": str(student.relative_to(REPO)) if student.is_relative_to(REPO) else str(student)}
    report["splits"] = split_cosines(student, data, torch.device(a.device))

    L = load_labels(a.labels)
    terrain = L.Terrain(a.terrain)
    ans = answers(a.sink)
    learnt = {s for (s,) in ro(a.sink).execute("SELECT subject_id FROM learnt_ref")}
    typed = sorted({L.normalize_meaning(t) for _, _, t in ans})
    typed = [t for t in typed if len(t) >= 2]

    # The reference: the terrain's own pipeline (ONNX on the CPU), cached across students.
    cache = data / "eval-reference.npz"
    if cache.exists() and list(np.load(cache, allow_pickle=True)["texts"]) == typed:
        ref_vecs = np.load(cache, allow_pickle=True)["vectors"]
    else:
        from neural.embedder import Embedder as Terrain
        emb = Terrain(CONFIG)
        ref_vecs = np.stack([emb.embed(t) for t in typed])
        np.savez(cache, texts=np.array(typed, dtype=object), vectors=ref_vecs)
    typed_ref = dict(zip(typed, ref_vecs))
    stu = load_embedder(student, "cpu")
    typed_student = {t: stu.embed(t) for t in typed}
    sc = np.array([typed_ref[t] @ typed_student[t] for t in typed])
    report["typed_answers_vs_reference"] = {"distinct": len(typed), "mean": float(sc.mean()),
                                            "p1": float(np.percentile(sc, 1)), "min": float(sc.min())}
    report["labels"] = {"version": L.VERSION, "near": L.NEAR, "far": L.FAR, "other": L.OTHER,
                        **label_check(L, terrain, typed_ref, typed_student, ans, learnt)}

    rows = [json.loads(line) for line in (data / "strings.jsonl").read_text().splitlines()]
    rng = np.random.default_rng(7)
    sample = [rows[i]["text"] for i in rng.choice(len(rows), 300, replace=False)]
    report["cpu_speed"] = [cpu_speed(student, sample, n) for n in (1, 4)]
    if is_frozen(student):
        meta = json.loads((student / "student.json").read_text())
        size = meta["base_float32_bytes"] + (student / "projection.safetensors").stat().st_size
        report["size"] = {"float32_bytes": size, "float16_estimate_bytes": size // 2,
                          "base": meta["configuration"], "note": "base model's ONNX files + projection"}
    else:
        size = (student / "model.safetensors").stat().st_size
        report["size"] = {"safetensors_float32_bytes": size, "float16_estimate_bytes": size // 2,
                          "parameters": sum(v.numel() for v in Student.load(student).parameters())}
    out = student / "eval.json"
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    s = report["splits"]
    print(json.dumps({"test": {k: s["test"][k] for k in ("mean", "p1", "min")},
                      "holdout": {k: s["holdout"][k] for k in ("mean", "p1", "min")},
                      "typed": report["typed_answers_vs_reference"],
                      "labels": {m: {k: report["labels"][m][k] for k in
                                     ("agree", "answers", "through_model", "asked_cosine_in_band",
                                      "agreement_by_band")}
                                 for m in ("as_served", "forced")},
                      "cpu_speed": report["cpu_speed"], "size": report["size"]}, indent=1))
    for m in ("as_served", "forced"):
        print(m, "differences:")
        for d in report["labels"][m]["differences"]:
            print("  ", json.dumps(d, ensure_ascii=False))


if __name__ == "__main__":
    main()
