"""OCR accuracy: character error rate (CER) on a hand-transcribed sample.

How to use
1. Run once: it picks one candidate in each of the 8 districts of
   data/ocr_check/sample.txt and creates an empty text file for each one
   in data/ocr_eval/ (the image to read is data/ocr_check/<district>/).
2. Open the crop image, choose one passage (~150-300 characters, e.g. a full
   paragraph), and type it EXACTLY as printed into the matching .txt file.
   Line breaks and spaces don't matter (they are removed before comparing).
3. Run again: it prints the CER per sample and the mean, and saves
   data/ocr_eval/cer_results.csv.

CER = (insertions + deletions + substitutions) / characters typed.
Because you transcribe a passage and not the whole bulletin, the passage is
compared to the best-matching stretch of the OCR text (fuzzy substring match).
"""

import json
import random
import unicodedata
from pathlib import Path

import pandas as pd

CHECK_DIR = Path("data/ocr_check")
RESULTS = Path("data/results")
EVAL_DIR = Path("data/ocr_eval")
SEED = 507


def normalize(text):
    """Same form for both texts: NFKC (full/half width), no whitespace."""
    text = unicodedata.normalize("NFKC", text)
    return "".join(text.split())


def ocr_text(stem):
    """All text YomiToku found for one crop (paragraphs, figures, tables)."""
    district = "_".join(stem.split("_")[1:4])
    with open(RESULTS / district / f"{stem}.json", encoding="utf-8") as f:
        data = json.load(f)
    parts = [p["contents"] for p in data["paragraphs"]]
    parts += [p["contents"] for fig in data["figures"] for p in fig["paragraphs"]]
    parts += [c["contents"] for t in data["tables"] for c in t["cells"]]
    return "".join(p for p in parts if p)


def substring_edit_distance(truth, ocr):
    """Edit distance between `truth` and its best-matching substring of `ocr`.

    Standard Levenshtein table, except the match may start and end anywhere
    in `ocr` (first row is all zeros, answer is the minimum of the last row).
    """
    prev = [0] * (len(ocr) + 1)
    for i, t in enumerate(truth, start=1):
        cur = [i] + [0] * len(ocr)
        for j, o in enumerate(ocr, start=1):
            cur[j] = min(
                prev[j] + 1,  # character missing from OCR (deletion)
                cur[j - 1] + 1,  # extra character in OCR (insertion)
                prev[j - 1] + (t != o),  # match or wrong character (substitution)
            )
        prev = cur
    return min(prev)


def make_templates():
    districts = (CHECK_DIR / "sample.txt").read_text().split()
    rng = random.Random(SEED)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    for district in districts:
        crops = sorted((CHECK_DIR / district).glob("*_1_crop.png"))
        stem = rng.choice(crops).name.removesuffix("_1_crop.png")
        txt = EVAL_DIR / f"{stem}.txt"
        if not txt.exists():
            txt.write_text("", encoding="utf-8")
            print("transcribe:", CHECK_DIR / district / f"{stem}_1_crop.png")


def compute_cer():
    rows = []
    for txt in sorted(EVAL_DIR.glob("*.txt")):
        truth = normalize(txt.read_text(encoding="utf-8"))
        if not truth:
            print("still empty:", txt.name)
            continue
        errors = substring_edit_distance(truth, normalize(ocr_text(txt.stem)))
        rows.append({"file": txt.stem, "n_chars": len(truth),
                     "errors": errors, "cer": errors / len(truth)})

    if not rows:
        return
    res = pd.DataFrame(rows)
    res.to_csv(EVAL_DIR / "cer_results.csv", index=False, encoding="utf-8-sig")
    print(res.to_string(index=False))
    # Pooled CER weights each sample by its length; mean CER weights samples equally
    print(f"\nmean CER   {res['cer'].mean():.3f}")
    print(f"pooled CER {res['errors'].sum() / res['n_chars'].sum():.3f}"
          f"  ({res['n_chars'].sum()} characters, {len(res)} samples)")


if __name__ == "__main__":
    make_templates()
    compute_cer()
