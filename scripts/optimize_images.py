"""Turn the source visuals (large PNG/JPEG from an image generator) into web-sized WebP files.

    uv run python scripts/optimize_images.py <folder with the originals>

The originals are not committed: only the optimised files in site_src/img/ are. Each output
comes in two widths (name.webp and name-sm.webp) for srcset.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

from agent.config import ROOT

OUT = ROOT / "site_src" / "img"
# output name -> (original file name, crop box or None, large width)
PRODUCT, WIDE = 1000, 1800
SOURCES = {
    "alta-black": ("9153d8f9-image.png", None, PRODUCT),
    "alta-black-profile": ("203490d7-image.png", (0, 0, 895, 370), PRODUCT),
    "alta-black-top": ("203490d7-image.png", (0, 377, 895, 743), PRODUCT),
    "alta-black-detail": ("203490d7-image.png", (0, 749, 895, 1120), PRODUCT),
    "alta-cognac": ("4a992add-Gemini_Generated_Image_n34afon34afon34a__1_.jpeg", None, PRODUCT),
    "corsa-white": ("5bf7204b-Gemini_Generated_Image_d48k2ed48k2ed48k.jpeg", None, PRODUCT),
    "brera-bordeaux": ("1c1b1d59-Gemini_Generated_Image_d48k2ed48k2ed48k__2_.jpeg", None, PRODUCT),
    "lido-sand": ("fa805883-Gemini_Generated_Image_d48k2ed48k2ed48k__1_.jpeg", None, PRODUCT),
    "vela-black": ("6ce1b234-Gemini_Generated_Image_n34afon34afon34a.jpeg", None, PRODUCT),
    "hero": ("ad24f4a9-Gemini_Generated_Image_cbfjm6cbfjm6cbfj.jpeg", None, WIDE),
    "collection": ("cc4de89f-Gemini_Generated_Image_ka9pphka9pphka9p.jpeg", None, WIDE),
    "paris-boutique": ("a31fac2b-Gemini_Generated_Image_7qnz2q7qnz2q7qnz.jpeg", None, WIDE),
    "milan-warehouse": ("d316d0a9-Gemini_Generated_Image_cb74gwcb74gwcb74.jpeg", None, WIDE),
    "parcel-delivered": ("6ad24960-Gemini_Generated_Image_qsz2sgqsz2sgqsz2.jpeg", None, PRODUCT),
    "return-box": ("2a381b79-Gemini_Generated_Image_jz1ch5jz1ch5jz1c.jpeg", None, PRODUCT),
}


def save(im: Image.Image, width: int, dest: Path) -> None:
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    im.save(dest, "WEBP", quality=78, method=6)


def main() -> None:
    src = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (file, box, width) in SOURCES.items():
        im = Image.open(src / file).convert("RGB")
        if box:
            im = im.crop(box)
        save(im, width, OUT / f"{name}.webp")
        save(im, width // 2, OUT / f"{name}-sm.webp")
    total = sum(f.stat().st_size for f in OUT.glob("*.webp"))
    print(f"{len(SOURCES) * 2} files, {total / 1024:.0f} KB in {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
