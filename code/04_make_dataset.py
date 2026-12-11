import json
from pathlib import Path

import pandas as pd


def dataset_maker(path, output):

    RESULTS = Path(path)  # set the path to iterate over files

    files = sorted(RESULTS.rglob("*.json"))  # Get the candidates json files
    len(files)  # To be removed, check that the previous lines got the correct files

    rows = []  # one row per piece of text, in YomiToku's reading order
    quality = []  # one row per candidate: OCR confidence
    for path in files:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        # YomiToku puts text in three places that share one reading order:
        # plain paragraphs, paragraphs inside figures, and table cells.
        for p in data["paragraphs"]:
            rows.append({"file": path.stem, "order": p["order"], "sub": 0,
                         "source": "paragraph", "role": p["role"],
                         "contents": p["contents"]})
        for fig in data["figures"]:
            for i, p in enumerate(sorted(fig["paragraphs"], key=lambda q: q["order"] or 0)):
                rows.append({"file": path.stem, "order": fig["order"], "sub": i,
                             "source": "figure", "role": p["role"],
                             "contents": p["contents"]})
        for tab in data["tables"]:
            cells = sorted(tab["cells"], key=lambda c: (c["row"], c["col"]))
            for i, c in enumerate(cells):
                rows.append({"file": path.stem, "order": tab["order"], "sub": i,
                             "source": "table", "role": None,
                             "contents": c["contents"]})

        scores = [w["rec_score"] for w in data["words"]]
        quality.append({"file": path.stem, "n_words": len(scores),
                        "mean_rec_score": sum(scores) / len(scores) if scores else None})

    paras = pd.DataFrame(rows)
    quality = pd.DataFrame(quality)
    paras["order"] = paras["order"].fillna(0)

    # Clean the text
    paras["contents"].isna().sum()  # how many empty paragraphs?
    paras = paras.dropna(subset=["contents"])
    # TODO: NFKC-normalize, and decide whether to remove "\n" inside paragraphs
    # paras["contents"] = paras["contents"].str.normalize("NFKC")

    # How much text came from figures / tables (would be lost reading paragraphs only)
    length = paras["contents"].str.len()
    paras["len_figure"] = length.where(paras["source"] == "figure", 0)
    paras["len_table"] = length.where(paras["source"] == "table", 0)

    # Collapse to one row per candidate, in reading order
    text = (
        paras.sort_values(["file", "order", "sub"])
        .groupby("file", as_index=False)
        .agg(text=("contents", "\n".join), n_paragraphs=("contents", "size"),
             n_chars_figure=("len_figure", "sum"), n_chars_table=("len_table", "sum"))
    )

    # Start from ALL candidates, so one whose OCR found nothing still gets a row
    cands = quality.merge(text, on="file", how="left")
    cands["text"] = cands["text"].fillna("")
    cands[["n_paragraphs", "n_chars_figure", "n_chars_table"]] = (
        cands[["n_paragraphs", "n_chars_figure", "n_chars_table"]].fillna(0).astype(int)
    )

    # Transform the metadata from the file name into variables
    # e.g. 01_51_23_10_若山しんじ_自民党 -> ballot_no, election, pref_code, district, ...
    cols = ["ballot_no", "election", "pref_code", "district", "candidate", "party"]
    cands[cols] = cands["file"].str.split("_", n=5, expand=True)
    for c in ["ballot_no", "election", "pref_code", "district"]:
        cands[c] = cands[c].astype(int)
    cands = cands.sort_values(["election", "pref_code", "district", "ballot_no"])
    cands = cands[["file"] + cols + ["text", "n_paragraphs", "n_chars_figure",
                                      "n_chars_table", "n_words", "mean_rec_score"]]
    cands = cands.reset_index(drop=True)
    cands["n_chars"] = cands["text"].str.len()
    print(cands.groupby(["pref_code", "district"]).size().describe())  # candidates per district
    print((cands["n_chars"] == 0).sum(), "candidates with no OCR text")
    print(len(cands), "candidates")
    print(cands.loc[0, "text"])  # read this next to the crop

    Path("data/clean_data").mkdir(parents=True, exist_ok=True)
    output_path = f"data/clean_data/{output}.csv"
    cands.to_csv(output_path, index=False, encoding="utf-8-sig")
    return cands


if __name__ == "__main__":
    dataset_maker(path="data/results", output="candidates_proposal")
