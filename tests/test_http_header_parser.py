import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from http_header_parser import main, parse_header_block


class HeaderParseTests(unittest.TestCase):
    def test_status_and_headers(self):
        result = parse_header_block("HTTP/1.1 200 OK\nContent-Type: text/plain\n")
        self.assertEqual(result["status"], {"version": "1.1", "code": 200, "reason": "OK"})
        self.assertEqual(result["headers"][0]["lowerName"], "content-type")

    def test_http2_status(self):
        self.assertEqual(parse_header_block("HTTP/2 204\n")["status"]["code"], 204)

    def test_status_line_must_precede_header_fields(self):
        with self.assertRaisesRegex(ValueError, "line 2: status line must precede headers"):
            parse_header_block("X-Trace: present\nHTTP/1.1 200 OK\n")

    def test_status_codes_must_be_in_http_range(self):
        self.assertEqual(parse_header_block("HTTP/1.1 100\n")["status"]["code"], 100)
        self.assertEqual(parse_header_block("HTTP/1.1 599\n")["status"]["code"], 599)
        for code in ("000", "099", "600", "999"):
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, "line 1: invalid HTTP status code"):
                parse_header_block(f"HTTP/1.1 {code}\n")

    def test_duplicate_names_case_insensitive(self):
        result = parse_header_block("X-Test: one\nx-test: two\n")
        self.assertEqual(result["duplicateHeaderNames"], ["x-test"])
        self.assertTrue(all(field["duplicate"] for field in result["headers"]))

    def test_empty_value(self):
        self.assertEqual(parse_header_block("X-Empty:\n")["headers"][0]["value"], "")

    def test_header_values_reject_control_characters_but_allow_tab(self):
        self.assertEqual(parse_header_block("X-Tab: left\tright\n")["headers"][0]["value"], "left\tright")
        for control in ("\x00", "\x01", "\x07", "\x1f", "\x7f"):
            with self.subTest(control=ord(control)), self.assertRaisesRegex(ValueError, "control character in header value"):
                parse_header_block(f"X-Control: left{control}right\n")

    def test_folded_value_rejects_control_character(self):
        with self.assertRaisesRegex(ValueError, "line 2: invalid control character in header value"):
            parse_header_block("X-Folded: first\n \x00second\n")

    def test_status_reason_rejects_control_characters(self):
        for control in ("\x00", "\x01", "\x07", "\x1f", "\x7f"):
            with self.subTest(control=ord(control)), self.assertRaisesRegex(ValueError, "control character in HTTP reason phrase"):
                parse_header_block(f"HTTP/1.1 200 OK{control}bad\n")

    def test_unicode_line_separator_is_opaque_header_value(self):
        value = "left\u2028right"
        result = parse_header_block(f"X-Text: {value}\r\n")
        self.assertEqual(result["headers"][0]["value"], value)

    def test_non_ascii_next_line_separator_is_opaque_header_value(self):
        value = "left\u0085right"
        result = parse_header_block(f"X-Text: {value}\r\n")
        self.assertEqual(result["headers"][0]["value"], value)

    def test_folded_line_appended(self):
        result = parse_header_block("X-Long: first\n  second\n\tthird\n")
        self.assertEqual(result["headers"][0]["value"], "first second third")

    def test_blank_separator_ignored(self):
        self.assertEqual(len(parse_header_block("HTTP/1.0 404 Missing\n\nX: y\n")["headers"]), 1)

    def test_malformed_line_fails_with_line_number(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            parse_header_block("X: ok\nbad line\n")

    def test_invalid_header_name(self):
        with self.assertRaisesRegex(ValueError, "invalid header name"):
            parse_header_block("Bad Name: x\n")

    def test_continuation_without_header(self):
        with self.assertRaisesRegex(ValueError, "continuation"):
            parse_header_block("  orphan\n")

    def test_empty_input_fails(self):
        with self.assertRaisesRegex(ValueError, "no status"):
            parse_header_block("\n")

    def test_stdin_accepts_the_same_utf8_bom_as_file_input(self):
        text = "HTTP/1.1 200 OK\nX-Test: ok\n"
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "headers.txt"
            source.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))

            file_output = io.StringIO()
            with contextlib.redirect_stdout(file_output):
                file_status = main([str(source)])

            stdin_output = io.StringIO()
            with patch("sys.stdin", io.StringIO("\ufeff" + text)), \
                    contextlib.redirect_stdout(stdin_output):
                stdin_status = main(["-"])

        self.assertEqual(stdin_status, file_status)
        self.assertEqual(json.loads(stdin_output.getvalue()), json.loads(file_output.getvalue()))
        self.assertEqual(json.loads(stdin_output.getvalue())["headers"][0]["name"], "X-Test")


if __name__ == "__main__":
    unittest.main()
