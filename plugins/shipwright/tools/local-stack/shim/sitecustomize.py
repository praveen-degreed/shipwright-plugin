"""local-stack runtime shim — LOCAL ONLY, injected by tools/local-stack via PYTHONPATH. Not part of the app.

Why: when .NET connects to this Python service it passes the request Host, which locally includes the port
(`localhost:44300`). Python stores every cookie with domain=<that host> and later replays them to .NET with httpx.
The standard-library cookie jar never sends a cookie whose domain contains a port, nor a domain cookie for a dotless
host such as `localhost`, so the callback goes out UNAUTHENTICATED and .NET answers 401. Deployed hosts have no port
and are dotted, so only local runs are affected.

What: normalise the domain at the moment a cookie is added to an httpx jar — drop the port; if the host is dotless,
make it a host-only cookie. Affects only cookies that have a port in the domain or a dotless domain; anything else
is passed through untouched. No application file is modified.
"""
import sys

try:
    import httpx

    _orig_set = httpx.Cookies.set

    def _set(self, name, value, domain="", path="/"):
        domain = domain or ""  # the app passes None when no domain was stored; httpx needs a str (host-only cookie)
        if domain:
            host = domain.split(":", 1)[0]
            if "." not in host.strip("."):
                host = ""  # dotless host (localhost): host-only cookie, which cookiejar does send
            domain = host
        return _orig_set(self, name, value, domain=domain, path=path)

    httpx.Cookies.set = _set
    print("[local-stack shim] httpx cookie-domain normalisation active (local only)", file=sys.stderr)
except Exception as e:  # never block the service from starting
    print(f"[local-stack shim] not applied: {e}", file=sys.stderr)
