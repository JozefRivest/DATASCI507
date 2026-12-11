"""H1: are candidates' bulletins aligned with their party?

Idea (in the spirit of Catalinac 2018): turn each bulletin into a vector,
then ask whether candidates of the same party are closer to each other
than to candidates of other parties.

Steps
1. Embed every bulletin with a multilingual sentence-embedding model from
   Hugging Face (intfloat/multilingual-e5-base). The model reads at most
   512 tokens, so each bulletin is cut into chunks and the chunk vectors
   are averaged. A TF-IDF (character n-gram) version is computed as a
   robustness check that does not depend on a neural model.
2. Party centroid = average vector of the party's candidates. For each
   candidate: cosine similarity to their OWN party centroid (leaving
   themselves out) and to the closest OTHER party centroid.
   alignment = own - closest other  (> 0: closer to own party)
3. Party dispersion = 1 - mean similarity to own centroid (higher = less
   cohesive), with bootstrap 95% CIs.
4. Permutation test: shuffle party labels 1,000 times to see whether the
   within- minus between-party similarity gap could arise by chance.

Outputs
  data/clean_data/party_alignment.csv   one row per candidate
  paper/figures/h1_dispersion.pdf       dispersion by party (with 95% CIs)
  paper/figures/h1_alignment.pdf        own minus closest-other similarity
  printed tables (party summary, permutation test)
"""

import unicodedata
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import normalize

from party_labels import add_party_en

MODEL = "intfloat/multilingual-e5-base"
MIN_CANDIDATES = 5  # parties with fewer candidates are left out of the tests
CHUNK_CHARS = 400  # ~ well under 512 tokens for Japanese text
N_PERM = 1000
SEED = 507
CACHE = Path("data/clean_data/embeddings_e5.npy")  # embedding is the slow part
FIG_DISPERSION = Path("paper/figures/h1_dispersion.pdf")
FIG_ALIGNMENT = Path("paper/figures/h1_alignment.pdf")


def chunks(text, size=CHUNK_CHARS):
    """Cut a bulletin into pieces of <= size characters, at line breaks."""
    out, cur = [], ""
    for line in text.split("\n"):
        if cur and len(cur) + len(line) > size:
            out.append(cur)
            cur = ""
        cur += line[:size]  # a single very long line is truncated
    if cur:
        out.append(cur)
    return out or [""]


def embed_e5(texts):
    """One vector per bulletin: mean of its chunk embeddings (normalized)."""
    if CACHE.exists():
        return np.load(CACHE)
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(MODEL, device="cpu")
    pieces, owner = [], []
    for i, text in enumerate(texts):
        for c in chunks(text):
            pieces.append("passage: " + c)  # prefix the e5 models expect
            owner.append(i)
    vecs = model.encode(pieces, batch_size=32, normalize_embeddings=True,
                        show_progress_bar=True)
    owner = np.array(owner)
    out = np.vstack([vecs[owner == i].mean(axis=0) for i in range(len(texts))])
    out = normalize(out)
    np.save(CACHE, out)
    return out


def embed_tfidf(texts):
    """Bag of character 2-3-grams (no Japanese tokenizer needed)."""
    vec = TfidfVectorizer(analyzer="char", ngram_range=(2, 3), min_df=3,
                          sublinear_tf=True)
    return normalize(vec.fit_transform(texts)).toarray()


def alignment(X, labels):
    """Own-centroid (leave-one-out) and closest-other-centroid similarity."""
    parties = sorted(set(labels))
    sums = {p: X[labels == p].sum(axis=0) for p in parties}
    sizes = {p: (labels == p).sum() for p in parties}
    own, other = np.zeros(len(X)), np.zeros(len(X))
    for i, (x, p) in enumerate(zip(X, labels)):
        c_own = (sums[p] - x) / (sizes[p] - 1)  # centroid without candidate i
        own[i] = x @ c_own / np.linalg.norm(c_own)
        other[i] = max(x @ sums[q] / np.linalg.norm(sums[q])
                       for q in parties if q != p)
    return own, other


def within_minus_between(S, labels):
    same = labels[:, None] == labels[None, :]
    np.fill_diagonal(same, False)
    diff = labels[:, None] != labels[None, :]
    return S[same].mean() - S[diff].mean()


def permutation_test(X, labels, rng):
    S = X @ X.T  # cosine similarity (rows are normalized)
    observed = within_minus_between(S, labels)
    null = np.array([within_minus_between(S, rng.permutation(labels))
                     for _ in range(N_PERM)])
    p = (np.sum(null >= observed) + 1) / (N_PERM + 1)
    return observed, null, p


def bootstrap_ci(values, rng, n=2000):
    means = [rng.choice(values, len(values)).mean() for _ in range(n)]
    return np.percentile(means, [2.5, 97.5])


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    data = add_party_en(pd.read_csv("data/clean_data/candidates_proposal.csv"))
    data["text"] = data["text"].fillna("").map(
        lambda t: unicodedata.normalize("NFKC", t))

    # Keep parties with enough candidates (drops Unknown/Other/tiny parties)
    counts = data["party_en"].value_counts()
    keep = counts[(counts >= MIN_CANDIDATES)].index.difference(
        ["Unknown", "Other", "Independent"])
    data = data[data["party_en"].isin(keep)].reset_index(drop=True)
    labels = data["party_en"].to_numpy()
    print(f"{len(data)} candidates, {len(keep)} parties:", ", ".join(sorted(keep)))

    results = {}
    for name, X in [("e5", embed_e5(data["text"].tolist())),
                    ("tfidf", embed_tfidf(data["text"].tolist()))]:
        own, other = alignment(X, labels)
        data[f"own_sim_{name}"] = own
        data[f"other_sim_{name}"] = other
        data[f"alignment_{name}"] = own - other
        obs, null, p = permutation_test(X, labels, rng)
        results[name] = {
            "within-between gap": obs,
            "null mean": null.mean(),
            "null 95th pct": np.percentile(null, 95),
            "permutation p": p,
            "silhouette": silhouette_score(X, labels, metric="cosine"),
            "share closer to own party": (own > other).mean(),
        }

    print("\nH1 tests (both representations)")
    print(pd.DataFrame(results).round(4).to_string())

    # Per-party summary on the main (e5) measure
    rows = []
    for p, g in data.groupby("party_en"):
        disp = 1 - g["own_sim_e5"].to_numpy()
        lo, hi = bootstrap_ci(disp, rng)
        rows.append({"party": p, "n": len(g), "dispersion": disp.mean(),
                     "ci_low": lo, "ci_high": hi,
                     "share_closer_to_own": (g["alignment_e5"] > 0).mean(),
                     "dispersion_tfidf": (1 - g["own_sim_tfidf"]).mean()})
    summary = pd.DataFrame(rows).sort_values("dispersion")
    print("\nParty dispersion (1 - similarity to own centroid; e5)")
    print(summary.round(3).to_string(index=False))

    out = data.drop(columns=["text"])
    out.to_csv("data/clean_data/party_alignment.csv", index=False,
               encoding="utf-8-sig")

    # Two figures, same party order (most to least cohesive)
    order = summary["party"].tolist()
    FIG_DISPERSION.parent.mkdir(parents=True, exist_ok=True)

    # 1. Dispersion by party, with bootstrap 95% CIs
    fig, ax = plt.subplots(figsize=(3.5, 3))
    ax.errorbar(summary["dispersion"], range(len(summary)),
                xerr=[summary["dispersion"] - summary["ci_low"],
                      summary["ci_high"] - summary["dispersion"]],
                fmt="o", color="black", capsize=2)
    ax.set_yticks(range(len(order)), order)
    ax.invert_yaxis()  # most cohesive party on top
    ax.set_xlabel("Dispersion from party centroid")
    fig.tight_layout()
    fig.savefig(FIG_DISPERSION)
    print("\nsaved", FIG_DISPERSION)

    # 2. Alignment: own-party minus closest-other-party similarity
    fig, ax = plt.subplots(figsize=(3.5, 3))
    sns.boxplot(data=data, x="alignment_e5", y="party_en", order=order,
                ax=ax, color="lightgray", fliersize=2)
    ax.axvline(0, color="black", linestyle="--", linewidth=0.8)
    ax.set_xlabel("Own minus closest other party")
    ax.set_ylabel("")
    fig.tight_layout()
    fig.savefig(FIG_ALIGNMENT)
    print("saved", FIG_ALIGNMENT)
