"""Inventory the research-paper corpus: names, sizes, SHA-256, page counts, text yield.

Usage: python scripts/inventory_corpus.py <corpus_dir> <output_csv>
Reads the PDFs only; never writes into the corpus directory.
"""
import csv
import hashlib
import sys
from pathlib import Path

import fitz  # PyMuPDF


def main(corpus: Path, out: Path) -> None:
    pdfs = sorted(corpus.rglob("*.pdf"))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "bytes", "sha256", "pages", "pages_with_text", "chars_total", "status"])
        for pdf in pdfs:
            data = pdf.read_bytes()
            doc = fitz.open(stream=data, filetype="pdf")
            texts = [p.get_text("text") for p in doc]
            with_text = sum(1 for t in texts if t.strip())
            chars = sum(len(t) for t in texts)
            status = "text extracted" if with_text == len(texts) and chars > 0 else "check"
            w.writerow([pdf.relative_to(corpus).as_posix(), len(data),
                        hashlib.sha256(data).hexdigest(), len(texts), with_text, chars, status])
            doc.close()
    print(f"{len(pdfs)} PDFs -> {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
