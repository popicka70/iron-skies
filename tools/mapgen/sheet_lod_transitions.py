#!/usr/bin/env python3
"""Assemble before/after screenshots into review sheets, at most 1,200 px."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

from review_lod_transitions import BANKS, SITES


def create_sheet(out, title, columns, rows, partial):
    width, height, header, label = 480, 270, 22, 16
    for _, sources in rows:
        for source in sources:
            if not partial and not source.is_file():
                raise FileNotFoundError(source)
    if not any(path.is_file() for _, sources in rows for path in sources):
        return
    sheet = Image.new("RGB", (width * len(columns), header + len(rows) * (height + label)),
                      (22, 25, 30))
    draw = ImageDraw.Draw(sheet)
    draw.text((8, 4), title, fill="white")
    for row, (caption, sources) in enumerate(rows):
        y = header + row * (height + label)
        for column, (version, source) in enumerate(zip(columns, sources)):
            x = column * width
            draw.text((x + 8, y), f"{caption} | {version}", fill="white")
            if source.is_file():
                with Image.open(source) as image:
                    sheet.paste(image.convert("RGB").resize((width, height),
                                                            Image.Resampling.LANCZOS),
                                (x, y + label))
            else:
                draw.text((x + 8, y + label + 24), "Not captured", fill="white")
    sheet.save(out, quality=87, optimize=True)
    print(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--mode", choices=("matrix", "banks", "ortho"), default="matrix")
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    columns = ("Before", "After")

    def row(label, filename):
        return (label, (args.before / f"{filename}.png", args.after / f"{filename}.png"))

    if args.mode == "banks":
        for river in BANKS:
            rows = [row(f"{alt} m MSL", f"{river}-{alt}") for alt in (300, 1000)]
            create_sheet(args.out / f"bank-{river}.jpg", river.title(), columns, rows,
                         args.partial)
    elif args.mode == "ortho":
        rows = [row(site.title(), f"{site}-2743-chase-270") for site in SITES]
        create_sheet(args.out / "autopilot-ortho-control.jpg",
                     "2,743 m MSL | chase | heading 270",
                     ("Final code / original tiles", "Final code / 30 m upgrade"), rows,
                     args.partial)
    else:
        for site in SITES:
            for alt in (1000, 2743, 4000):
                for camera in ("chase", "cockpit"):
                    rows = [row(f"Heading {heading:03}",
                                f"{site}-{alt}-{camera}-{heading:03}")
                            for heading in (0, 90, 180, 270)]
                    title = f"{site.title()} | {alt:,} m MSL | {camera}"
                    create_sheet(args.out / f"autopilot-{site}-{alt}-{camera}.jpg",
                                 title, columns, rows, args.partial)


if __name__ == "__main__":
    main()
