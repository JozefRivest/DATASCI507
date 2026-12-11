# Party alignment (H1): steps and results

Script: `code/05_party_alignment.py` (party labels from `code/party_labels.py`).
Question: are candidates' bulletins closer to their own party's bulletins
than to other parties'?

## 1. Sample

- Start from `data/clean_data/candidates_proposal.csv` (1,114 candidates).
- Map Japanese party labels to English (`party_labels.py`).
- Keep parties with at least 5 candidates; drop `Independent`, `Other` and
  `Unknown` (they are not parties, so they have no party "centre").
- Result: **1,061 candidates in 11 parties** (LDP, Chudo, Sanseito, Communist,
  Kokumin, Ishin, Reiwa, Genzei, Shaminto, Hoshuto, Team Mirai).
- Text is NFKC-normalized (full-width/half-width characters unified).

## 2. Turning each bulletin into a vector (two ways)

**Main measure: sentence embeddings.** Model `intfloat/multilingual-e5-base`
from Hugging Face (multilingual, handles Japanese), run with
`sentence-transformers` on CPU.

- The model reads at most 512 tokens, but a bulletin is ~1,000 characters.
  Each bulletin is therefore cut into chunks of ≤ 400 characters at line breaks.
- Each chunk gets the `"passage: "` prefix the e5 models expect, is embedded,
  and the chunk vectors are averaged into one vector per candidate
  (then normalized to length 1).
- Vectors are cached in `data/clean_data/embeddings_e5.npy`; delete the file
  to recompute.

**Robustness check: TF-IDF.** Bag of character 2–3-grams
(`TfidfVectorizer(analyzer="char")`). Character n-grams avoid needing a
Japanese word tokenizer. This measures shared *wording*, while the embeddings
measure shared *meaning*.

## 3. Measures (per candidate)

With normalized vectors, similarity = cosine similarity.

- **Own-party similarity:** similarity to the centroid (mean vector) of the
  candidate's party, computed *without* that candidate (leave-one-out), so a
  candidate is not compared with themselves.
- **Closest-other similarity:** highest similarity to any other party's centroid.
- **Alignment** = own − closest other. Positive means closer to their own party
  than to any other party.
- **Party dispersion** = 1 − mean own-party similarity (higher = less cohesive),
  in the spirit of Catalinac (2018). 95% CIs from 2,000 bootstrap resamples
  of the party's candidates.

## 4. Tests

- **Within − between gap:** mean similarity between pairs of candidates of the
  same party minus mean similarity between pairs of different parties.
- **Permutation test:** shuffle the party labels 1,000 times and recompute the
  gap. If party membership did not matter, the observed gap would look like
  the shuffled ones. p = (number of shuffled gaps ≥ observed + 1) / 1,001.
- **Silhouette score** (cosine): overall clustering by party, from −1 to 1.

## 5. Results

| | e5 embeddings | TF-IDF |
|---|---|---|
| Within − between gap | 0.0116 | 0.1285 |
| Largest gap among 1,000 shuffles (95th pct) | 0.0006 | 0.0021 |
| Permutation p | 0.001 (smallest possible) | 0.001 |
| Silhouette | 0.041 | 0.142 |
| Share of candidates closer to own party | 91.8% | 97.4% |

| Party | n | Dispersion (e5) | 95% CI | Closer to own party |
|---|---|---|---|---|
| Sanseito | 182 | 0.011 | 0.010–0.011 | 99.5% |
| Team Mirai | 5 | 0.019 | 0.011–0.031 | 80.0% |
| Hoshuto | 6 | 0.019 | 0.016–0.024 | 100% |
| Communist | 158 | 0.024 | 0.023–0.026 | 97.5% |
| Chudo | 199 | 0.034 | 0.033–0.036 | 87.4% |
| LDP | 286 | 0.034 | 0.033–0.036 | 94.4% |
| Kokumin | 101 | 0.035 | 0.032–0.038 | 87.1% |
| Ishin | 85 | 0.037 | 0.034–0.039 | 84.7% |
| Reiwa | 18 | 0.045 | 0.041–0.048 | 83.3% |
| Genzei | 13 | 0.047 | 0.038–0.058 | 69.2% |
| Shaminto | 8 | 0.051 | 0.044–0.058 | 12.5% |

## 6. Reading the numbers (and their limits)

- Party membership clearly structures the content of bulletins: the observed
  gap is about 20 (e5) to 60 (TF-IDF) times the largest gaps produced by
  chance, under both representations.
- The silhouette scores are low: parties are distinct *on average*, but their
  bulletins overlap a lot (all candidates talk about prices, wages, etc.).
- The e5 similarities are compressed (all bulletins are fairly similar to
  each other in that space), so compare dispersion values across parties
  (ranks), not as absolute levels.
- Sanseito and Communist are the most uniform: they likely use a shared
  template text. The LDP and Chudo sit in the middle. Small parties
  (Shaminto, Genzei, Reiwa) are the most spread out, and Shaminto candidates
  are mostly closer to another party than to their own.
- Party sizes differ a lot. Small parties have wide CIs, and their centroids
  rest on few bulletins.
- The test is cross-sectional (2026 only). It shows alignment, not a change
  over time (H3).

## Outputs

- `data/clean_data/party_alignment.csv`: one row per candidate, with
  `own_sim_*`, `other_sim_*`, `alignment_*` for e5 and TF-IDF.
- `paper/figures/h1_dispersion.pdf`: dispersion by party with 95% CIs.
- `paper/figures/h1_alignment.pdf`: distribution of alignment by party.

## Reproduce

```bash
venv/bin/python code/05_party_alignment.py
```

The first run downloads the model (~1 GB) and embeds all bulletins on CPU.
Later runs reuse the cached embeddings.
