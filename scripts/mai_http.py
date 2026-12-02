"""Shared HTTP client for MAI schedule pages.

mai.ru:443 often refuses connections for ~50–100 ms bursts. On Windows
that shows up as WinError 10048/10061. Keep one opener (TLS reuse), retry
quickly on connect errors, and fall back to curl.exe when urllib keeps
failing.
"""

from __future__ import annotations

import http.cookiejar
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}


def ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


def _is_connect_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    markers = (
        "10048",
        "10061",
        "10054",
        "10060",
        "could not connect",
        "connection refused",
        "connection reset",
        "failed to connect",
        "только одно использование",
        "only one usage",
        "отверг",
        "actively refused",
    )
    return any(m in text for m in markers)


def _is_transient(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in {408, 425, 429, 500, 502, 503, 504}
    if isinstance(exc, TimeoutError):
        return True
    text = str(exc).lower()
    if _is_connect_error(exc):
        return True
    markers = ("timed out", "timeout", "temporarily unavailable", "gateway", "broken pipe")
    return any(m in text for m in markers)


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8", "windows-1251", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


class MaiHttp:
    def __init__(
        self,
        *,
        timeout: float = 25,
        retries: int = 10,
        retry_delay: float = 1.5,
        referer: str | None = None,
    ) -> None:
        self.timeout = timeout
        self.retries = retries
        self.retry_delay = retry_delay
        self.referer = referer
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar),
            urllib.request.HTTPSHandler(context=ssl_context()),
        )
        self._curl = shutil.which("curl") or shutil.which("curl.exe")
        self._cookie_file = Path(tempfile.gettempdir()) / "mai_schedule_cookies.txt"

    def _wait(self, attempt: int, exc: BaseException, name: str) -> None:
        if _is_connect_error(exc):
            # Server flaps; short fixed backoff works better than long sleeps.
            wait = min(self.retry_delay, 2.0) + (0.25 * (attempt - 1))
            reason = "нет соединения с mai.ru:443"
        elif isinstance(exc, urllib.error.HTTPError):
            wait = self.retry_delay * attempt
            reason = f"HTTP {exc.code}"
        else:
            wait = self.retry_delay * attempt
            reason = str(exc)
        print(
            f"  ожидание {wait:.1f}с, повтор {attempt}/{self.retries} ({name}: {reason})",
            file=sys.stderr,
        )
        time.sleep(wait)

    def _get_urllib(self, url: str) -> tuple[str, str]:
        headers = dict(DEFAULT_HEADERS)
        if self.referer:
            headers["Referer"] = self.referer
        request = urllib.request.Request(url, headers=headers)
        with self.opener.open(request, timeout=self.timeout) as response:
            raw = response.read()
            final = response.geturl()
            code = getattr(response, "status", None) or response.getcode()
        if code and int(code) >= 400:
            raise urllib.error.HTTPError(final, int(code), f"HTTP {code}", None, None)
        return _decode(raw), final

    def _sync_cookies_to_file(self) -> None:
        lines = ["# Netscape HTTP Cookie File"]
        for c in self.jar:
            domain = c.domain or "mai.ru"
            include_sub = "TRUE" if domain.startswith(".") else "FALSE"
            path = c.path or "/"
            secure = "TRUE" if c.secure else "FALSE"
            expires = str(int(c.expires)) if c.expires else "0"
            lines.append(
                "\t".join([domain, include_sub, path, secure, expires, c.name, c.value])
            )
        self._cookie_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _get_curl(self, url: str) -> tuple[str, str]:
        if not self._curl:
            raise RuntimeError("curl not found")
        self._sync_cookies_to_file()
        out = Path(tempfile.gettempdir()) / f"mai_fetch_{time.time_ns()}.html"
        hdr = Path(tempfile.gettempdir()) / f"mai_fetch_{time.time_ns()}.hdr"
        cmd = [
            self._curl,
            "-sS",
            "-k",
            "-L",
            "--max-time",
            str(int(self.timeout)),
            "-A",
            USER_AGENT,
            "-H",
            "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "-H",
            "Accept-Language: ru-RU,ru;q=0.9",
            "-c",
            str(self._cookie_file),
            "-b",
            str(self._cookie_file),
            "-D",
            str(hdr),
            "-o",
            str(out),
            "-w",
            "%{http_code}|%{url_effective}",
        ]
        if self.referer:
            cmd.extend(["-e", self.referer])
        cmd.append(url)
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        meta = (proc.stdout or "").strip()
        if "|" not in meta:
            err = (proc.stderr or "").strip() or f"curl exit {proc.returncode}"
            raise urllib.error.URLError(err)
        code_s, final = meta.split("|", 1)
        try:
            code = int(code_s)
        except ValueError:
            code = 0
        if code == 0 or not out.exists() or out.stat().st_size == 0:
            err = (proc.stderr or "").strip() or f"curl HTTP {code_s}"
            raise urllib.error.URLError(err)
        if code >= 400:
            raise urllib.error.HTTPError(final, code, f"HTTP {code}", None, None)
        raw = out.read_bytes()
        try:
            out.unlink(missing_ok=True)
            hdr.unlink(missing_ok=True)
        except OSError:
            pass
        return _decode(raw), final

    def get(self, url: str, *, label: str | None = None) -> tuple[str, str]:
        """Return (html, final_url). Raises last error after retries."""
        last_error: Exception | None = None
        name = label or url
        use_curl = False

        for attempt in range(1, self.retries + 1):
            try:
                if use_curl and self._curl:
                    return self._get_curl(url)
                return self._get_urllib(url)
            except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
                last_error = exc if isinstance(exc, Exception) else Exception(str(exc))
                if attempt >= self.retries or not _is_transient(exc):
                    break
                # Alternate transports: urllib often fails on connect flaps,
                # curl helps, then flip back if curl also stalls.
                if self._curl and _is_connect_error(exc):
                    use_curl = not use_curl if attempt >= 2 else True
                self._wait(attempt, exc, name)

        assert last_error is not None
        raise last_error
