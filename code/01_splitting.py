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
    for png_path, hires_path in page_images:

        # Step 2: send the PNG to Claude, get boxes back
        png_b64 = base64.standard_b64encode(png_path.read_bytes()).decode("utf-8")
        message = client.messages.create(
            model="claude-opus-5-5",
            max_tokens=1024,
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
        reply = message.content[0].text.strip()
        reply = reply.removeprefix("```json").removeprefix("```").removesuffix("```")
        boxes = json.loads(reply)  # tolerate a ```json ... ``` wrapper

        # Step 3: crop each box with Pillow, from the high-resolution render
        img = Image.open(hires_path)
        width, height = img.size

        for candidate in boxes:
            count += 1
            left = candidate["x0"] * width
            top = candidate["y0"] * height
            right = candidate["x1"] * width
            bottom = candidate["y1"] * height

            crop = img.crop((left, top, right, bottom))
            name = str(candidate["name"]).replace("/", "／").replace("_", "＿")
            party = str(candidate["party"]).replace("/", "／").replace("_", "＿")
            filename = f"{count:02d}_{district}_{name}_{party}.png"
            crop.save(out_dir / filename)
            print("saved", filename)

        hires_path.unlink()  # only needed for cropping; saves disk space


if __name__ == "__main__":
    failed = []

    for pdf_path in sorted(input_dir.glob("*.pdf")):
        district = pdf_path.stem

        # Skip districts that already have crops, so reruns don't pay for API calls twice
        if any((output_root / district).glob("0*.png")):
            print("skip", district)
            continue

        print("---", district)
        try:
            split_pdf(pdf_path)
        except Exception as e:  # one bad file shouldn't stop the whole run
            print("FAILED", district, e)
            failed.append(district)

    print("failed:", failed)
