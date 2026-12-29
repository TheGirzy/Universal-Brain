import sys
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps


def squint(image, blur_fraction=0.006):
    gray = ImageOps.grayscale(image.convert("RGB"))
    radius = max(2, round(image.width * blur_fraction))
    return gray.filter(ImageFilter.GaussianBlur(radius)).convert("RGB")


def build_sheet(image):
    rgb = image.convert("RGB")
    sheet = Image.new("RGB", (rgb.width * 2, rgb.height))
    sheet.paste(rgb, (0, 0))
    sheet.paste(squint(rgb), (rgb.width, 0))
    return sheet


def main(paths):
    if not paths:
        print("usage: python Brain/skills/environment-art-review/squint_check.py <capture.png> [...]")
        return 2
    for path in map(Path, paths):
        out = path.with_name(f"{path.stem}_squint.png")
        with Image.open(path) as image:
            build_sheet(image).save(out)
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
