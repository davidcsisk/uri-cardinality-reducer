"""Reduce URI cardinality by replacing high-cardinality values with placeholders.

Example:
    template = reduce_uri_cardinality("https://example.com/users/123/orders/456")
"""

from __future__ import annotations

import threading
from typing import Optional
from urllib.parse import urlsplit

import re
from drain3 import TemplateMiner
from drain3.template_miner_config import TemplateMinerConfig
from spellchecker import SpellChecker

__all__ = [
    "UriCardinalityReducer",
    "reduce_uri_cardinality",
    "normalize_uri",
]


_YEAR = r"(?:19[0-9]{2}|20[0-9]{2})"
_MONTH = r"(?:0?[1-9]|1[0-2])"
_DAY = r"(?:0?[1-9]|[12][0-9]|3[01])"
_DATE = re.compile(
    rf"(?<![0-9])(?:{_YEAR}(?P<sep1>[-_.]){_MONTH}(?P=sep1){_DAY}"
    rf"|{_DAY}(?P<sep2>[-_.]){_MONTH}(?P=sep2){_YEAR}"
    rf"|{_MONTH}(?P<sep3>[-_.]){_DAY}(?P=sep3){_YEAR})(?![0-9])"
)
_DICTIONARY = SpellChecker().word_frequency
_ROUTE_WORDS = frozenset({"api", "foo"})
_PLACEHOLDER = re.compile(r"(<[A-Z]+>)")
_STRING_TOKEN = re.compile(r"[A-Za-z0-9]+(?:[_-][A-Za-z0-9]+)*")


def _mask_string_ids(text: str) -> str:
    def mask_token(match: re.Match) -> str:
        token = match.group()
        words = re.findall(r"[A-Za-z]+", token)
        if any(word.lower() not in _DICTIONARY and word.lower() not in _ROUTE_WORDS for word in words):
            return "<STRINGID>"
        return token

    parts = _PLACEHOLDER.split(text)
    return "".join(
        part if _PLACEHOLDER.fullmatch(part) else _STRING_TOKEN.sub(mask_token, part)
        for part in parts
    )


def _mask_special_values(text: str) -> str:
    text = re.sub(
        r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?![A-Za-z0-9.-])",
        "<EMAIL>",
        text,
    )
    text = re.sub(
        r"(?<![A-Za-z0-9+_-])(?=[A-Za-z0-9+_-]*[A-Za-z+_])[A-Za-z0-9+_-]{32,}={0,2}(?![A-Za-z0-9+_=-])",
        "<KEY>",
        text,
    )
    text = re.sub(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", "<UUID>", text)
    text = re.sub(r"(?<![0-9a-fA-F])(?=[0-9a-fA-F]*[a-fA-F])[0-9a-fA-F]{16,}(?![0-9a-fA-F])", "<HEX>", text)
    return re.sub(r"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9.])", "<IP>", text)


def _mask_high_cardinality(text: str) -> str:
    """Replace common high-cardinality values, including email addresses and keys."""
    text = _mask_special_values(text)
    return re.sub(r"/[0-9]+(?=/|$)", "/<NUM>", text)


def normalize_uri(uri: str, include_query: bool = False) -> str:
    """Trim, lowercase scheme/host, drop fragment and trailing slash.

    Query is dropped unless include_query is True (then only names are kept).
    """
    if not isinstance(uri, str) or not uri.strip():
        raise ValueError("uri must be a non-empty string")

    parts = urlsplit(uri.strip())
    scheme = parts.scheme.lower()
    host = parts.netloc.lower()
    path = parts.path.rstrip("/")

    # Mask high-cardinality path segments before passing them to Drain3.
    def mask_segment(seg: str, mask_filename: bool = True) -> str:
        if not seg:
            return seg
        # UUID
        if re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", seg):
            return "<UUID>"
        # Long hexadecimal identifiers take precedence over embedded numbers.
        if re.fullmatch(r"[0-9a-fA-F]{16,}", seg) and re.search(r"[a-fA-F]", seg):
            return "<HEX>"
        seg = _mask_special_values(seg)
        seg = _DATE.sub("<DATE>", seg)
        # Preserve the existing filename mask and extensions on dated filenames.
        if mask_filename and re.fullmatch(r"[A-Za-z_\-]+\.[A-Za-z]{1,8}", seg):
            return "<FILE>"
        extension = ""
        if mask_filename:
            match = re.search(r"\.[A-Za-z][A-Za-z0-9]{0,7}$", seg)
            if match:
                seg, extension = seg[:match.start()], match.group()
        seg = _mask_string_ids(seg) + extension
        seg = re.sub(rf"(?<![0-9]){_YEAR}(?![0-9])", "<YEAR>", seg)
        seg = re.sub(r"[0-9]+", "<NUM>", seg)
        # filename with extension (e.g., report.pdf)
        if mask_filename and re.fullmatch(r"[A-Za-z0-9_\-]+\.[A-Za-z0-9]{1,8}", seg):
            return "<FILE>"
        return seg

    masked_parts = [mask_segment(s) for s in path.split("/") if s != ""]
    masked_path = ("/" + "/".join(masked_parts)) if masked_parts else ""

    # Convert query params into masked path-style segments when requested
    if include_query and parts.query:
        names = []
        for p in parts.query.split("&"):
            if not p:
                continue
            k = mask_segment(p.split("=", 1)[0], mask_filename=False)
            names.append(k)
        if names:
            suffix = "".join(f"/{n}/<*>" for n in names)
            masked_path = masked_path + suffix

    normalized = f"{scheme}://{host}" if scheme and host else host
    normalized += masked_path
    return normalized


class UriCardinalityReducer:
    """Thread-safe URI cardinality reducer backed by a drain3 TemplateMiner."""

    def __init__(
        self,
        config: Optional[TemplateMinerConfig] = None,
        include_query: bool = False,
        wildcard: str = "<*>",
    ) -> None:
        if config is None:
            config = TemplateMinerConfig()
            # Attempt to auto-load a local drain3.ini next to this module
            try:
                from pathlib import Path

                cfg_path = Path(__file__).resolve().parent / "drain3.ini"
                if cfg_path.exists():
                    try:
                        config.load(str(cfg_path))
                    except Exception:
                        # If loading fails, fall back to sensible defaults
                        config.drain_sim_th = 0.5
                        config.drain_depth = 4
                        config.profiling_enabled = False
                else:
                    config.drain_sim_th = 0.5
                    config.drain_depth = 4
                    config.profiling_enabled = False
            except Exception:
                config.drain_sim_th = 0.5
                config.drain_depth = 4
                config.profiling_enabled = False
        self._miner = TemplateMiner(config=config)
        self._include_query = include_query
        self._wildcard = wildcard
        self._lock = threading.Lock()

    def extract(self, uri: str) -> str:
        """Normalize the URI, mine it with drain3, and return the template."""
        normalized = normalize_uri(uri, self._include_query)
        # Apply high-cardinality masking prior to tokenization so drain3 sees
        # masked segments expressed as meaningful placeholders (e.g. <UUID>). 
        normalized = _mask_high_cardinality(normalized)
        # Tokenize on "/" by converting to a space-delimited line.
        line = normalized.replace("://", " ", 1).replace("/", " ").strip()
        with self._lock:
            result = self._miner.add_log_message(line)
        tokens_out = result.get("template_mined", "").split()
        tokens_in = line.split()

        # drain3 may replace tokens with generic "<*>"; map those back to our
        # input tokens (which contain meaningful placeholders like <UUID>,
        # <NUM>, <STRINGID>) when lengths align.
        mapped_tokens = []
        if len(tokens_out) == len(tokens_in) and len(tokens_out) > 0:
            for out_t, in_t in zip(tokens_out, tokens_in):
                if out_t == "<*>" or re.fullmatch(r"<+\w+>+", out_t):
                    mapped_tokens.append(in_t)
                else:
                    mapped_tokens.append(out_t)
        else:
            # Fallback: use the input tokens (already masked) so we preserve types
            mapped_tokens = tokens_in

        if "://" in normalized and len(mapped_tokens) >= 2:
            scheme, host, rest = mapped_tokens[0], mapped_tokens[1], mapped_tokens[2:]
            out = f"{scheme}://{host}" + "".join("/" + t for t in rest)
            return _mask_high_cardinality(out)
        return _mask_high_cardinality("/".join(mapped_tokens))


_default_extractor: Optional[UriCardinalityReducer] = None
_default_lock = threading.Lock()


def reduce_uri_cardinality(uri: str) -> str:
    """Reduce URI cardinality and return its masked URI template."""
    global _default_extractor
    with _default_lock:
        # Ensure the shared extractor matches the desired default wildcard.
        if (
            _default_extractor is None
            or getattr(_default_extractor, "_wildcard", None) != "<*>"
        ):
            # Recreate the default extractor to ensure masking and wildcard
                _default_extractor = UriCardinalityReducer(wildcard="<*>")
    return _default_extractor.extract(uri)
