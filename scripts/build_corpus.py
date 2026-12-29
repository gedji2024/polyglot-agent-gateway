#!/usr/bin/env python3
"""Build corpus/docs from a pinned checkout of grpc/grpc.io (CC BY 4.0).

Usage: build_corpus.py /path/to/grpc.io
The cleanup only removes markup that is noise for text retrieval; prose, tables
and code samples are kept word for word.
"""
import hashlib
import json
import pathlib
import re
import subprocess
import sys

COMMIT = "e27153c2c6dc2fcb3e6e5711a5cbec6f26ace805"
KEEP = ["what-is-grpc/*.md", "guides/*.md"] + [
    f"languages/{lang}/{page}.md"
    for lang in ("go", "python", "ruby", "rust")
    for page in ("basics", "quickstart", "generated-code")
]


def clean(raw: str) -> tuple[str, str]:
    title = "Untitled"
    m = re.match(r"---\n(.*?)\n---\n", raw, re.S)
    if m:
        t = re.search(r"^title:\s*(.+)$", m.group(1), re.M)
        title = t.group(1).strip().strip("\"'") if t else title
        raw = raw[m.end():]
    raw = re.sub(r"```mermaid\n.*?```\n?", "", raw, flags=re.S)
    raw = re.sub(r"\{\{[%<].*?[%>]\}\}", "", raw, flags=re.S)
    raw = re.sub(r"^\[[^\]]+\]:\s*\S+.*$", "", raw, flags=re.M)
    raw = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", raw)
    raw = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw).strip()
    return title, f"# {title}\n\n{raw}\n"


def main() -> None:
    src = pathlib.Path(sys.argv[1])
    head = subprocess.check_output(["git", "-C", str(src), "rev-parse", "HEAD"], text=True).strip()
    if head != COMMIT:
        sys.exit(f"expected commit {COMMIT}, found {head}")
    root = src / "content/en/docs"
    out = pathlib.Path(__file__).resolve().parent.parent / "corpus"
    manifest = []
    for pattern in KEEP:
        for path in sorted(root.glob(pattern)):
            if path.name == "_index.md":
                continue
            rel = path.relative_to(root).with_suffix("")
            title, text = clean(path.read_text())
            doc_id = str(rel).replace("/", "__")
            (out / "docs" / f"{doc_id}.md").write_text(text)
            manifest.append({
                "doc_id": doc_id, "title": title, "words": len(text.split()),
                "url": f"https://grpc.io/docs/{rel}/",
                "source": f"https://github.com/grpc/grpc.io/blob/{COMMIT}/content/en/docs/{rel}.md",
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
            })
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(len(manifest), "documents,", sum(d["words"] for d in manifest), "words")


if __name__ == "__main__":
    main()
