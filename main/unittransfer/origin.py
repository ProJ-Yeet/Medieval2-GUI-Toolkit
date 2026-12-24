"""Is this request from the toolkit's own page?

The server listens on 127.0.0.1 only, but every web page open in the same
browser can reach that address too. Without this check any site could have sent
``POST /api/...`` and changed a mod, or, by pointing a name of its own at
127.0.0.1 (DNS rebinding), read what the toolkit answers.

A browser always says where a request comes from, so two questions settle it:

* **Host**: the page is opened as ``127.0.0.1`` or ``localhost``. Any other
  *name* there is somebody else's, pointed at this computer.
* **Origin** and **Sec-Fetch-Site**: a request made by another page says so.

A program that is not a browser (the launcher, a script, a test) sends neither
header and is let through; it could do anything on this computer already.
"""
from __future__ import annotations

import ipaddress
from typing import Optional
from urllib.parse import urlsplit


def _own_name(host: str) -> bool:
    name = (urlsplit("//" + host).hostname or "").rstrip(".")
    if name == "localhost" or name.endswith(".localhost"):
        return True
    try:
        ipaddress.ip_address(name)          # rebinding needs a name, never a number
        return True
    except ValueError:
        return False


def refusal(headers) -> Optional[str]:
    """Why a request with these headers is not answered, or None."""
    host = headers.get("Host")
    if host and not _own_name(host):
        return f"the toolkit does not answer to the name {host}"
    origin = headers.get("Origin")
    if origin and origin.lower() != f"http://{host}".lower():
        return f"a request from {origin} is not the toolkit's own page"
    # A link to the toolkit from another page is a visit, not a call.
    if headers.get("Sec-Fetch-Site") == "cross-site" and headers.get("Sec-Fetch-Mode") != "navigate":
        return "a request from another site is not the toolkit's own page"
    return None
