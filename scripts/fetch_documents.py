"""Download every bank document from Byte City into data/documents/.

Reads CITY_URL and CITY_KEY from the environment or from a .env file in the
current folder. The library is the same in every run, so run this once.

Usage:  python3 scripts/fetch_documents.py
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

OUTPUT_DIR = Path("data/documents")
PAGE_SIZE = 50
SECONDS_BETWEEN_REQUESTS = 0.15  # the city allows 10 requests a second
MAX_ATTEMPTS = 5


def load_env_file(path: Path) -> None:
    """Load KEY=value lines without overriding variables that are already set."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        if separator and not name.strip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def fetch(url: str, key: str) -> bytes:
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    for attempt in range(1, MAX_ATTEMPTS + 1):
        time.sleep(SECONDS_BETWEEN_REQUESTS)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")
            if "SLOW_DOWN" not in detail or attempt == MAX_ATTEMPTS:
                sys.exit(f"{error.code} from {url}\n{detail}")
            time.sleep(attempt)
        except urllib.error.URLError as error:
            sys.exit(f"Can't reach {url}: {error.reason}\nIs the Test Runner still running?")
    raise AssertionError("unreachable")


def list_documents(city_url: str, key: str) -> list[dict]:
    documents: list[dict] = []
    path = f"/v1/documents?limit={PAGE_SIZE}"
    while path:
        page = json.loads(fetch(city_url + path, key))
        documents += page["documents"]
        path = page["next"]
    if len(documents) != page["total"]:
        sys.exit(f"Expected {page['total']} documents but got {len(documents)}")
    return documents


def save_document(document: dict, city_url: str, key: str) -> None:
    name = re.sub(r"[^\w.-]", "_", document["id"])
    if document["attachment"]:
        content = fetch(city_url + document["attachment"]["url"], key)
        (OUTPUT_DIR / f"{name}.pdf").write_bytes(content)
    else:
        (OUTPUT_DIR / f"{name}.md").write_text(document["body"] or "", encoding="utf-8")


def main() -> None:
    load_env_file(Path(".env"))
    city_url = os.environ.get("CITY_URL", "http://localhost:12027").rstrip("/")
    key = os.environ.get("CITY_KEY")
    if not key:
        sys.exit("Set CITY_KEY in .env first")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    documents = list_documents(city_url, key)
    for document in documents:
        save_document(document, city_url, key)
    index = json.dumps(documents, ensure_ascii=False, indent=2)
    (OUTPUT_DIR / "index.json").write_text(index, encoding="utf-8")

    pdf_count = sum(1 for document in documents if document["attachment"])
    print(f"Saved {len(documents)} documents ({pdf_count} PDFs) to {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()
