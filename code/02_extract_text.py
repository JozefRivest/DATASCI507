import random
import shutil
from pathlib import Path

import cv2
from yomitoku import DocumentAnalyzer
from yomitoku.data.functions import load_image

CROPS = Path("data/crops")
CHECK_DIR = Path("data/ocr_check")  # visual OCR check for a random sample
N_CHECK = 8  # number of random districts (bulletins) to check by eye
SEED = 507  # fixed seed -> the same sample every run (reproducible)


class Parser:
    def __init__(self, output):
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.analyzer = DocumentAnalyzer(
            configs={}, visualize=False, device="cpu"
        )  # loaded once
        self.vis_analyzer = None  # second model with drawings, loaded only if needed

    def get_text(self, file, visualize=False):
        img = load_image(file)  # one image, no loop

        if visualize:
            if self.vis_analyzer is None:
                self.vis_analyzer = DocumentAnalyzer(
                    configs={}, visualize=True, device="cpu"
                )
            results, ocr_vis, layout_vis = self.vis_analyzer(img)
        else:
            results, _, _ = self.analyzer(img)

        stem = Path(file).stem  # e.g. 01_51_23_10_若山しんじ_自民党
        district = Path(file).parent.name  # crop's folder, e.g. 51_23_10

        out_dir = self.output / district
        out_dir.mkdir(parents=True, exist_ok=True)  # creates folder if missing
        results.to_json(str(out_dir / f"{stem}.json"))

        if visualize:
            check = CHECK_DIR / district
            check.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, check / f"{stem}_1_crop.png")  # the original crop
            cv2.imwrite(str(check / f"{stem}_2_ocr.jpg"), ocr_vis)  # text read, drawn on it
            cv2.imwrite(str(check / f"{stem}_3_layout.jpg"), layout_vis)  # reading order
        return results


def pick_check_districts():
    """Choose N_CHECK random districts once and remember them in sample.txt."""
    sample_file = CHECK_DIR / "sample.txt"
    if sample_file.exists():
        return set(sample_file.read_text().split())
    districts = sorted(d.name for d in CROPS.iterdir() if d.is_dir())
    sample = random.Random(SEED).sample(districts, min(N_CHECK, len(districts)))
    CHECK_DIR.mkdir(parents=True, exist_ok=True)
    sample_file.write_text("\n".join(sorted(sample)) + "\n")
    return set(sample)


if __name__ == "__main__":
    p = Parser(output="data/results")
    check_districts = pick_check_districts()
    print("visual check for:", sorted(check_districts))
    failed = []

    for png in sorted(
        CROPS.rglob("[0-9]*.png")
    ):  # every district subfolder; crops only, skips page*.png
        district = png.parent.name
        visualize = district in check_districts

        # Skip crops already OCR'd, so reruns pick up where they left off
        done = (p.output / district / f"{png.stem}.json").exists()
        if visualize:  # ...unless its check images are still missing
            done = done and (CHECK_DIR / district / f"{png.stem}_2_ocr.jpg").exists()
        if done:
            print("skip", png.name)
            continue

        try:
            p.get_text(png, visualize=visualize)
            print("done", png.name, "(+ check images)" if visualize else "")
        except Exception as e:  # one bad crop shouldn't stop the whole run
            print("FAILED", png.name, e)
            failed.append(png.name)

    print("failed:", failed)


# if __name__ == "__main__":
#     PATH_IMGE = "data/cleaned_bulletins/test/01_大西雅人_社民党.pdf"
#     analyzer = DocumentAnalyzer(configs={}, visualize=True, device="cpu")
#     imgs = load_pdf(PATH_IMGE)
#
#     for i, img in enumerate(imgs):
#         results, ocr_vis, layout_vis = analyzer(img)
#
#         results.to_html(f"output/output_{i}.html", img=img)
#         results.to_json(f"data/results/output_{i}.json")
#         results.to_csv(f"data/results/output_{i}.csv")
#
#         cv2.imwrite(f"output/output_ocr_{i}.jpg", ocr_vis)
#         cv2.imwrite(f"output/output_ocr_{i}.jpg", layout_vis)
