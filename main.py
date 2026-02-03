#!/usr/bin/env python3
import sys
import argparse
from pathlib import Path
import fitz  # PyMuPDF


MIN_RECT_WIDTH = 20     # ignore tiny black shapes
MIN_RECT_HEIGHT = 5
BLACK_THRESHOLD = 0.15


def is_black_rect(drawing):
    """Return True if drawing looks like a redaction rectangle."""
    fill = drawing.get("fill")
    rect = drawing.get("rect")

    if not fill or not rect:
        return False

    # Check color (RGB near black)
    if len(fill) < 3:
        return False

    r, g, b = fill[:3]
    if not (r < BLACK_THRESHOLD and g < BLACK_THRESHOLD and b < BLACK_THRESHOLD):
        return False

    # Check size (avoid logos / UI shapes)
    if rect.width < MIN_RECT_WIDTH or rect.height < MIN_RECT_HEIGHT:
        return False

    return True


def check_improper_redaction(pdf_path):
    """Detect text that exists underneath black rectangles."""
    try:
        doc = fitz.open(pdf_path)

        findings = []
        full_text = []

        for page_index, page in enumerate(doc):
            page_num = page_index + 1

            text_dict = page.get_text("dict")
            drawings = page.get_drawings()

            # Collect candidate redaction rectangles
            black_rects = [
                d["rect"] for d in drawings if is_black_rect(d)
            ]

            if not black_rects:
                continue

            full_text.append(page.get_text())

            # Check text spans against redaction rectangles
            for block in text_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue

                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span.get("text", "").strip()
                        if not text:
                            continue

                        bbox = fitz.Rect(span["bbox"])

                        for rect in black_rects:
                            if bbox.intersects(rect):
                                findings.append({
                                    "page": page_num,
                                    "text": text,
                                    "bbox": list(span["bbox"])
                                })
                                break

        doc.close()

        if not findings:
            print(f"✓ {pdf_path.name}: No improper redactions detected")
            return False

        # Deduplicate findings
        unique = {
            (f["page"], f["text"]): f for f in findings
        }.values()

        # Write report
        output_path = pdf_path.parent / f"{pdf_path.stem}-improper-redactions.txt"
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(f"FILE: {pdf_path.name}\n")
            f.write("=" * 80 + "\n\n")

            current_page = None
            for item in sorted(unique, key=lambda x: x["page"]):
                if item["page"] != current_page:
                    current_page = item["page"]
                    f.write(f"\nPage {current_page}:\n")

                f.write(f"  - {item['text']} | bbox={item['bbox']}\n")

            f.write("\n\nFULL DOCUMENT TEXT (for context)\n")
            f.write("=" * 80 + "\n")
            f.write("\n".join(full_text))

        print(
            f"⚠️  {pdf_path.name}: "
            f"{len(unique)} improper redaction(s) found → {output_path.name}"
        )
        return True

    except Exception as e:
        print(f"✗ Error processing {pdf_path.name}: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Detect improper PDF redactions (text under black rectangles)"
    )
    parser.add_argument(
        "--directory",
        type=str,
        default=None,
        help="Directory to scan (default: script location)"
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="Recursively scan subdirectories"
    )

    args = parser.parse_args()

    scan_dir = (
        Path(args.directory).expanduser()
        if args.directory else Path(__file__).parent
    )

    if not scan_dir.exists():
        print(f"✗ Directory not found: {scan_dir}")
        sys.exit(1)

    pdf_files = (
        list(scan_dir.rglob("*.pdf"))
        if args.recursive else list(scan_dir.glob("*.pdf"))
    )

    if not pdf_files:
        print(f"No PDF files found in {scan_dir}")
        sys.exit(0)

    print(f"Scanning {len(pdf_files)} PDF file(s) in {scan_dir}")
    print(f"Recursive: {args.recursive}\n")

    flagged = 0
    for pdf in pdf_files:
        if check_improper_redaction(pdf):
            flagged += 1

    print("\n" + "=" * 80)
    print(f"Summary: {flagged} / {len(pdf_files)} files contain improper redactions")


if __name__ == "__main__":
    main()
