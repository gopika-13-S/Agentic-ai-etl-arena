"""Optional data connectors. Both are OFF unless an admin allows them, both are read-only, and neither can scrape.

1. Local database (SQLite), read-only
   - only files inside the folders listed in ARENA_CONNECT_DIRS (default: ./data)
   - opened in read-only mode; an authorizer rejects everything except plain reads (no writes, no ATTACH, no PRAGMA)
   - people pick a table from a list; they never type SQL
2. Approved web data address (HTTPS, GET only)
   - only hosts listed in ARENA_API_ALLOWLIST (comma-separated). Empty list = disabled
   - https only, standard port, no redirects to other hosts, no private/internal network addresses
   - must return JSON or CSV data. Web pages (HTML) are refused, so this can't be used to scrape sites
   - size and time limits

Known limit: the address is checked before connecting, but Python resolves it again when it connects, so a
hostile DNS server could in theory answer differently the second time. Only allow-list hosts you trust.
"""
import ipaddress
import os
import socket
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

from easy import upload

MAX_BYTES = upload.MAX_BYTES
TIMEOUT = 10
DATA_TYPES = ("application/json", "text/csv", "application/csv", "application/x-ndjson", "text/plain", "application/jsonl")


class ConnectorError(Exception):
    """Message is always safe and plain enough to show to a person."""


# ------------------------------------------------------------------ settings
def allowed_dirs():
    raw = os.environ.get("ARENA_CONNECT_DIRS", "data")
    return [os.path.realpath(p) for p in raw.split(os.pathsep) if p.strip()]


def allowed_hosts():
    return [h.strip().lower() for h in os.environ.get("ARENA_API_ALLOWLIST", "").split(",") if h.strip()]


# ------------------------------------------------------------------ read-only database
def _inside(path, dirs):
    real = os.path.realpath(path)
    return any(os.path.commonpath([real, d]) == d for d in dirs)


def _open_readonly(path):
    if not _inside(path, allowed_dirs()):
        raise ConnectorError("That database is outside the folders you are allowed to read from.")
    if not os.path.isfile(path):
        raise ConnectorError("I couldn't find that database file.")
    with open(path, "rb") as f:
        if f.read(16) != b"SQLite format 3\x00":
            raise ConnectorError("That file is not a database I can read.")
    con = sqlite3.connect("file:" + urllib.parse.quote(os.path.realpath(path)) + "?mode=ro", uri=True, timeout=TIMEOUT)
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
    con.set_authorizer(lambda action, *a: sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
    start = time.time()
    con.set_progress_handler(lambda: 1 if time.time() - start > TIMEOUT else 0, 100000)
    return con


def list_databases():
    """Database files people may pick from (only inside the allowed folders)."""
    found = []
    for d in allowed_dirs():
        for root, _, files in os.walk(d):
            for f in files:
                if f.lower().endswith((".db", ".sqlite", ".sqlite3")):
                    found.append(os.path.join(root, f))
    return sorted(found)[:50]


def list_tables(path):
    try:
        con = _open_readonly(path)
        try:
            return [r[0] for r in con.execute("select name from sqlite_master where type in ('table','view') and name not like 'sqlite_%' order by name")]
        finally:
            con.close()
    except ConnectorError:
        raise
    except sqlite3.Error:
        raise ConnectorError("I couldn't read that database.")


def read_table(path, table, limit=upload.MAX_ROWS):
    """Read one table (chosen from the list, never free-form SQL)."""
    tables = list_tables(path)
    if table not in tables:
        raise ConnectorError("That table isn't in the database.")
    con = _open_readonly(path)
    try:
        quoted = '"' + table.replace('"', '""') + '"'
        df = pd.read_sql_query(f"select * from {quoted} limit {int(min(limit, upload.MAX_ROWS)) + 1}", con)
    except (sqlite3.Error, pd.errors.DatabaseError):
        raise ConnectorError("I couldn't read that table (it may be too slow or not allowed).")
    finally:
        con.close()
    res = upload.from_frame(df, "database")
    if not res.ok:
        raise ConnectorError(res.error)
    return res


# ------------------------------------------------------------------ approved web data address
class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, host):
        self.host = host

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlparse(newurl)
        if u.scheme != "https" or (u.hostname or "").lower() != self.host:
            raise ConnectorError("That address tried to send me to a different website, so I stopped.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _check_url(url, hosts):
    u = urllib.parse.urlparse((url or "").strip())
    if not hosts:
        raise ConnectorError("No web addresses have been approved yet. Ask whoever runs this app to set ARENA_API_ALLOWLIST.")
    if u.scheme != "https" or not u.hostname:
        raise ConnectorError("Only secure addresses that start with https:// are allowed.")
    if u.username or u.password:
        raise ConnectorError("Addresses with a built-in username or password are not allowed.")
    host = u.hostname.lower()
    if host not in hosts:
        raise ConnectorError(f"'{host}' is not on the approved list.")
    if u.port not in (None, 443):
        raise ConnectorError("Only the standard secure port is allowed.")
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        raise ConnectorError("I couldn't find that address. Please check it and your internet connection.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise ConnectorError("That address points to a private or internal network, which is not allowed.")
    return u, host


def fetch_url(url, opener=None):
    """GET one approved address and load its JSON or CSV like an uploaded file. `opener` is for tests."""
    hosts = allowed_hosts()
    u, host = _check_url(url, hosts)
    op = opener or urllib.request.build_opener(_SameHostRedirect(host))
    req = urllib.request.Request(u.geturl(), method="GET", headers={"Accept": "application/json, text/csv", "User-Agent": "PipelineArena/1"})
    try:
        with op.open(req, timeout=TIMEOUT) as r:
            ctype = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype.startswith("text/html") or (ctype and ctype not in DATA_TYPES):
                raise ConnectorError("That address returned a web page, not data. I only accept JSON or CSV data.")
            data = r.read(MAX_BYTES + 1)
    except ConnectorError:
        raise
    except urllib.error.HTTPError as e:
        raise ConnectorError(f"The address answered with an error ({e.code}).")
    except (urllib.error.URLError, OSError, TimeoutError):
        raise ConnectorError("I couldn't reach that address. Please check it and try again.")
    name = os.path.basename(u.path) or "data"
    if "." not in name:
        name += ".csv" if "csv" in ctype else ".json"
    res = upload.load_file(name, data)
    if not res.ok:
        raise ConnectorError(res.error)
    return res
