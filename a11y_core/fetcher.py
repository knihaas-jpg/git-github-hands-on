import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import requests


MAX_BYTES = 2 * 1024 * 1024
TIMEOUT = (3, 5)
MAX_REDIRECTS = 3


class FetchError(ValueError):
    pass


def validate_url(url):
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except (TypeError, ValueError) as exc:
        raise FetchError("Enter a valid public HTTP or HTTPS URL.") from exc
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or port not in {None, 80, 443}
    ):
        raise FetchError("Only public HTTP or HTTPS URLs on standard ports are allowed.")
    hostname = parsed.hostname.rstrip(".")
    if hostname.casefold() == "localhost":
        raise FetchError("Local and private network URLs cannot be audited.")
    try:
        addresses = {
            entry[4][0]
            for entry in socket.getaddrinfo(
                hostname,
                port or (443 if parsed.scheme == "https" else 80),
                type=socket.SOCK_STREAM,
            )
        }
    except OSError as exc:
        raise FetchError("The page host could not be resolved.") from exc
    if not addresses:
        raise FetchError("The page host did not resolve to a public address.")
    for address in addresses:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
        if not ip.is_global:
            raise FetchError("Local and private network URLs cannot be audited.")
    return parsed


def fetch_html(url):
    current_url = url
    for redirect_number in range(MAX_REDIRECTS + 1):
        validate_url(current_url)
        session = requests.Session()
        session.trust_env = False
        try:
            try:
                response = session.get(
                    current_url,
                    timeout=TIMEOUT,
                    allow_redirects=False,
                    stream=True,
                    headers={"User-Agent": "AccessCMS-Auditor/1.0"},
                )
            except requests.RequestException as exc:
                raise FetchError("Could not retrieve the page. Check its URL and try again.") from exc
            try:
                if response.is_redirect or response.is_permanent_redirect:
                    location = response.headers.get("Location")
                    if not location or redirect_number >= MAX_REDIRECTS:
                        raise FetchError("The page redirected too many times.")
                    current_url = urljoin(current_url, location)
                    continue
                if response.status_code >= 400:
                    raise FetchError(f"The page returned HTTP {response.status_code}.")
                if "text/html" not in response.headers.get("Content-Type", "").lower():
                    raise FetchError("The URL did not return an HTML page.")
                content_length = response.headers.get("Content-Length")
                if content_length:
                    try:
                        content_length = int(content_length)
                    except ValueError as exc:
                        raise FetchError("The page returned an invalid content length.") from exc
                    if content_length > MAX_BYTES:
                        raise FetchError("The page is too large to audit (maximum 2 MB).")
                content = bytearray()
                try:
                    for chunk in response.iter_content(chunk_size=8192):
                        content.extend(chunk)
                        if len(content) > MAX_BYTES:
                            raise FetchError("The page is too large to audit (maximum 2 MB).")
                except requests.RequestException as exc:
                    raise FetchError("The page download was interrupted. Try again.") from exc
                html = bytes(content).decode(response.encoding or "utf-8", errors="replace")
                return html, current_url
            finally:
                response.close()
        finally:
            session.close()
    raise FetchError("The page redirected too many times.")
