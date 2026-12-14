"""Load IslamicEval 2026 data into flat citation records."""
import csv, json
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

def load_labelled(split):
    """dev/train: jsonl with spans+labels -> list of citations."""
    out = []
    for line in open(RAW / f"{split}_set/{split}.jsonl", encoding="utf-8"):
        r = json.loads(line)
        txt = r["generated_answer"]
        for a in r["annotations"]:
            segs = {}
            for s in a["segments"]:
                segs[s["type"]] = {"text": txt[s["span_start"]:s["span_end"]], "label": s.get("label")}
            out.append({"rid": r["id"], "aid": str(a["annotation_id"]), "kind": a["label"],
                        "question": r["question"], "segs": segs})
    return out

def load_test():
    """test: tsv with spans, no labels."""
    cites = {}
    with open(RAW / "test_set/test_task_2.tsv", encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            k = (row["Response_ID"], row["Annotation_ID"])
            c = cites.setdefault(k, {"rid": k[0], "aid": k[1], "segs": {}})
            c["segs"][row["Segment_Type"]] = {"text": row["Span"], "label": None}
    for c in cites.values():
        c["kind"] = "Ayah" if "Ayah" in c["segs"] else "Hadith"
    return list(cites.values())
