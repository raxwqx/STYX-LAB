"""Offline CSP X-Ray: browser-style policy matching, probes and audit.

This module answers the browser's question for a concrete request: would the
policy allow or block it, which directive governs it, and why? It also grades
a policy against a deterministic set of attack and compatibility probes.

It is local and pure: it uses only the standard library and performs no
network requests. Matching follows the CSP Level 3 source-list model
(``'self'``, ``*``, scheme sources, host sources, nonces, hashes,
``'strict-dynamic'`` and fallback chains) closely enough to teach and review
policies. It is not a browser engine.
"""

from __future__ import annotations

import base64
import binascii
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlsplit

from lab import __version__
from lab.headers import SEVERITY_RANK, meets_threshold, summarize

DEFAULT_ORIGIN = "http://127.0.0.1:8766"
CSP_HEADER = "Content-Security-Policy"

NETWORK_SCHEMES = frozenset({"http", "https", "ws", "wss", "ftp"})
DEFAULT_PORTS = {
    "http": 80,
    "https": 443,
    "ws": 80,
    "wss": 443,
    "ftp": 21,
}

# action -> directive fallback chain. base-uri, form-action and
# frame-ancestors intentionally do not fall back to default-src.
DIRECTIVE_FALLBACKS = {
    "script": ("script-src-elem", "script-src", "default-src"),
    "script-inline": ("script-src-elem", "script-src", "default-src"),
    "script-eval": ("script-src", "default-src"),
    "style": ("style-src-elem", "style-src", "default-src"),
    "style-inline": ("style-src-elem", "style-src", "default-src"),
    "worker": ("worker-src", "child-src", "script-src", "default-src"),
    "frame": ("frame-src", "child-src", "default-src"),
    "object": ("object-src", "default-src"),
    "img": ("img-src", "default-src"),
    "connect": ("connect-src", "default-src"),
    "font": ("font-src", "default-src"),
    "media": ("media-src", "default-src"),
    "manifest": ("manifest-src", "default-src"),
    "base": ("base-uri",),
    "form": ("form-action",),
    "frame-ancestors": ("frame-ancestors",),
}

ACTIONS = tuple(DIRECTIVE_FALLBACKS)
VALUE_REQUIRED_ACTIONS = frozenset(
    action for action in ACTIONS if action not in ("script-inline", "style-inline", "script-eval")
)

# Lightweight CSP3 scheme-part matching.
_UPGRADES = {
    "http": {"http", "https"},
    "https": {"https"},
    "ws": {"ws", "wss", "http", "https"},
    "wss": {"wss", "https"},
}

_HASH_ALGORITHMS = ("sha256", "sha384", "sha512")
_BASE64_RE = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")


def _scheme_part_match(scheme_part, scheme):
    scheme_part = str(scheme_part).lower()
    scheme = str(scheme).lower()
    if scheme_part == scheme:
        return True
    return scheme in _UPGRADES.get(scheme_part, set())


def normalize_origin(origin=DEFAULT_ORIGIN):
    """Validate an origin and return ``scheme://host[:port]`` without a path."""
    if not isinstance(origin, str) or not origin.strip():
        raise ValueError("Origin must include a scheme and host, for example http://127.0.0.1:8766.")
    parts = urlsplit(origin.strip())
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(
            "Origin must be an http(s) URL with a host, for example http://127.0.0.1:8766."
        )
    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError(f"Invalid origin port: {origin!r}.") from exc
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    if port is None or port == DEFAULT_PORTS[scheme]:
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


def parse_policy(policy):
    """Parse a CSP string into ``{directive: [sources]}``.

    Directive names are lower-cased. As in browsers, the first occurrence of
    a duplicated directive wins and later copies are ignored.
    """
    directives, _duplicates = _parse_policy_details(policy)
    return directives


def _parse_policy_details(policy):
    if policy is not None and not isinstance(policy, str):
        raise ValueError("CSP policy must be text or None.")
    directives = {}
    duplicates = []
    if not policy:
        return directives, duplicates
    for part in policy.split(";"):
        tokens = part.split()
        if not tokens:
            continue
        name = tokens[0].lower()
        sources = tokens[1:]
        if name in directives:
            duplicates.append((name, sources))
            continue
        directives[name] = sources
    return directives, duplicates


def _effective_port(parts):
    try:
        port = parts.port
    except ValueError:
        return None
    if port is not None:
        return port
    return DEFAULT_PORTS.get((parts.scheme or "").lower())


def _same_origin(url_parts, origin_parts):
    if not url_parts.hostname or not origin_parts.hostname:
        return False
    return (
        (url_parts.scheme or "").lower() == (origin_parts.scheme or "").lower()
        and url_parts.hostname.lower() == origin_parts.hostname.lower()
        and _effective_port(url_parts) == _effective_port(origin_parts)
    )


def _parse_host_source(token):
    """Split a host-source token into scheme/host/port/path, or ``None``."""
    scheme = None
    rest = token
    if "://" in rest:
        scheme, rest = rest.split("://", 1)
        scheme = scheme.lower()
        if scheme == "*":
            return None
    if "/" in rest:
        host_port, path_tail = rest.split("/", 1)
        path = "/" + path_tail
    else:
        host_port, path = rest, None

    if host_port.startswith("["):
        end = host_port.find("]")
        if end == -1:
            return None
        host = host_port[1:end]
        remainder = host_port[end + 1:]
        if remainder.startswith(":"):
            port = remainder[1:]
        elif remainder:
            return None
        else:
            port = None
    elif ":" in host_port:
        host, port = host_port.rsplit(":", 1)
    else:
        host, port = host_port, None

    if not host:
        return None
    if port is not None and port != "*" and not port.isdigit():
        return None
    return {
        "scheme": scheme,
        "host": host.lower(),
        "port": port,
        "path": path,
    }


def _host_matches(pattern, hostname):
    hostname = hostname.lower()
    if pattern == "*":
        return True
    if pattern.startswith("*."):
        suffix = pattern[2:]
        return hostname.endswith("." + suffix) and hostname != suffix
    return hostname == pattern


def _source_matches_url(token, url_parts, origin_parts):
    if token == "*":
        scheme = (url_parts.scheme or "").lower()
        return scheme in NETWORK_SCHEMES or scheme == (origin_parts.scheme or "").lower()

    if token.startswith("'"):
        if token.endswith("'") and token.lower() == "'self'":
            return _same_origin(url_parts, origin_parts)
        return False

    if token.endswith(":") and "://" not in token:
        if len(token) <= 1:
            return False
        return _scheme_part_match(token[:-1], url_parts.scheme or "")

    parsed = _parse_host_source(token)
    if parsed is None or not url_parts.hostname:
        return False

    source_scheme = parsed["scheme"] or (origin_parts.scheme or "").lower()
    if not _scheme_part_match(source_scheme, url_parts.scheme or ""):
        return False

    if not _host_matches(parsed["host"], url_parts.hostname):
        return False

    port_part = parsed["port"]
    if port_part is None:
        url_port = _effective_port(url_parts)
        if url_port is None or url_port != DEFAULT_PORTS.get((url_parts.scheme or "").lower()):
            return False
    elif port_part == "*":
        pass
    else:
        if _effective_port(url_parts) != int(port_part):
            return False

    path_part = parsed["path"]
    if path_part is not None:
        url_path = url_parts.path or "/"
        if path_part.endswith("/"):
            if not url_path.startswith(path_part):
                return False
        elif url_path != path_part:
            return False

    return True


def _normalize_hash(value):
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) >= 2 and text[0] == "'" and text[-1] == "'":
        text = text[1:-1]
    if "-" not in text:
        return None
    algorithm, digest = text.split("-", 1)
    algorithm = algorithm.lower()
    if algorithm not in _HASH_ALGORITHMS or not digest:
        return None
    return f"{algorithm}-{digest}"


def _matching_nonce(tokens, nonce):
    if not isinstance(nonce, str) or not nonce:
        return None
    for token in tokens:
        if len(token) >= 3 and token[0] == "'" and token[-1] == "'":
            inner = token[1:-1]
            if inner[:6].lower() == "nonce-" and inner[6:] == nonce:
                return token
    return None


def _matching_hash(tokens, hash_value):
    wanted = _normalize_hash(hash_value)
    if wanted is None:
        return None
    for token in tokens:
        if len(token) >= 3 and token[0] == "'" and token[-1] == "'":
            if _normalize_hash(token[1:-1]) == wanted:
                return token
    return None


def _has_nonce_or_hash(tokens):
    for token in tokens:
        if len(token) >= 3 and token[0] == "'" and token[-1] == "'":
            inner = token[1:-1].lower()
            if inner.startswith("nonce-") or any(
                inner.startswith(algorithm + "-") for algorithm in _HASH_ALGORITHMS
            ):
                return True
    return False


def _resolve_url(value, origin):
    text = str(value).strip()
    if not text:
        raise ValueError("A URL value is required.")
    try:
        resolved = urljoin(origin + "/", text)
        parts = urlsplit(resolved)
        parts.port
    except ValueError as exc:
        raise ValueError(f"Invalid URL: {value!r}.") from exc
    if not parts.scheme:
        raise ValueError(f"Invalid URL: {value!r}.")
    return resolved, parts


def check(
    policy,
    action,
    value=None,
    *,
    origin=DEFAULT_ORIGIN,
    nonce=None,
    hash_value=None,
    trusted=False,
):
    """Evaluate one request against *policy*.

    ``action`` is one of :data:`ACTIONS`. ``value`` is a URL for URL-based
    actions and may be a path relative to *origin*. ``nonce`` and
    ``hash_value`` simulate attributes on the element; ``trusted=True``
    simulates a non-parser-inserted script allowed by ``'strict-dynamic'``.
    """
    if action not in DIRECTIVE_FALLBACKS:
        raise ValueError(
            "Unknown action: " + str(action) + ". Choose one of: " + ", ".join(ACTIONS) + "."
        )
    normalized_origin = normalize_origin(origin)
    origin_parts = urlsplit(normalized_origin)
    directives, _duplicates = _parse_policy_details(policy)

    chain = DIRECTIVE_FALLBACKS[action]
    governing = next((name for name in chain if name in directives), None)
    result = {
        "action": action,
        "value": value,
        "allowed": False,
        "directive": governing,
        "source": None,
        "reason": "",
        "explanation": "",
        "ignored": [],
    }

    if governing is None:
        chain_text = " or ".join(chain)
        result.update(
            allowed=True,
            reason="unrestricted",
            explanation=(
                f"allowed: no {chain_text} directive is present, so the request is unrestricted."
            ),
        )
        return result

    tokens = directives[governing]
    lower_tokens = [token.lower() for token in tokens]
    if not tokens:
        result.update(
            reason="empty-source-list",
            explanation=f"blocked by {governing}: the directive has an empty source list.",
        )
        return result

    if action in ("script-inline", "style-inline"):
        is_script = action == "script-inline"
        nonce_token = _matching_nonce(tokens, nonce)
        if nonce_token is not None:
            result.update(
                allowed=True,
                source=nonce_token,
                reason="nonce",
                explanation=f"allowed by {governing}: the request carries a matching nonce {nonce_token}.",
            )
            return result
        hash_token = _matching_hash(tokens, hash_value)
        if hash_token is not None:
            result.update(
                allowed=True,
                source=hash_token,
                reason="hash",
                explanation=f"allowed by {governing}: the request carries a matching hash {hash_token}.",
            )
            return result
        if "'unsafe-inline'" in lower_tokens:
            blockers = []
            if _has_nonce_or_hash(tokens):
                blockers.append("a nonce or hash is present in the directive")
            if is_script and "'strict-dynamic'" in lower_tokens:
                blockers.append("'strict-dynamic' is present in the directive")
            if blockers:
                why = " and ".join(blockers)
                result.update(
                    reason="unsafe-inline-ignored",
                    ignored=["'unsafe-inline'"],
                    explanation=(
                        f"blocked by {governing}: 'unsafe-inline' is ignored because {why}."
                    ),
                )
                return result
            result.update(
                allowed=True,
                source="'unsafe-inline'",
                reason="unsafe-inline",
                explanation=f"allowed by {governing}: 'unsafe-inline' permits this inline request.",
            )
            return result
        result.update(
            reason="blocked-by-source-list",
            explanation=(
                f"blocked by {governing}: no nonce, matching hash, or 'unsafe-inline' "
                "permits this inline request."
            ),
        )
        return result

    if action == "script-eval":
        if "'unsafe-eval'" in lower_tokens:
            result.update(
                allowed=True,
                source="'unsafe-eval'",
                reason="unsafe-eval",
                explanation=f"allowed by {governing}: 'unsafe-eval' permits dynamic evaluation.",
            )
        else:
            result.update(
                reason="blocked-by-source-list",
                explanation=f"blocked by {governing}: eval() requires 'unsafe-eval'.",
            )
        return result

    if value is None or str(value).strip() == "":
        raise ValueError(f"Action {action!r} requires a URL value.")
    url, url_parts = _resolve_url(value, normalized_origin)
    result["value"] = value

    if action in ("script", "style"):
        nonce_token = _matching_nonce(tokens, nonce)
        if nonce_token is not None:
            result.update(
                allowed=True,
                source=nonce_token,
                reason="nonce",
                explanation=f"allowed by {governing}: the element carries a matching nonce {nonce_token}.",
            )
            return result
        hash_token = _matching_hash(tokens, hash_value)
        if hash_token is not None:
            result.update(
                allowed=True,
                source=hash_token,
                reason="hash",
                explanation=f"allowed by {governing}: the element carries a matching hash {hash_token}.",
            )
            return result
        if action == "script" and "'strict-dynamic'" in lower_tokens:
            if trusted:
                result.update(
                    allowed=True,
                    source="'strict-dynamic'",
                    reason="strict-dynamic",
                    explanation=(
                        f"allowed by {governing}: 'strict-dynamic' trusts this script request."
                    ),
                )
            else:
                result.update(
                    reason="strict-dynamic",
                    explanation=(
                        f"blocked by {governing}: 'strict-dynamic' ignores host, scheme and "
                        "'self' sources for parser-inserted scripts."
                    ),
                )
            return result

    for token in tokens:
        if _source_matches_url(token, url_parts, origin_parts):
            result.update(
                allowed=True,
                source=token,
                reason="source-match",
                explanation=f"allowed by {governing}: {url} matches {token}.",
            )
            return result

    result.update(
        reason="blocked-by-source-list",
        explanation=(
            f"blocked by {governing}: {url} does not match any source in "
            + (" ".join(tokens))
            + "."
        ),
    )
    return result


# ---------------------------------------------------------------------------
# Deterministic probes
# ---------------------------------------------------------------------------

PROBES = (
    {
        "id": "inline-script",
        "category": "attack",
        "action": "script-inline",
        "value": None,
        "title": "Inline script",
        "request": "<script>alert(1)</script>",
    },
    {
        "id": "eval",
        "category": "attack",
        "action": "script-eval",
        "value": None,
        "title": "Dynamic eval()",
        "request": "eval('code')",
    },
    {
        "id": "remote-script",
        "category": "attack",
        "action": "script",
        "value": "https://evil.example/xss.js",
        "title": "Remote attacker script",
        "request": "https://evil.example/xss.js",
    },
    {
        "id": "data-script",
        "category": "attack",
        "action": "script",
        "value": "data:text/javascript,alert(1)",
        "title": "data: script",
        "request": "data:text/javascript,alert(1)",
    },
    {
        "id": "inline-style",
        "category": "attack",
        "action": "style-inline",
        "value": None,
        "title": "Inline style",
        "request": '<div style="...">',
    },
    {
        "id": "exfil-connect",
        "category": "attack",
        "action": "connect",
        "value": "https://evil.example/collect",
        "title": "Exfiltration fetch",
        "request": "https://evil.example/collect",
    },
    {
        "id": "evil-iframe",
        "category": "attack",
        "action": "frame",
        "value": "https://evil.example/frame",
        "title": "Embedded frame",
        "request": "https://evil.example/frame",
    },
    {
        "id": "base-hijack",
        "category": "attack",
        "action": "base",
        "value": "https://evil.example/",
        "title": "Injected <base>",
        "request": "<base href='https://evil.example/'>",
    },
    {
        "id": "self-script",
        "category": "compat",
        "action": "script",
        "value": "/app.js",
        "title": "Same-origin script",
        "request": "/app.js",
    },
    {
        "id": "self-connect",
        "category": "compat",
        "action": "connect",
        "value": "/api/headers",
        "title": "Same-origin API",
        "request": "/api/headers",
    },
    {
        "id": "cdn-image",
        "category": "compat",
        "action": "img",
        "value": "https://images.example/logo.png",
        "title": "Third-party image",
        "request": "https://images.example/logo.png",
    },
    {
        "id": "data-image",
        "category": "compat",
        "action": "img",
        "value": "data:image/png;base64,iVBORw0KGgo=",
        "title": "Inline data: image",
        "request": "data:image/png;base64,...",
    },
)


def _finding(identifier, severity, directive, message, remediation):
    return {
        "id": identifier,
        "severity": severity,
        "directive": directive,
        "message": message,
        "remediation": remediation,
    }


def _effective_sources(directives, names):
    for name in names:
        if name in directives:
            return name, directives[name]
    return None, []


def _nonce_values(tokens):
    values = []
    for token in tokens:
        if len(token) >= 9 and token[0] == "'" and token[-1] == "'":
            inner = token[1:-1]
            if inner[:6].lower() == "nonce-":
                values.append(inner[6:])
    return values


def _audit(policy, origin=DEFAULT_ORIGIN):
    del origin  # audit is policy-shape based; kept in the signature for symmetry
    directives, duplicates = _parse_policy_details(policy)
    findings = []

    if not directives:
        findings.append(
            _finding(
                "xray-no-policy",
                "HIGH",
                CSP_HEADER,
                "No Content-Security-Policy restricts this origin; every request is allowed.",
                "Start with a restrictive default-src such as default-src 'self'.",
            )
        )
        return findings

    for name, _sources in duplicates:
        findings.append(
            _finding(
                "xray-duplicate-directive",
                "LOW",
                name,
                f"Directive {name!r} appears more than once; browsers ignore later copies.",
                "Keep a single copy of each directive.",
            )
        )

    if "default-src" not in directives:
        findings.append(
            _finding(
                "xray-no-default-src",
                "MEDIUM",
                "default-src",
                "default-src is missing; directives without explicit rules are unrestricted.",
                "Add a restrictive default-src such as default-src 'self'.",
            )
        )

    script_name, script_tokens = _effective_sources(directives, ("script-src", "default-src"))
    style_name, style_tokens = _effective_sources(directives, ("style-src", "default-src"))
    script_lower = [token.lower() for token in script_tokens]
    style_lower = [token.lower() for token in style_tokens]

    contexts = {}
    if "'unsafe-inline'" in script_lower and script_name is not None:
        contexts.setdefault(script_name, [False, False])[0] = True
    if "'unsafe-inline'" in style_lower and style_name is not None:
        contexts.setdefault(style_name, [False, False])[1] = True
    for name, (allows_scripts, allows_styles) in contexts.items():
        tokens = directives.get(name, [])
        lower = [token.lower() for token in tokens]
        what = []
        if allows_scripts:
            what.append("scripts")
        if allows_styles:
            what.append("styles")
        if not what:
            continue
        ignored = _has_nonce_or_hash(tokens) or (
            "'strict-dynamic'" in lower and allows_scripts
        )
        subject = " and ".join(what)
        if ignored:
            findings.append(
                _finding(
                    "xray-unsafe-inline-ignored",
                    "INFO",
                    name,
                    f"'unsafe-inline' in {name} is ignored by modern browsers because a "
                    "nonce, hash or 'strict-dynamic' is present.",
                    "Remove 'unsafe-inline' so the policy states its intent clearly.",
                )
            )
        else:
            findings.append(
                _finding(
                    "xray-unsafe-inline",
                    "MEDIUM",
                    name,
                    f"'unsafe-inline' in {name} permits inline {subject}.",
                    "Use nonces or hashes instead of 'unsafe-inline'.",
                )
            )

    if "'unsafe-eval'" in script_lower:
        findings.append(
            _finding(
                "xray-unsafe-eval",
                "MEDIUM",
                script_name,
                f"'unsafe-eval' in {script_name} permits eval() and dynamic code generation.",
                "Remove 'unsafe-eval' and refactor code that relies on dynamic evaluation.",
            )
        )

    wildcard_directives = sorted(
        name for name, tokens in directives.items() if "*" in tokens
    )
    if wildcard_directives:
        findings.append(
            _finding(
                "xray-wildcard",
                "HIGH",
                ", ".join(wildcard_directives),
                "Wildcard source (*) is allowed in " + ", ".join(wildcard_directives) + ".",
                "Replace wildcard sources with explicit origins or 'self'.",
            )
        )

    insecure_directives = []
    for name, tokens in directives.items():
        for token in tokens:
            if token.startswith("'"):
                continue
            lower = token.lower()
            host_source = _parse_host_source(token)
            if lower == "http:" or (host_source and host_source["scheme"] == "http"):
                insecure_directives.append(name)
                break
    if insecure_directives:
        findings.append(
            _finding(
                "xray-insecure-source",
                "MEDIUM",
                ", ".join(sorted(set(insecure_directives))),
                "Policy allows plaintext HTTP sources in "
                + ", ".join(sorted(set(insecure_directives)))
                + ".",
                "Use HTTPS sources so the policy cannot be bypassed or leaked in transit.",
            )
        )

    data_scripts = "data:" in script_lower
    blob_scripts = "blob:" in script_lower
    if data_scripts:
        findings.append(
            _finding(
                "xray-data-script",
                "HIGH",
                script_name,
                f"{script_name} allows scripts from data: URIs.",
                "Remove data: from script sources; data: can carry inline code past source rules.",
            )
        )
    if blob_scripts:
        findings.append(
            _finding(
                "xray-blob-script",
                "MEDIUM",
                script_name,
                f"{script_name} allows scripts from blob: URIs.",
                "Restrict blob: script sources; combine with 'strict-dynamic' and nonces if needed.",
            )
        )

    if "frame-ancestors" not in directives:
        findings.append(
            _finding(
                "xray-frame-ancestors-missing",
                "LOW",
                "frame-ancestors",
                "frame-ancestors is missing; clickjacking protection relies on other headers.",
                "Add frame-ancestors 'none' or an explicit list of trusted parents.",
            )
        )
    if "base-uri" not in directives:
        findings.append(
            _finding(
                "xray-base-uri-missing",
                "LOW",
                "base-uri",
                "base-uri is not restricted; injected <base> tags can redirect relative URLs.",
                "Add base-uri 'self' or base-uri 'none'.",
            )
        )

    for name, tokens in directives.items():
        lower = [token.lower() for token in tokens]
        if "'none'" in lower and len(tokens) > 1:
            findings.append(
                _finding(
                    "xray-none-combined",
                    "LOW",
                    name,
                    f"{name} combines 'none' with other sources; 'none' is ignored.",
                    "Use 'none' alone, or remove it when other sources are present.",
                )
            )

    for name, tokens in directives.items():
        lower = [token.lower() for token in tokens]
        if "'strict-dynamic'" in lower and name in (
            "default-src",
            "script-src",
            "script-src-elem",
            "script-src-attr",
        ):
            ignored_tokens = [
                token
                for token in tokens
                if token.lower() != "'strict-dynamic'"
                and not (
                    token.startswith("'")
                    and (
                        token.lower().startswith("'nonce-")
                        or any(
                            token.lower().startswith("'" + algorithm + "-")
                            for algorithm in _HASH_ALGORITHMS
                        )
                    )
                )
            ]
            if ignored_tokens:
                findings.append(
                    _finding(
                        "xray-strict-dynamic-ignores-sources",
                        "INFO",
                        name,
                        f"{name} uses 'strict-dynamic'; host, scheme, 'self' and "
                        "'unsafe-inline' sources are ignored for scripts.",
                        "Keep nonces or hashes for the trusted scripts; remove stale host sources.",
                    )
                )

    for name, tokens in directives.items():
        for nonce in _nonce_values(tokens):
            if not nonce or not _BASE64_RE.match(nonce):
                findings.append(
                    _finding(
                        "xray-invalid-nonce",
                        "LOW",
                        name,
                        f"{name} contains a nonce that is not valid base64.",
                        "Generate nonces from at least 128 bits of cryptographic randomness.",
                    )
                )
                continue
            padded = nonce + "=" * (-len(nonce) % 4)
            try:
                decoded = base64.b64decode(padded, validate=True)
            except (ValueError, binascii.Error):
                decoded = b""
            if len(decoded) < 16:
                findings.append(
                    _finding(
                        "xray-short-nonce",
                        "LOW",
                        name,
                        f"{name} contains a nonce shorter than 128 bits.",
                        "Use at least 16 random bytes (128 bits) per response.",
                    )
                )
        if not tokens:
            findings.append(
                _finding(
                    "xray-empty-directive",
                    "INFO",
                    name,
                    f"{name} has an empty source list and blocks every request it governs.",
                    "Write the intended sources explicitly, or use 'none' for an intentional deny.",
                )
            )

    findings.sort(
        key=lambda item: (SEVERITY_RANK.get(item["severity"], 99), item["id"], item["directive"])
    )
    return findings


def _grade(blocked, total):
    if total <= 0:
        return "n/a"
    ratio = blocked / total
    if ratio >= 1:
        return "A+"
    if ratio >= 0.75:
        return "B"
    if ratio >= 0.5:
        return "C"
    if ratio >= 0.25:
        return "D"
    return "F"


def run_xray(policy, origin=DEFAULT_ORIGIN, probes=None, include_audit=True):
    """Evaluate *policy* against the attack/compatibility probes.

    Returns a JSON-safe evidence dictionary with probe decisions, a scoped
    grade based only on the attack probes, and policy audit findings.
    """
    if policy is not None and not isinstance(policy, str):
        raise ValueError("CSP policy must be text or None.")
    normalized_origin = normalize_origin(origin)
    directive_map, _duplicates = _parse_policy_details(policy)
    probe_defs = list(PROBES if probes is None else probes)

    results = []
    for probe in probe_defs:
        action = probe["action"]
        decision = check(
            policy,
            action,
            probe.get("value"),
            origin=normalized_origin,
        )
        entry = dict(probe)
        entry.update(decision)
        entry["verdict"] = "ALLOW" if decision["allowed"] else "BLOCK"
        results.append(entry)

    attack = [probe for probe in results if probe.get("category") == "attack"]
    compat = [probe for probe in results if probe.get("category") == "compat"]
    allowed = sum(1 for probe in results if probe["allowed"])
    attack_blocked = sum(1 for probe in attack if not probe["allowed"])
    compat_allowed = sum(1 for probe in compat if probe["allowed"])

    findings = _audit(policy, normalized_origin) if include_audit else []
    return {
        "schema_version": 1,
        "tool": "STYX-LAB",
        "version": __version__,
        "origin": normalized_origin,
        "policy": policy,
        "directives": directive_map,
        "probes": results,
        "summary": {
            "total": len(results),
            "allowed": allowed,
            "blocked": len(results) - allowed,
            "attack_total": len(attack),
            "attack_allowed": len(attack) - attack_blocked,
            "attack_blocked": attack_blocked,
            "compat_total": len(compat),
            "compat_allowed": compat_allowed,
            "compat_blocked": len(compat) - compat_allowed,
            "grade": _grade(attack_blocked, len(attack)),
        },
        "findings": findings,
        "finding_summary": summarize(findings),
    }


def _format_tokens(tokens):
    if not tokens:
        return "(empty)"
    return " ".join(tokens)


def format_result(result):
    """Render an X-Ray result as a readable terminal report."""
    lines = [
        f"STYX-LAB {result.get('version', __version__)} // CSP X-RAY",
        f"Policy: {result.get('policy') or '(no Content-Security-Policy)'}",
        f"Origin: {result.get('origin', DEFAULT_ORIGIN)}",
        "",
    ]
    headings = {
        "attack": "ATTACK PROBES",
        "compat": "COMPATIBILITY PROBES",
        "custom": "CUSTOM PROBES",
    }
    for category in ("attack", "compat", "custom"):
        probes = [probe for probe in result.get("probes", []) if probe.get("category") == category]
        if not probes:
            continue
        lines.append(headings[category])
        for probe in probes:
            verdict = probe.get("verdict", "ALLOW" if probe.get("allowed") else "BLOCK")
            lines.append(
                f"[{verdict}] {probe.get('id', 'probe')}: {probe.get('title', '')} "
                f"— {probe.get('request', probe.get('value', ''))}"
            )
            lines.append(f"        {probe.get('explanation', '')}")
        lines.append("")

    summary = result.get("summary", {})
    lines.append(
        f"Probes: {summary.get('blocked', 0)} blocked, {summary.get('allowed', 0)} allowed"
    )
    lines.append(
        f"Attack probes blocked: {summary.get('attack_blocked', 0)}/{summary.get('attack_total', 0)} "
        f"(grade {summary.get('grade', 'n/a')})"
    )
    findings = result.get("findings") or []
    lines.append(f"Policy audit findings: {len(findings)}")
    for finding in findings:
        lines.append(
            f"  [{finding.get('severity', 'INFO')}] {finding.get('id', 'finding')}: "
            f"{finding.get('message', '')}"
        )
    return "\n".join(lines)


def _probe_from_test(spec, index):
    text = str(spec).strip()
    if not text:
        raise ValueError("Empty --test value.")
    if ":" in text:
        action, value = text.split(":", 1)
        action = action.strip().lower()
        value = value.strip()
    else:
        action, value = text.lower(), None
    if action not in DIRECTIVE_FALLBACKS:
        raise ValueError(
            f"Unknown --test action: {action!r}. Choose one of: " + ", ".join(ACTIONS) + "."
        )
    if action in VALUE_REQUIRED_ACTIONS:
        if not value:
            raise ValueError(f"--test {action} requires a URL value, for example --test {action}:https://example.test/.")
    else:
        value = None
    return {
        "id": f"custom-{index}",
        "category": "custom",
        "action": action,
        "value": value,
        "title": action,
        "request": value or action,
    }


def _policy_from_profile(profile):
    from lab.web.security_headers_lab import PROFILE_HEADERS, PROFILES

    if profile not in PROFILES:
        raise ValueError("Profile must be one of: " + ", ".join(PROFILES) + ".")
    return PROFILE_HEADERS[profile].get(CSP_HEADER)


def _policy_from_report(path):
    from lab.web.security_headers_lab import PROFILE_HEADERS, PROFILES

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Report must be a JSON object with a CSP policy or profile.")
    xray_data = data.get("xray")
    if isinstance(xray_data, dict) and "policy" in xray_data:
        return xray_data.get("policy")
    profile = data.get("profile")
    if profile in PROFILES:
        return PROFILE_HEADERS[profile].get(CSP_HEADER)
    raise ValueError("Report does not contain a recognised CSP policy or profile.")


def main(argv=None):
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        prog="python3 -m lab.xray",
        description=(
            "Offline CSP X-Ray: simulate browser enforcement and audit a policy. "
            "No network requests are made."
        ),
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--policy", help="Content-Security-Policy header value to inspect.")
    source.add_argument("--policy-file", help="Read the policy text from a file.")
    source.add_argument("--profile", choices=("baseline", "secure", "weak"),
                        help="Use the CSP sent by a built-in lab profile.")
    source.add_argument("--report", help="Use the policy recorded in a JSON assessment report.")
    parser.add_argument(
        "--origin",
        default=DEFAULT_ORIGIN,
        help=f"Protected page origin used for 'self' and relative URLs (default: {DEFAULT_ORIGIN}).",
    )
    parser.add_argument(
        "--test",
        action="append",
        default=[],
        metavar="ACTION[:VALUE]",
        help=(
            "Evaluate a custom probe instead of the default matrix. Example: "
            "--test script:https://evil.example/x.js or --test script-inline. "
            "Actions: " + ", ".join(ACTIONS) + "."
        ),
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print JSON evidence.")
    parser.add_argument(
        "--fail-on",
        choices=("none", "low", "medium", "high", "critical"),
        default="none",
        help="Exit 1 when a policy audit finding meets this severity (default: none).",
    )
    args = parser.parse_args(argv)

    try:
        if args.policy is not None:
            policy = args.policy
        elif args.policy_file is not None:
            policy = Path(args.policy_file).read_text(encoding="utf-8").strip()
        elif args.profile is not None:
            policy = _policy_from_profile(args.profile)
        else:
            policy = _policy_from_report(args.report)
        custom_probes = (
            [_probe_from_test(spec, index + 1) for index, spec in enumerate(args.test)]
            if args.test
            else None
        )
        result = run_xray(policy, args.origin, probes=custom_probes)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))

    if args.as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(format_result(result))

    triggered = meets_threshold(result["findings"], args.fail_on)
    if triggered:
        sys.stdout.flush()  # keep stdout/stderr order when both are piped
        print(
            f"error: --fail-on {args.fail_on}: policy findings at or above "
            f"'{args.fail_on}' severity were detected",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
