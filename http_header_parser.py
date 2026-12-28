"""Parse one saved HTTP status/header block without making a request."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_STATUS = re.compile(r"^HTTP/(\d(?:\.\d)?|2)[ \t]+(\d{3})(?:[ \t]+(.*))?$")
_NAME = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")
_INVALID_FIELD_CONTROL = re.compile(r"[\x00-\x08\x0A-\x1F\x7F]")


def parse_header_block(text: str) -> dict[str, object]:
    # HTTP field values can contain obs-text; Unicode line separators are data,
    # not HTTP line boundaries.
    lines = re.split(r"\r\n|\r|\n", text)
    status: dict[str, object] | None = None
    fields: list[dict[str, object]] = []
    for line_number, line in enumerate(lines, start=1):
        if not line:
            continue
        if status is None:
            match = _STATUS.fullmatch(line.strip(" \t"))
            if match:
                if fields:
                    raise ValueError(f"line {line_number}: status line must precede headers")
                code = int(match.group(2))
                if not 100 <= code <= 599:
                    raise ValueError(f"line {line_number}: invalid HTTP status code {code}")
                reason = match.group(3) or ""
                if _INVALID_FIELD_CONTROL.search(reason):
                    raise ValueError(f"line {line_number}: invalid control character in HTTP reason phrase")
                status = {"version": match.group(1), "code": code, "reason": reason}
                continue
        if line[:1] in (" ", "\t"):
            if not fields:
                raise ValueError(f"line {line_number}: continuation without a preceding header")
            continuation = line.strip(" \t")
            if _INVALID_FIELD_CONTROL.search(continuation):
                raise ValueError(f"line {line_number}: invalid control character in header value")
            fields[-1]["value"] += " " + continuation
            continue
        if ":" not in line:
            raise ValueError(f"line {line_number}: expected Name: value")
        name, value = line.split(":", 1)
        if not _NAME.fullmatch(name):
            raise ValueError(f"line {line_number}: invalid header name {name!r}")
        value = value.strip(" \t")
        if _INVALID_FIELD_CONTROL.search(value):
            raise ValueError(f"line {line_number}: invalid control character in header value")
        fields.append({"name": name, "lowerName": name.lower(), "value": value})
    if not fields and status is None:
        raise ValueError("input contains no status line or headers")
    counts: dict[str, int] = {}
    for field in fields:
        key = str(field["lowerName"])
        counts[key] = counts.get(key, 0) + 1
    for field in fields:
        field["duplicate"] = counts[str(field["lowerName"])] > 1
    return {"status": status, "headers": fields, "duplicateHeaderNames": sorted(name for name, count in counts.items() if count > 1)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Parse a saved HTTP status and header block as JSON.")
    parser.add_argument("file", help="UTF-8 header text file, or - for standard input")
    args = parser.parse_args(argv)
    try:
        if args.file == "-":
            text = sys.stdin.read().removeprefix("\ufeff")
        else:
            text = Path(args.file).read_text(encoding="utf-8-sig")
        result = parse_header_block(text)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"http-header-parser: {exc}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
