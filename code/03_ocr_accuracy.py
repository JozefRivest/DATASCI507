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

Second reference (no typing needed): some PDFs are "born digital" and carry
the printed text as a text layer. For those candidates, the text layer inside
their crop box (from boxes.json) is used as the reference, line by line.
Lines from broken font encodings (garbled characters) are dropped.
Results: data/ocr_eval/cer_text_layer.csv
"""

import json
import random
import unicodedata
from pathlib import Path

import pandas as pd
import pymupdf

CHECK_DIR = Path("data/ocr_check")
RESULTS = Path("data/results")
EVAL_DIR = Path("data/ocr_eval")
CROPS = Path("data/crops")
PDFS = Path("data/raw_bulletins/51")
MIN_LINE = 8  # shorter text-layer lines (page numbers, labels) are skipped
MIN_CHARS = 150  # candidates with less text-layer text are skipped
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


def is_japanese_text(line):
    """False for garbled lines from PDFs whose fonts map to wrong characters."""
    ok = sum(
        ch.isascii()
        or "\u3000" <= ch <= "\u30ff"  # punctuation, hiragana, katakana
        or "\u4e00" <= ch <= "\u9fff"  # kanji
        or "\uff00" <= ch <= "\uffef"  # full-width forms
        for ch in line
    )
    return ok / len(line) >= 0.9


def text_layer_cer():
    rows = []
    for boxes in sorted(CROPS.glob("*/boxes.json")):
        district = boxes.parent.name
        doc = pymupdf.open(PDFS / f"{district}.pdf")
        for r in json.loads(boxes.read_text(encoding="utf-8")):
            if "ballot_no" not in r:  # per-page token rows
                continue
            page = doc[r["page"] - 1]
            w, h = page.rect.width, page.rect.height
            clip = pymupdf.Rect(r["x0"] * w, r["y0"] * h, r["x1"] * w, r["y1"] * h)
            lines = [normalize(line) for line in page.get_text(clip=clip).split("\n")]
            # drop short and garbled lines; dict.fromkeys removes duplicates
            # (outlined text is often stored twice) and keeps the order
            lines = list(dict.fromkeys(
                line for line in lines if len(line) >= MIN_LINE and is_japanese_text(line)
            ))
            n_chars = sum(len(line) for line in lines)
            if n_chars < MIN_CHARS:
                continue
            stem = r["file"].removesuffix(".png")
            ocr = normalize(ocr_text(stem))
            errors = sum(substring_edit_distance(line, ocr) for line in lines)
            rows.append({"file": stem, "n_lines": len(lines), "n_chars": n_chars,
                         "errors": errors, "cer": errors / n_chars})

    res = pd.DataFrame(rows)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    res.to_csv(EVAL_DIR / "cer_text_layer.csv", index=False, encoding="utf-8-sig")
    print("\n--- Reference: PDF text layer ---")
    print(res.round(3).to_string(index=False))
    print(f"\nmean CER   {res['cer'].mean():.3f}   median {res['cer'].median():.3f}")
    print(f"pooled CER {res['errors'].sum() / res['n_chars'].sum():.3f}"
          f"  ({res['n_chars'].sum()} characters, {len(res)} candidates,"
          f" {res['file'].str.split('_').str[1:4].str.join('_').nunique()} districts)")


if __name__ == "__main__":
    make_templates()
    compute_cer()
    text_layer_cer()
