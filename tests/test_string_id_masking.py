import unittest

from uri_cardinality_reducer import UriCardinalityReducer, normalize_uri


class StringIdMaskingTests(unittest.TestCase):
    def test_non_dictionary_strings_are_masked_in_paths(self) -> None:
        reducer = UriCardinalityReducer()
        for value in ("xqzrpl", "fJkLmNpQ", "abc123xyz", "xqzrpl_789",
                      "xqzrpl2024", "xqzrpl-789", "xyz"):
            with self.subTest(value=value):
                uri = f"https://example.com/api/{value}"
                expected = "https://example.com/api/<STRINGID>"
                self.assertEqual(expected, normalize_uri(uri))
                self.assertEqual(expected, reducer.extract(uri))

    def test_dictionary_words_and_embedded_numbers_are_preserved(self) -> None:
        reducer = UriCardinalityReducer()
        uri = "https://example.com/api/Customers/my-first-post/v12"
        expected = "https://example.com/api/Customers/my-first-post/v<NUM>"
        self.assertEqual(expected, normalize_uri(uri))
        self.assertEqual(expected, reducer.extract(uri))

    def test_query_names_are_masked_but_values_remain_hidden(self) -> None:
        uri = "https://example.com/api?xqzrpl123=secret&year2024=123"
        expected = "https://example.com/api/<STRINGID>/<*>/year<YEAR>/<*>"
        self.assertEqual(expected, normalize_uri(uri, include_query=True))
        self.assertEqual(expected, UriCardinalityReducer(include_query=True).extract(uri))

    def test_existing_typed_masks_have_precedence(self) -> None:
        uri = "https://example.com/api/550e8400-e29b-41d4-a716-446655440000/2024-01-15/report.pdf"
        expected = "https://example.com/api/<UUID>/<DATE>/<FILE>"
        self.assertEqual(expected, normalize_uri(uri))
        self.assertEqual(expected, UriCardinalityReducer().extract(uri))

    def test_string_ids_remain_masked_next_to_other_values_and_on_repeated_calls(self) -> None:
        reducer = UriCardinalityReducer()
        for value in ("xqzrpl", "jkvqzx"):
            uri = f"https://xqzrpl.example/api/{value}-2024-01-15"
            expected = "https://xqzrpl.example/api/<STRINGID>-<DATE>"
            self.assertEqual(expected, reducer.extract(uri))

    def test_query_is_dropped_by_default(self) -> None:
        uri = "https://example.com/api?xqzrpl123=secret"
        self.assertEqual("https://example.com/api", normalize_uri(uri))
        self.assertEqual("https://example.com/api", UriCardinalityReducer().extract(uri))


if __name__ == "__main__":
    unittest.main()
