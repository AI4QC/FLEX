"""Check published text files and Excel workbooks for Chinese characters."""

from __future__ import annotations

import argparse
import re
import subprocess
from zipfile import ZipFile
from xml.etree import ElementTree
from pathlib import Path

CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef\U00020000-\U0002fa1f]")


def tracked_text_files(root: Path, include_untracked: bool = False) -> list[Path]:
    command = ["git", "ls-files", "-z"]
    if include_untracked:
        command += ["--cached", "--others", "--exclude-standard"]
    out = subprocess.run(
        command, cwd=root, capture_output=True, check=True
    ).stdout
    files = []
    for raw in out.split(b"\0"):
        if not raw:
            continue
        path = root / raw.decode()
        if path.name.lower() == "api.txt":
            continue
        if path.is_file():
            files.append(path)
    return files


def count_characters(path: Path) -> int:
    if path.suffix.lower() == ".xlsx":
        count = 0
        with ZipFile(path) as workbook:
            for name in workbook.namelist():
                if name.endswith(".xml"):
                    for node in ElementTree.fromstring(workbook.read(name)).iter():
                        count += len(CJK.findall(node.text or ""))
                        count += sum(len(CJK.findall(value)) for value in node.attrib.values())
        return count
    with path.open("rb") as stream:
        if b"\x00" in stream.read(8000):
            return 0
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return 0
    return len(CJK.findall(text))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true",
                        help="print matching file paths and counts")
    parser.add_argument("--include-untracked", action="store_true",
                        help="also check non-ignored files before staging")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    offenders: list[tuple[str, int]] = []
    for path in tracked_text_files(root, args.include_untracked):
        count = count_characters(path)
        if count:
            offenders.append((path.relative_to(root).as_posix(), count))

    if args.list:
        for name, count in sorted(offenders):
            print(f"  {count:5d}  {name}")
    print(f"Chinese character matches: {sum(count for _, count in offenders)}")
    return 1 if offenders else 0


if __name__ == "__main__":
    raise SystemExit(main())
