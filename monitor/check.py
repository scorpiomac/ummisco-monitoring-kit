from __future__ import annotations

import hashlib
import logging
import re
import socket
import ssl
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import requests

from .alerts import Alert
from .state import StateStore

log = logging.getLogger("ummisco.check")


@dataclass
class CheckResult:
    alerts: list[Alert] = field(default_factory=list)
    ok: bool = True
    summary_lines: list[str] = field(default_factory=list)


def _urls(cfg: dict) -> list[str]:
    site = cfg.get("site", {})
    urls = list(site.get("urls") or [])
    if site.get("url") and site["url"] not in urls:
        urls.insert(0, site["url"])
    return urls


def _fetch(url: str, cfg: dict) -> tuple[requests.Response | None, float, str | None]:
    site = cfg.get("site", {})
    timeout = float(site.get("timeout_seconds", 20))
    headers = {"User-Agent": site.get("user_agent", "UMMISCO-Monitor/1.0")}
    try:
        r = requests.get(
            url,
            timeout=timeout,
            allow_redirects=bool(site.get("allow_redirects", True)),
            headers=headers,
        )
        latency_ms = r.elapsed.total_seconds() * 1000.0
        return r, latency_ms, None
    except requests.RequestException as exc:
        return None, 0.0, str(exc)


def _title(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def _ssl_expiry(url: str) -> datetime | None:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return None
    host = parsed.hostname
    if not host:
        return None
    port = parsed.port or 443
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=15) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as ssock:
            cert = ssock.getpeercert()
    not_after = cert.get("notAfter")
    if not not_after:
        return None
    # e.g. 'Jun 15 12:00:00 2026 GMT'
    return datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(
        tzinfo=timezone.utc
    )


def run_checks(cfg: dict, state: StateStore) -> CheckResult:
    result = CheckResult()
    site = cfg.get("site", {})
    site_name = site.get("name", "site")
    ok_status = set(site.get("ok_status") or [200])
    uptime_cfg = cfg.get("uptime", {})
    content_cfg = cfg.get("content", {})
    ssl_cfg = cfg.get("ssl", {})
    fail_threshold = int(uptime_cfg.get("fail_threshold", 2))
    max_latency = float(uptime_cfg.get("max_latency_ms", 8000))

    for url in _urls(cfg):
        log.info("Check %s", url)
        resp, latency_ms, err = _fetch(url, cfg)

        # --- Uptime ---
        if uptime_cfg.get("enabled", True):
            if err or resp is None or resp.status_code not in ok_status:
                count = state.bump_fail(url)
                msg = err or f"HTTP {getattr(resp, 'status_code', '?')}"
                result.summary_lines.append(f"DOWN {url}: {msg} (fails={count})")
                if count >= fail_threshold:
                    result.ok = False
                    result.alerts.append(
                        Alert(
                            level="critical",
                            kind="uptime",
                            title="Site indisponible",
                            body=f"{msg}\nÉchecs consécutifs: {count}",
                            url=url,
                        )
                    )
                continue
            state.reset_fail(url)
            result.summary_lines.append(
                f"UP {url}: HTTP {resp.status_code} en {latency_ms:.0f} ms"
            )
            if latency_ms > max_latency:
                result.alerts.append(
                    Alert(
                        level="warning",
                        kind="latency",
                        title="Latence élevée",
                        body=f"{latency_ms:.0f} ms > seuil {max_latency:.0f} ms",
                        url=url,
                    )
                )
        elif resp is None:
            result.summary_lines.append(f"SKIP uptime fail {url}: {err}")
            continue

        assert resp is not None
        # Forcer UTF-8 (WordPress) pour éviter le mojibake sur <title>
        encoding = resp.encoding if resp.encoding and resp.encoding.lower() != "iso-8859-1" else "utf-8"
        try:
            body = resp.content.decode(encoding, errors="replace")
        except LookupError:
            body = resp.content.decode("utf-8", errors="replace")
        digest = hashlib.sha256(body.encode("utf-8", errors="replace")).hexdigest()
        title = _title(body)

        # --- Contenu / défacement ---
        if content_cfg.get("enabled", True):
            ignore_case = bool(content_cfg.get("ignore_case", False))
            hay = body.lower() if ignore_case else body
            for needle in content_cfg.get("must_contain") or []:
                n = needle.lower() if ignore_case else needle
                if n not in hay:
                    result.ok = False
                    result.alerts.append(
                        Alert(
                            level="critical",
                            kind="content_missing",
                            title="Contenu attendu absent (défacement ?)",
                            body=f"Chaîne manquante: {needle!r}",
                            url=url,
                        )
                    )
            for pattern in content_cfg.get("must_not_match") or []:
                if re.search(pattern, body):
                    result.ok = False
                    result.alerts.append(
                        Alert(
                            level="critical",
                            kind="content_forbidden",
                            title="Pattern interdit détecté",
                            body=f"Regex: {pattern}",
                            url=url,
                        )
                    )

            baseline = state.get_baseline(url)
            expected = (content_cfg.get("expected_sha256") or "").strip() or baseline.get(
                "sha256", ""
            )
            if not expected:
                state.set_baseline(
                    url,
                    {
                        "sha256": digest,
                        "title": title,
                        "saved_at": datetime.now(timezone.utc).isoformat(),
                    },
                )
                result.summary_lines.append(
                    f"BASELINE enregistrée {url}: {digest[:16]}…"
                )
            else:
                if content_cfg.get("alert_on_hash_change", True) and digest != expected:
                    result.ok = False
                    result.alerts.append(
                        Alert(
                            level="critical",
                            kind="content_hash",
                            title="Empreinte HTML modifiée (défacement ?)",
                            body=(
                                f"Attendu: {expected[:32]}…\n"
                                f"Observé: {digest[:32]}…\n"
                                "Si changement légitime: "
                                "python -m monitor --reset-baseline"
                            ),
                            url=url,
                        )
                    )
                else:
                    result.summary_lines.append(f"HASH OK {url}: {digest[:16]}…")

            if content_cfg.get("watch_title", True) and baseline.get("title"):
                if title and title != baseline["title"]:
                    result.alerts.append(
                        Alert(
                            level="warning",
                            kind="title_change",
                            title="Balise <title> modifiée",
                            body=f"Avant: {baseline['title']!r}\nAprès: {title!r}",
                            url=url,
                        )
                    )

        # --- SSL (une fois par host, 1ère URL https) ---
        if ssl_cfg.get("enabled", True) and url.startswith("https://"):
            try:
                expiry = _ssl_expiry(url)
                if expiry:
                    days = (expiry - datetime.now(timezone.utc)).days
                    result.summary_lines.append(
                        f"SSL {urlparse(url).hostname}: expire dans {days} j ({expiry.date()})"
                    )
                    if days <= int(ssl_cfg.get("warn_days", 21)):
                        result.alerts.append(
                            Alert(
                                level="warning" if days > 7 else "critical",
                                kind="ssl",
                                title="Certificat SSL bientôt expiré",
                                body=f"Expire le {expiry.isoformat()} ({days} jours)",
                                url=url,
                            )
                        )
            except Exception as exc:
                result.alerts.append(
                    Alert(
                        level="warning",
                        kind="ssl",
                        title="Impossible de lire le certificat SSL",
                        body=str(exc),
                        url=url,
                    )
                )

    result.summary_lines.insert(0, f"[{site_name}] checks terminés")
    return result
