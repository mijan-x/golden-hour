"""Turn the downloaded bank documents into one text file for the backend.

Needs pdftotext (poppler). Scanned documents have no text layer, so their text
is read once from the scan and kept in data/scans/.

Usage:  python3 scripts/build_library.py
"""

import json
import subprocess
from pathlib import Path

DOCUMENTS = Path("data/documents")
SCANS = Path("data/scans")
OUTPUT = Path("backend/app/ai/library.json")


def text_of(document: dict) -> str:
    if document["body"] is not None:
        return document["body"]
    pdf = DOCUMENTS / f"{document['id']}.pdf"
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    if not text.strip():
        text = (SCANS / f"{document['id']}.md").read_text(encoding="utf-8")
    return "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())


def main() -> None:
    documents = json.loads((DOCUMENTS / "index.json").read_text(encoding="utf-8"))
    kept = ("id", "issuer", "title", "issued", "effective", "replaces")
    library = [{key: document[key] for key in kept} | {"text": text_of(document)} for document in documents]
    OUTPUT.write_text(json.dumps(library, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Wrote {len(library)} documents to {OUTPUT}")


if __name__ == "__main__":
    main()
