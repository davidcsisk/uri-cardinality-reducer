import unittest

from uri_cardinality_reducer import UriCardinalityReducer, normalize_uri


class DateNumberMaskingTests(unittest.TestCase):
    def test_dates_are_masked_before_years_and_numbers(self) -> None:
        reducer = UriCardinalityReducer()
        for value in ("2024-01-15", "2024_1_5", "2024.12.31", "15-01-2024",
                      "01_15_2024", "31.12.2024"):
            with self.subTest(value=value):
                uri = f"https://example.com/api/{value}"
                self.assertEqual("https://example.com/api/<DATE>", normalize_uri(uri))
                self.assertEqual("https://example.com/api/<DATE>", reducer.extract(uri))

    def test_years_and_other_numbers_in_path_segments(self) -> None:
        reducer = UriCardinalityReducer()
        cases = {
            "1900": "<YEAR>",
            "2099": "<YEAR>",
            "1899": "<NUM>",
            "2100": "<NUM>",
            "12024": "<NUM>",
            "12345678901234567890": "<NUM>",
            "12345678901234567890-12345678901234567890": "<NUM>-<NUM>",
            "v12": "v<NUM>",
            "report-2024": "report-<YEAR>",
            "report-2024-01-15.csv": "report-<DATE>.csv",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                uri = f"https://example.com/api/{value}"
                output = f"https://example.com/api/{expected}"
                self.assertEqual(output, normalize_uri(uri))
                self.assertEqual(output, reducer.extract(uri))

    def test_existing_special_masks_are_preserved(self) -> None:
        reducer = UriCardinalityReducer()
        cases = {
            "192.168.1.25": "<IP>",
            "550e8400-e29b-41d4-a716-446655440000": "<UUID>",
            "user123@example.com": "<EMAIL>",
            "0123456789abcdef0123456789abcdef": "<HEX>",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(
                    f"https://example.com/api/{expected}",
                    reducer.extract(f"https://example.com/api/{value}"),
                )

    def test_slash_separated_values_are_individual_segments(self) -> None:
        uri = "https://example.com/api/2024/01/15"
        self.assertEqual(
            "https://example.com/api/<YEAR>/<NUM>/<NUM>",
            UriCardinalityReducer().extract(uri),
        )

    def test_query_names_are_masked_and_values_remain_hidden(self) -> None:
        uri = "https://example.com/api?year2024=123&v12=secret&foo.bar=value"
        expected = "https://example.com/api/year<YEAR>/<*>/v<NUM>/<*>/foo.bar/<*>"
        self.assertEqual(expected, normalize_uri(uri, include_query=True))
        self.assertEqual(expected, UriCardinalityReducer(include_query=True).extract(uri))

    def test_dates_are_not_partially_interpreted_as_ip_addresses(self) -> None:
        uri = "https://example.com/api/2024.12.31.2025"
        self.assertEqual(
            "https://example.com/api/<DATE>.<YEAR>",
            UriCardinalityReducer().extract(uri),
        )

    def test_repeated_inputs_keep_typed_masks(self) -> None:
        reducer = UriCardinalityReducer()
        for value, expected in (
            ("2024-01-15", "<DATE>"),
            ("2025-02-16", "<DATE>"),
            ("2024", "<YEAR>"),
            ("2025", "<YEAR>"),
            ("123", "<NUM>"),
            ("456", "<NUM>"),
        ):
            with self.subTest(value=value):
                self.assertEqual(
                    f"https://example.com/api/{expected}",
                    reducer.extract(f"https://example.com/api/{value}"),
                )


if __name__ == "__main__":
    unittest.main()
