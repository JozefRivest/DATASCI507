import base64
import json
import os
from pathlib import Path

import pymupdf
from anthropic import Anthropic
from dotenv import load_dotenv
from PIL import Image

load_dotenv(os.path.expanduser("~/.env"))

api_key = os.getenv("ANTHROPIC_API_KEY")

client = Anthropic(
    api_key=api_key,
)

input_dir = Path("data/raw_bulletins/51")  # 51_<pref_code>_<district>.pdf
output_root = Path("data/crops")

prompt = """
This image is one page of a Japanese electoral bulletin (選挙公報).
Identify each candidate's block: the area containing one candidate's photo,
name, and campaign text. Ignore headers, footers, voting-day notices, and maps.

Give each box as normalized coordinates (0 to 1, as fractions of the image
width and height), with (0, 0) at the TOP-LEFT corner.
If the page has no candidates, return [].

Respond with JSON only, no other text, in this format:
[{"name": "大西雅人", "party": "社民党", "x0": 0.02, "y0": 0.29, "x1": 0.98, "y1": 0.52}]
"""


def split_pdf(pdf_path):
    district = pdf_path.stem  # e.g. 51_28_01 = election_prefcode_district

    out_dir = output_root / district
    out_dir.mkdir(parents=True, exist_ok=True)  # creates folder if missing
    for old in out_dir.glob("[0-9]*.png"):  # leftovers from an interrupted run
        old.unlink()
    records = []  # everything Claude returned, saved to boxes.json at the end

    # --- Step 1: PDF -> images (the only PyMuPDF part) ---
    # Two renders per page: a small JPEG for Claude (under the API's 5 MB limit)
    # and a 300 dpi PNG to crop from, so YomiToku gets enough resolution.
    # Claude's coordinates are normalized (0-1), so they fit both.
    doc = pymupdf.open(pdf_path)
    page_images = []
    for i, page in enumerate(doc, start=1):
        png_path = out_dir / f"page{i}.jpg"
        page.get_pixmap(dpi=150).save(png_path)
        hires_path = out_dir / f"page{i}_hires.png"
        page.get_pixmap(dpi=300).save(hires_path)
        page_images.append((png_path, hires_path))

    # --- Steps 2 and 3, once per page ---
    count = 0
    for page_no, (png_path, hires_path) in enumerate(page_images, start=1):

        # Step 2: send the PNG to Claude, get boxes back
        png_b64 = base64.standard_b64encode(png_path.read_bytes()).decode("utf-8")
        message = client.messages.create(
            model="claude-opus-5-5",
            max_tokens=8000,  # thinking counts toward this; too low cuts the JSON off
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": png_b64,
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
        )
        # The reply can start with a thinking block, so take the first TEXT block
        if message.stop_reason != "end_turn":  # e.g. "max_tokens" (cut off), "refusal"
            raise RuntimeError(f"page {page_no}: stop_reason={message.stop_reason}")
        reply = next(b.text for b in message.content if b.type == "text").strip()
        reply = reply.removeprefix("```json").removeprefix("```").removesuffix("```")
        boxes = json.loads(reply)  # tolerate a ```json ... ``` wrapper

        # Step 3: crop each box with Pillow, from the high-resolution render
        img = Image.open(hires_path)
        width, height = img.size

        for candidate in boxes:
            count += 1
            # keep the box inside the page (0-1) and the right way round
            clamp = lambda v: min(max(float(v), 0.0), 1.0)
            x0, x1 = sorted([clamp(candidate["x0"]), clamp(candidate["x1"])])
            y0, y1 = sorted([clamp(candidate["y0"]), clamp(candidate["y1"])])

            crop = img.crop((x0 * width, y0 * height, x1 * width, y1 * height))
            name = str(candidate["name"]).replace("/", "／").replace("_", "＿")
            party = str(candidate["party"]).replace("/", "／").replace("_", "＿")
            filename = f"{count:02d}_{district}_{name}_{party}.png"
            crop.save(out_dir / filename)
            print("saved", filename)

            records.append({
                "ballot_no": count, "page": page_no,
                "name": candidate["name"], "party": candidate["party"],
                "x0": x0, "y0": y0, "x1": x1, "y1": y1, "file": filename,
            })

        records.append({  # one row per page with the API usage, for the cost
            "page": page_no, "n_boxes": len(boxes),
            "input_tokens": message.usage.input_tokens,
            "output_tokens": message.usage.output_tokens,
        })
        hires_path.unlink()  # only needed for cropping; saves disk space

    # Written LAST: its existence means this district finished completely
    with open(out_dir / "boxes.json", "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    failed = []

    for pdf_path in sorted(input_dir.glob("*.pdf")):
        district = pdf_path.stem

        # Skip districts that finished, so reruns don't pay for API calls twice.
        # (boxes.json is only written once every page is done.)
        if (output_root / district / "boxes.json").exists():
            print("skip", district)
            continue

        print("---", district)
        try:
            split_pdf(pdf_path)
        except Exception as e:  # one bad file shouldn't stop the whole run
            print("FAILED", district, e)
            failed.append(district)

    print("failed:", failed)
