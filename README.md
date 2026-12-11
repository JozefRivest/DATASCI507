# DATASCI507: Japanese election bulletins (選挙公報), 2026

An original dataset of the campaign bulletins of all candidates in the 289
single-member districts of Japan's 51st House of Representatives election
(8 February 2026): 1,114 candidates, one row per candidate with the full
OCR'd text. The paper is in `paper/paper.qmd` (rendered PDF in `_output/paper`).

## Pipeline

Run every script from the repository root, in this order.

| Step | Script | Input | Output |
|---|---|---|---|
| 0 | `code/00_scrapper.py` | prefectural electoral commission websites | `data/raw_bulletins/` (one PDF per district) |
| 1 | `code/01_splitting.py` | `data/raw_bulletins/51/*.pdf` | `data/crops/<district>/`: one PNG per candidate + `boxes.json` |
| 2 | `code/02_extract_text.py` | `data/crops/` | `data/results/<district>/*.json` (OCR) + `data/ocr_check/` (visual check of 8 random districts) |
| 3 | `code/03_make_dataset.py` | `data/results/` | `data/clean_data/candidates_proposal.csv` |
| 4 | `code/04_ocr_accuracy.py` | hand transcriptions in `data/ocr_eval/*.txt` | character error rate (CER) |
| 5 | `code/05_party_alignment.py` | the dataset | H1 tests, `paper/figures/h1_dispersion.pdf`, `h1_alignment.pdf` |
| – | `code/99_exploration.py` | the dataset | descriptive figures |

- **Step 0** only found bulletins for 17 prefectures; many commissions delete
  them after the election. The rest were downloaded by hand from
  [go2senkyo](https://go2senkyo.com) and renamed `51_<pref code>_<district>.pdf`.
- **Step 1** sends each page (150 dpi) to the Claude API (`claude-opus-5-5`),
  which returns one bounding box, name and party per candidate; the crop is cut
  from a 300 dpi render with Pillow. Cost for all 289 districts: about $30.
  `boxes.json` stores every box, so the crops can be rebuilt without new API calls.
- **Step 2** runs [YomiToku](https://github.com/kotaro-kinoshita/yomitoku)
  (Japanese OCR and layout models hosted on Hugging Face) on CPU: about
  6–14 hours for all crops.
- **Step 3** keeps text from paragraphs, figures and tables, in reading order,
  and the mean OCR confidence (`mean_rec_score`).
- Steps 1 and 2 skip finished work, so an interrupted run can simply be restarted.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Step 1 needs an Anthropic API key in `~/.env`:

```
ANTHROPIC_API_KEY=...
```

Long runs (steps 1–2) can be kept from suspending the laptop with:

```bash
systemd-inhibit --what=sleep:handle-lid-switch --why="DATASCI507 pipeline" \
  bash -c 'python -u code/01_splitting.py | tee splitting.log &&
           python -u code/02_extract_text.py | tee ocr.log'
```

## Data notes

- Crop images (`data/crops/**/*.png`, `*.jpg`) and `data/ocr_check/` are not in
  git (about 2.8 GB); rebuild them with steps 1–2.
- Party labels come from what Claude read on each bulletin. 12 bulletins print
  no party; their party is filled in by hand in
  `data/clean_data/party_lookup.csv` (column `confirmed_party_en`).
- `party_labels.py` holds the Japanese → English party mapping used by the
  analysis scripts.
