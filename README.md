# HTTP Header Parser

Parse a saved HTTP status/header text block into JSON while preserving repeated header fields and marking duplicate names case-insensitively. The tool only reads local text or standard input and never makes a network request.

## Requirements

- Python 3.11 or later
- No dependencies or network access

## Usage

```powershell
py http_header_parser.py response-headers.txt
Get-Content response-headers.txt -Raw | py http_header_parser.py -
```

Accepts an optional `HTTP/version status [reason]` line with a status code from 100 through 599, followed by `Name: value` lines. Files and stdin accept an optional UTF-8 BOM. CRLF, LF, and CR delimit lines; other Unicode separators are preserved inside field values. Obsolete folded lines are unfolded for inspection. Invalid HTTP control characters in field values and reason phrases are rejected; horizontal tab remains valid. Input after a blank line is treated as headers too; pass only the header block. Invalid lines, status codes, and header names return exit code `2` with a line number.

## Tests

```powershell
py -3.12 -m unittest discover -s tests -v
py -3.11 -m unittest discover -s tests -v
```
