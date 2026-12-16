"""v0.2.0 wiki configuration — environment variables with defaults.

Mirrors the style of ``anytype_llm_wiki.config`` but for the wiki module.

IMPORTANT: values that tests monkeypatch at call time (notably ``WIKI_LOCK_DIR``
and ``WIKI_FETCH_EXTRA_PORTS``) are resolved through functions that read
``os.environ`` on each call. Do NOT cache them at import time — ``space_ingest_lock``
and ``run_doctor`` rely on ``monkeypatch.setenv`` taking effect after import.
"""

import math
import os
from pathlib import Path

from . import space_settings

# Default lock directory (resolved at call time via lock_dir()).
DEFAULT_WIKI_LOCK_DIR = os.path.expanduser("~/.local/share/anytype-llm-wiki/locks")

# Default work-log directory (resolved at call time via worklog_dir()). Holds the
# durable per-space subject work-log that guarantees no extracted subject is lost
# if a remember/ingest drain is interrupted (crash, kill, timeout).
DEFAULT_WIKI_WORKLOG_DIR = os.path.expanduser("~/.local/share/anytype-llm-wiki/worklog")

# Placeholder extraction model for the v0.3.0 extraction pipeline.
DEFAULT_WIKI_EXTRACT_MODEL = "qwen2.5:7b"

# Whether the extraction model emits reasoning ("thinking") tokens. Default False:
# the standard setup runs a thinking-capable model (e.g. qwen3.5-mlx) in
# non-thinking mode for extraction — reasoning tokens add latency and output bloat
# without improving structured extraction. Harmless (no-op) for non-thinking models.
DEFAULT_WIKI_EXTRACT_THINK = False

# Default read timeout (seconds) for the streamed extraction model call: the
# longest silence allowed before the first chunk and between chunks, not a cap on
# the whole generation. 600s (10 min) covers queue wait, a cold model load and the
# prompt evaluation of a large source, all of which happen before the first chunk.
DEFAULT_WIKI_EXTRACT_TIMEOUT = 600.0

# Default log level for wiki operations.
DEFAULT_WIKI_LOG_LEVEL = "info"

# Default cap on extraction/synthesis input tokens. Extraction sizes its source at
# 3 chars per token; synthesis estimates len // 4.
DEFAULT_WIKI_EXTRACT_MAX_INPUT_TOKENS = 8192

# Default output budget (tokens) for extraction-family calls. Sent as
# ``num_predict``; ``num_ctx`` = max input tokens + this (12288 with the defaults).
# Synthesis sends the same pair (wiki/query.py ``_synthesis_options``).
DEFAULT_WIKI_EXTRACT_OUTPUT_TOKENS = 4096

# Aldeia-IT/aldeia-box#1483 D4: PDF sources. Pages past the cap are not read; a
# PDF over the byte cap is refused (a cut PDF cannot be parsed).
DEFAULT_WIKI_PDF_MAX_PAGES = 40
DEFAULT_WIKI_FETCH_MAX_PDF_BYTES = 25 * 1024 * 1024
# Wall-clock budget for parsing one PDF: pypdf runs while the space lock is held,
# so a crafted PDF must not stall every waiting ingest.
DEFAULT_WIKI_PDF_MAX_PARSE_S = 60

# Aldeia-IT/aldeia-box#1483 D2: wiki_ingest waits this long for the per-space lock.
DEFAULT_WIKI_INGEST_LOCK_WAIT_S = 1800.0

# v0.4.0 wiki_query tiered-retrieval / synthesis defaults.
DEFAULT_WIKI_INDEX_THRESHOLD = 200
DEFAULT_WIKI_FILE_BACK_MIN_SOURCES = 3
DEFAULT_WIKI_FILE_BACK_MIN_WORDS = 100
DEFAULT_WIKI_SYNTH_MAX_OBJECTS = 24
DEFAULT_WIKI_SYNTH_MAX_OBJECT_TOKENS = 1024

# #324 — global cap on distinct neighbour ids fetched per query (1-hop fan-out).
DEFAULT_WIKI_QUERY_MAX_NEIGHBORS = 16


def _positive_int(env: str, default: int) -> int:
    """Resolve an int env var at call time; reject 0/negative → default (SF10).

    Non-numeric / unset values also fall back to ``default``.
    """
    raw = os.environ.get(env)
    if raw is None:
        return default
    try:
        val = int(raw)
    except (ValueError, TypeError):
        return default
    return val if val > 0 else default


def _bounded_float(env: str, default: float, lo: float = 0.0, hi: float = 1.0) -> float:
    """Resolve a float env var at call time, clamped to the inclusive [lo, hi] range.

    Reads ``os.environ`` on each call (never cached at import). Unset, non-numeric,
    or out-of-range ``[lo, hi]`` values fall back to ``default`` (SF10/B1 guard).
    """
    raw = os.environ.get(env)
    if raw is None:
        return default
    try:
        val = float(raw)
    except (ValueError, TypeError):
        return default
    if val < lo or val > hi:
        return default
    return val


# v0.5.0 wiki_lint structural-health-check defaults.
DEFAULT_WIKI_LINT_OVERSIZED_CHARS = 2000
DEFAULT_WIKI_LINT_ORPHAN_GRACE_DAYS = 7
DEFAULT_WIKI_LINT_STALE_NEEDS_REVIEW_DAYS = 30
DEFAULT_WIKI_LINT_MAX_OBJECTS = 2000
DEFAULT_WIKI_LINT_PIPELINE_WINDOW_SECONDS = 300
DEFAULT_WIKI_LINT_DUPLICATE_MAX_SCORE = 0.85


def lint_oversized_chars() -> int:
    """Resolve WIKI_LINT_OVERSIZED_CHARS — oversized-description cap (default 2000)."""
    return _positive_int(
        "WIKI_LINT_OVERSIZED_CHARS", DEFAULT_WIKI_LINT_OVERSIZED_CHARS
    )


def lint_orphan_grace_days() -> int:
    """Resolve WIKI_LINT_ORPHAN_GRACE_DAYS — orphan age grace period (default 7)."""
    return _positive_int(
        "WIKI_LINT_ORPHAN_GRACE_DAYS", DEFAULT_WIKI_LINT_ORPHAN_GRACE_DAYS
    )


def lint_stale_needs_review_days() -> int:
    """Resolve WIKI_LINT_STALE_NEEDS_REVIEW_DAYS — stale needs-review cutoff (default 30)."""
    return _positive_int(
        "WIKI_LINT_STALE_NEEDS_REVIEW_DAYS",
        DEFAULT_WIKI_LINT_STALE_NEEDS_REVIEW_DAYS,
    )


def lint_max_objects() -> int:
    """Resolve WIKI_LINT_MAX_OBJECTS — duplicate-sweep object cap (default 2000)."""
    return _positive_int("WIKI_LINT_MAX_OBJECTS", DEFAULT_WIKI_LINT_MAX_OBJECTS)


def lint_pipeline_window_seconds() -> int:
    """Resolve WIKI_LINT_PIPELINE_WINDOW_SECONDS — pipeline_orphan ±window (default 300)."""
    return _positive_int(
        "WIKI_LINT_PIPELINE_WINDOW_SECONDS",
        DEFAULT_WIKI_LINT_PIPELINE_WINDOW_SECONDS,
    )


def lint_duplicate_max_score() -> float:
    """Resolve WIKI_LINT_DUPLICATE_MAX_SCORE — duplicate band upper bound (default 0.85).

    Bounded to [0, 1]; out-of-range or non-numeric values fall back to the default.
    """
    return _bounded_float(
        "WIKI_LINT_DUPLICATE_MAX_SCORE",
        DEFAULT_WIKI_LINT_DUPLICATE_MAX_SCORE,
        0.0,
        1.0,
    )


def extract_max_input_tokens() -> int:
    """Resolve WIKI_EXTRACT_MAX_INPUT_TOKENS (default 8192)."""
    return _positive_int(
        "WIKI_EXTRACT_MAX_INPUT_TOKENS", DEFAULT_WIKI_EXTRACT_MAX_INPUT_TOKENS
    )


def pdf_max_pages() -> int:
    """Resolve WIKI_PDF_MAX_PAGES — pages of a PDF source that are read (default 40).

    Pages past the cap are not extracted, and ingest names the cut-off in its
    warnings (``pdf_pages_capped``). Non-numeric or non-positive values fall
    back to the default (Aldeia-IT/aldeia-box#1483 D4).
    """
    return _positive_int("WIKI_PDF_MAX_PAGES", DEFAULT_WIKI_PDF_MAX_PAGES)


def pdf_max_parse_s() -> int:
    """Resolve WIKI_PDF_MAX_PARSE_S — seconds one PDF may take to parse (default 60).

    ``read_pdf`` checks the clock between pages and stops reading once the
    budget is spent; ingest names the cut-off in its warnings
    (``pdf_parse_time_capped``). The parse runs while the space lock is held, so
    the budget bounds how long a crafted PDF can stall other ingests. Non-numeric
    or non-positive values fall back to the default (Aldeia-IT/aldeia-box#1483).
    """
    return _positive_int("WIKI_PDF_MAX_PARSE_S", DEFAULT_WIKI_PDF_MAX_PARSE_S)


def fetch_max_pdf_bytes() -> int:
    """Resolve WIKI_FETCH_MAX_PDF_BYTES — size cap for a PDF source (default 25 MiB).

    A PDF cannot be parsed once cut, so a larger PDF is refused
    (``pdf_too_large``) rather than truncated like an HTML page. Non-numeric or
    non-positive values fall back to the default (Aldeia-IT/aldeia-box#1483 D4).
    """
    return _positive_int("WIKI_FETCH_MAX_PDF_BYTES", DEFAULT_WIKI_FETCH_MAX_PDF_BYTES)


def ingest_lock_wait_s() -> float:
    """Resolve WIKI_INGEST_LOCK_WAIT_S — how long ingest waits for the space lock.

    ``wiki_ingest`` polls the per-space lock for up to this many seconds
    (default 1800), then runs and returns its own result; only after the wait
    does it return ``ingest_in_progress`` (Aldeia-IT/aldeia-box#1483 D2). ``0``
    tries once. Negative or non-numeric values fall back to the default.
    """
    raw = os.environ.get("WIKI_INGEST_LOCK_WAIT_S")
    if raw is None:
        return DEFAULT_WIKI_INGEST_LOCK_WAIT_S
    try:
        val = float(raw)
    except (ValueError, TypeError):
        return DEFAULT_WIKI_INGEST_LOCK_WAIT_S
    if not math.isfinite(val) or val < 0:
        return DEFAULT_WIKI_INGEST_LOCK_WAIT_S
    return val


def extract_output_tokens() -> int:
    """Resolve WIKI_EXTRACT_OUTPUT_TOKENS — the extraction output budget (default 4096).

    Sent as ``num_predict`` on every extraction-family call; ``num_ctx`` is
    ``extract_max_input_tokens() + extract_output_tokens()``. Non-numeric or
    non-positive values fall back to the default.
    """
    return _positive_int(
        "WIKI_EXTRACT_OUTPUT_TOKENS", DEFAULT_WIKI_EXTRACT_OUTPUT_TOKENS
    )


def index_threshold() -> int:
    """Resolve WIKI_INDEX_THRESHOLD — Tier-1/Tier-2 object-count flip (default 200)."""
    return _positive_int("WIKI_INDEX_THRESHOLD", DEFAULT_WIKI_INDEX_THRESHOLD)


def file_back_min_sources() -> int:
    """Resolve WIKI_FILE_BACK_MIN_SOURCES — file-back source-count gate (default 3)."""
    return _positive_int(
        "WIKI_FILE_BACK_MIN_SOURCES", DEFAULT_WIKI_FILE_BACK_MIN_SOURCES
    )


def file_back_min_words() -> int:
    """Resolve WIKI_FILE_BACK_MIN_WORDS — file-back answer-length gate (default 100)."""
    return _positive_int(
        "WIKI_FILE_BACK_MIN_WORDS", DEFAULT_WIKI_FILE_BACK_MIN_WORDS
    )


def synth_max_input_tokens() -> int:
    """Resolve WIKI_SYNTH_MAX_INPUT_TOKENS — total synthesis context cap.

    Defaults to ``extract_max_input_tokens()`` (8192) when unset/invalid.
    """
    return _positive_int("WIKI_SYNTH_MAX_INPUT_TOKENS", extract_max_input_tokens())


def synth_max_objects() -> int:
    """Resolve WIKI_SYNTH_MAX_OBJECTS — max objects in synthesis context (default 24)."""
    return _positive_int("WIKI_SYNTH_MAX_OBJECTS", DEFAULT_WIKI_SYNTH_MAX_OBJECTS)


def synth_max_object_tokens() -> int:
    """Resolve WIKI_SYNTH_MAX_OBJECT_TOKENS — per-object token cap (default 1024)."""
    return _positive_int(
        "WIKI_SYNTH_MAX_OBJECT_TOKENS", DEFAULT_WIKI_SYNTH_MAX_OBJECT_TOKENS
    )


def query_max_neighbors() -> int:
    """Resolve WIKI_QUERY_MAX_NEIGHBORS — global cap on distinct neighbour ids
    fetched per query (default 16). Applied after seed-dedup, before fetch loop.
    Rejects 0/negative (SF10 _positive_int guard)."""
    return _positive_int(
        "WIKI_QUERY_MAX_NEIGHBORS", DEFAULT_WIKI_QUERY_MAX_NEIGHBORS
    )


def lock_dir() -> str:
    """Resolve WIKI_LOCK_DIR from the environment at call time.

    Falls back to the default under ~/.local/share when unset.
    """
    return os.environ.get("WIKI_LOCK_DIR", DEFAULT_WIKI_LOCK_DIR)


def extract_model() -> str:
    """Resolve WIKI_EXTRACT_MODEL (placeholder for v0.3.0 extraction)."""
    return os.environ.get("WIKI_EXTRACT_MODEL", DEFAULT_WIKI_EXTRACT_MODEL)


def extract_timeout() -> float:
    """Resolve WIKI_EXTRACT_TIMEOUT — the read timeout (seconds) of the streamed
    extraction model call.

    Extraction calls stream their answer, so this is the longest silence allowed
    before the first chunk (queue wait, model load, prompt evaluation) and between
    chunks; a long generation that keeps streaming never trips it. Defaults to
    600s (10 min). Lower it for quicker failure on a hung endpoint. Non-numeric or
    non-positive values fall back to the default.
    """
    raw = os.environ.get("WIKI_EXTRACT_TIMEOUT")
    if raw is None:
        return DEFAULT_WIKI_EXTRACT_TIMEOUT
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return DEFAULT_WIKI_EXTRACT_TIMEOUT
    return val if val > 0 else DEFAULT_WIKI_EXTRACT_TIMEOUT


def extract_think() -> bool:
    """Resolve WIKI_EXTRACT_THINK — whether the extraction model emits reasoning
    ("thinking") tokens.

    Defaults to False so a thinking-capable model (e.g. qwen3.5-mlx) runs terse
    for extraction. Accepts 1/true/yes/on (case-insensitive) to enable.
    """
    raw = os.environ.get("WIKI_EXTRACT_THINK")
    if raw is None:
        return DEFAULT_WIKI_EXTRACT_THINK
    return raw.strip().lower() in ("1", "true", "yes", "on")


LLM_APIS = ("ollama", "openai")


def llm_api() -> str:
    """Resolve WIKI_LLM_API — the wire protocol of extraction and synthesis calls.

    ``ollama`` (default) uses Ollama's native ``/api/generate`` and ``/api/chat``.
    ``openai`` uses ``/v1/chat/completions``, which llama-server and Ollama both
    serve. An unknown value raises ``ValueError`` rather than falling back: the
    native protocol sent to an OpenAI-only server fails as a misleading 404.
    """
    raw = (os.environ.get("WIKI_LLM_API") or "ollama").strip().lower()
    if raw not in LLM_APIS:
        raise ValueError(f"Unsupported WIKI_LLM_API={raw!r}. Supported: {list(LLM_APIS)}")
    return raw


def llm_slot() -> int | None:
    """Resolve WIKI_LLM_SLOT — the llama-server slot (``id_slot``) for ``openai`` calls.

    Unset or blank sends no ``id_slot``, and the server picks a slot. A server
    shared with an interactive client can reserve a slot for it by pinning every
    other caller elsewhere. A non-integer raises ``ValueError``.
    """
    raw = (os.environ.get("WIKI_LLM_SLOT") or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        raise ValueError(f"WIKI_LLM_SLOT must be an integer, got {raw!r}") from None


def log_level() -> str:
    """Resolve WIKI_LOG_LEVEL from the environment at call time."""
    return os.environ.get("WIKI_LOG_LEVEL", DEFAULT_WIKI_LOG_LEVEL)


# --- Alias adjudication (v0.7.3): resolve_entity Step 3 LLM entity merge --------
# Default OFF: the package default extraction model (a small model) tends to
# over-merge distinct entities ("Gnosis Safe" → "Gnosis"), so the feature must be
# explicitly enabled. When enabled, only a VETTED model may run it — an unvetted
# model + adjudication-on fails LOUD (a [CONFIG ERROR]) rather than silently
# corrupting the graph. There is no force flag: extend the vetted list via
# WIKI_ALIAS_VETTED_MODELS (comma-separated prefixes) — adding your model IS the
# override.
DEFAULT_WIKI_ALIAS_ADJUDICATION = False
_DEFAULT_VETTED_ADJUDICATION_PREFIXES = ("qwen3.5-mlx",)


def alias_adjudication_enabled() -> bool:
    """Resolve WIKI_ALIAS_ADJUDICATION — whether resolve_entity Step 3 (LLM alias
    merge) is active. Defaults to OFF; accepts 1/true/yes/on (case-insensitive)."""
    raw = os.environ.get("WIKI_ALIAS_ADJUDICATION")
    if raw is None:
        return DEFAULT_WIKI_ALIAS_ADJUDICATION
    return raw.strip().lower() in ("1", "true", "yes", "on")


def vetted_adjudication_prefixes() -> tuple[str, ...]:
    """Vetted extraction-model prefixes for alias adjudication: the built-in
    defaults UNION any comma-separated prefixes in WIKI_ALIAS_VETTED_MODELS."""
    extra = os.environ.get("WIKI_ALIAS_VETTED_MODELS", "")
    extras = tuple(p.strip() for p in extra.split(",") if p.strip())
    return _DEFAULT_VETTED_ADJUDICATION_PREFIXES + extras


def adjudication_model_vetted(model: str | None = None) -> bool:
    """True if the (resolved) extraction model matches a vetted prefix."""
    m = model if model is not None else extract_model()
    return any(m.startswith(p) for p in vetted_adjudication_prefixes())


def alias_adjudication_active() -> bool:
    """True when adjudication should actually run: enabled AND a vetted model."""
    return alias_adjudication_enabled() and adjudication_model_vetted()


def alias_adjudication_config_error() -> str | None:
    """The loud fail-safe: a ``[CONFIG ERROR]`` message when adjudication is
    enabled but the model is NOT vetted, else None. Checked at ingest/remember
    entry so the run aborts before any object is created."""
    if alias_adjudication_enabled() and not adjudication_model_vetted():
        return (
            "[CONFIG ERROR] alias_adjudication_unvetted_model: "
            f"WIKI_ALIAS_ADJUDICATION is on but the extraction model "
            f"'{extract_model()}' is not vetted for alias merging (a small model "
            "over-merges distinct entities). Add its prefix to "
            "WIKI_ALIAS_VETTED_MODELS, switch to a vetted model (one of: "
            f"{', '.join(vetted_adjudication_prefixes())}), or set "
            "WIKI_ALIAS_ADJUDICATION=off."
        )
    return None


def fetch_extra_ports() -> list[int]:
    """Resolve WIKI_FETCH_EXTRA_PORTS — a comma-separated list of extra ports.

    Returns an empty list when unset or empty. Non-integer entries are skipped.
    """
    raw = os.environ.get("WIKI_FETCH_EXTRA_PORTS", "")
    ports: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ports.append(int(part))
        except ValueError:
            continue
    return ports


def refuse_identifier_names_spaces() -> frozenset[str]:
    """Resolve WIKI_REFUSE_IDENTIFIER_NAMES_SPACES — comma-separated space IDs.

    An optional per-space naming policy (Aldeia-IT/aldeia-box#1426 D5): in a
    listed space, model-extracted names that ``is_identifier_like_name``
    (snake_case labels, kebab slugs, URL-likes, file paths) are refused instead
    of becoming objects. Example: a genealogy space where names are proper names
    such as apelidos, so keys and labels never become objects. Elsewhere such
    names are kept (a tool's docs space legitimately has ``wiki_query``).
    Entries are stripped and empty entries dropped; read at call time. A set,
    non-empty variable wins; otherwise the per-space config file decides
    (``space_settings``, ``refuse_identifier_names = true``).

    Returns:
        The opted-in space IDs; an empty set when neither is set, so by default
        nothing is refused in any space.
    """
    return space_settings.spaces_with("refuse_identifier_names")


def strip_name_titles_spaces() -> frozenset[str]:
    """Resolve WIKI_STRIP_NAME_TITLES_SPACES — comma-separated space IDs.

    An optional per-space naming policy (Aldeia-IT/aldeia-box#1430 N1): in a
    listed space, ingest and remember drop one leading title word
    (``NAME_TIER_TITLE_WORDS``: "Mestre Bimba" becomes "Bimba") before they
    resolve or create an object, so a person has one object under the bare name.
    Elsewhere names are kept as written. Entries are stripped and empty entries
    dropped; read at call time. A set, non-empty variable wins; otherwise the
    per-space config file decides (``space_settings``, ``strip_name_titles =
    true``).

    Returns:
        The opted-in space IDs; an empty set when neither is set, so by default
        no space strips titles.
    """
    return space_settings.spaces_with("strip_name_titles")


def file_back_default(space_id: str) -> bool | None:
    """Resolve the space's ``file_back_default`` from the per-space config file.

    Returns:
        ``False`` when the space never files back by default; ``None`` when the
        gate decides (setting unset or ``"gate"``). No environment override.
    """
    return space_settings.file_back_default(space_id)


def lock_dir_path() -> Path:
    """Convenience: WIKI_LOCK_DIR resolved to a pathlib.Path at call time."""
    return Path(lock_dir())


def worklog_dir() -> str:
    """Resolve WIKI_WORKLOG_DIR from the environment at call time.

    Falls back to the default under ~/.local/share when unset. Resolved per-call
    (not cached) so tests can monkeypatch ``WIKI_WORKLOG_DIR``.
    """
    return os.environ.get("WIKI_WORKLOG_DIR", DEFAULT_WIKI_WORKLOG_DIR)
