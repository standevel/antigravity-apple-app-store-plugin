#!/usr/bin/env python3
"""Batch-convert raw screenshots into exact Apple App Store Connect RGB PNG dimensions using macOS `sips`.

Supported presets:
  - iphone_6_9: 1320 x 2868 px (mandatory iPhone display size; scales to smaller iPhones)
  - ipad_13:    2064 x 2752 px (mandatory iPad display size when iPad is supported)
"""

import argparse
import glob
import os
import subprocess
import sys

PRESETS = {
    "iphone_6_9": (1320, 2868),
    "ipad_13": (2064, 2752),
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Resize/pad screenshots to exact Apple App Store dimensions.")
    parser.add_argument("--input-dir", required=True, help="Directory containing raw PNG/JPG screenshots")
    parser.add_argument("--output-dir", required=True, help="Output directory for App Store PNGs")
    parser.add_argument("--preset", choices=sorted(PRESETS.keys()), required=True)
    parser.add_argument("--pad-color", default="1F4B3F", help="Hex RGB pad color (no #) if aspect ratio differs")
    args = parser.parse_args()

    width, height = PRESETS[args.preset]
    os.makedirs(args.output_dir, exist_ok=True)
    files = sorted(
        p for ext in ("*.png", "*.jpg", "*.jpeg") for p in glob.glob(os.path.join(args.input_dir, ext))
    )
    if not files:
        print(f"No images found in {args.input_dir}", file=sys.stderr)
        return 2

    for idx, src in enumerate(files, start=1):
        stem = os.path.splitext(os.path.basename(src))[0]
        dst = os.path.join(args.output_dir, f"{idx:02d}_{stem}.png")
        subprocess.run(
            ["sips", "-s", "format", "png", "--resampleWidth", str(width), src, "--out", dst],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            ["sips", "-p", str(height), str(width), "--padColor", args.pad_color.lstrip("#"), dst],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        print(f"Formatted {os.path.basename(dst)} -> {width}x{height} PNG")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
