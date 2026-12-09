# uri-cardinality-reducer
The purpose of this module is to provide a callable function that takes a typical URI with parameters and high-cardinality data and returns a transformed URI resembling a the URI template with all high-cardinality data removed.  Reducing the cardinality of the real URI to basic URI template with placeholders allows that data to be used in clustering exercises, GROUP BY expressions, and similar analytical purposes that rely on groupings.

### Installation
pip install uri_cardinality_reducer

### Publishing a release
Publishing a GitHub release triggers the PyPI workflow. If it does not run,
you can run it manually from the default branch, specifying the release tag:

```sh
gh workflow run python-publish.yml --ref main -f tag=1.0.3
```

Replace `1.0.3` with the tag you want to publish. The tag must contain the
intended package version, and the version must not already exist on PyPI.

### Example usage:
`from uri_cardinality_reducer import UriCardinalityReducer
reducer = UriCardinalityReducer(include_query=True)

high_cardinality_uri = "https://example.com/users/550e8400-e29b-41d4-a716-446655440000/profile"
reduced_cardinality_uri = reducer.extract(high_cardinality_uri)
print(reduced_cardinality_uri)`

The output should be:
`https://example.com/users/<UUID>/profile`

### Date and number masking
Path segments and included query names use `<DATE>` for date-like strings in
year-month-day, day-month-year, or month-day-year order with `-`, `_`, or `.`
separators. The year must be 1900-2099, the month 1-12, and the day 1-31;
calendar validity is not checked. Four-digit years in that range become
`<YEAR>`, and other digit sequences become `<NUM>`, including those embedded
in a segment. Slash-separated components are treated as separate path segments.
UUIDs, IP addresses, email addresses, keys, and long hexadecimal identifiers retain
their specialized masks. Query values are dropped or masked as `<*>`.

### String identifier masking
Path segments and included query names are checked against the English dictionary
provided by `pyspellchecker`. Non-dictionary ASCII letter sequences, including
those combined with digits, hyphens, or underscores, are masked as `<STRINGID>`.
Dictionary matching is case-insensitive; `api` and `foo` are also recognized as
common URI tokens. Compound tokens are preserved only when each letter sequence
is recognized. Recognized words with embedded numbers retain the number masks.
Specialized masks and the existing filename mask take precedence. Scheme, host,
and query values are not checked.

Dictionary membership is not proof of randomness: an identifier that is a word
will remain visible, while names, abbreviations, and non-English words absent
from the dictionary may be masked.

### Additional examples:
  | Original URI | URI masked template |
  | :--- | :--- |
  | `https://example.com/users/bobjones/posts/789` | `https://example.com/users/<STRINGID>/posts/<NUM>` |
  | `https://api.example.com/v1/orders/2024-01-15/items/42` | `https://api.example.com/v<NUM>/orders/<DATE>/items/<NUM>` |
  | `https://example.com/users/550e8400-e29b-41d4-a716-446655440000/profile` | `https://example.com/users/<UUID>/profile` |
  
