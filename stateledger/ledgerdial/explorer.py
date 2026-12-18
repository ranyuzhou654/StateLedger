"""Encode and load the synthetic trace in either of its two offline formats."""
import json
import lzma
from pathlib import Path


def as_html(data: list, template: str) -> str:
    if template.count("__TRACE_DATA__") != 1:
        raise ValueError("Expected a single JSON payload")
    # Escaping '<' keeps even an adversarial answer inside its JSON script element.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return template.replace("__TRACE_DATA__", payload)


def archive_trace(data: list, path: Path) -> None:
    if path.suffixes[-2:] != [".jsonl", ".xz"] or not data:
        raise ValueError("Expected nonempty JSONL data and a .jsonl.xz path")
    path.parent.mkdir(parents=True, exist_ok=True)
    with lzma.open(path, "wt", encoding="utf-8", newline="\n") as file:
        for row in data:
            file.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def load_trace(file: Path) -> list:
    if file.suffixes[-2:] == [".jsonl", ".xz"]:
        with lzma.open(file, "rt", encoding="utf-8") as stream:
            return list(map(json.loads, stream))
    html = file.read_text(encoding="utf-8")
    start = '<script id="data" type="application/json">'
    if html.count(start) != 1:
        raise ValueError("Expected one embedded trace")
    return json.loads(html.split(start)[1].split("</script>", 1)[0])
