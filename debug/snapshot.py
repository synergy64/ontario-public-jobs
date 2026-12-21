"""Fetch each URL in debug/urls.txt with two user agents; save HTML + a summary."""
import sys, pathlib, requests
sys.path.insert(0, ".")
from scraper.http import make_session
out = pathlib.Path("debug/pages"); out.mkdir(parents=True, exist_ok=True)
UAS = {"bot": None, "browser": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
lines = []
for line in pathlib.Path("debug/urls.txt").read_text().split("\n"):
    if not line.strip(): continue
    name, url = line.split(None, 1)
    for ua_name, ua in UAS.items():
        s = make_session()
        if ua: s.headers["User-Agent"] = ua
        try:
            r = s.get(url, timeout=30)
            (out / f"{name}.{ua_name}.html").write_bytes(r.content)
            lines.append(f"{name} {ua_name} {r.status_code} {len(r.content)} final={r.url} server={r.headers.get('server')}")
        except Exception as e:
            lines.append(f"{name} {ua_name} ERROR {type(e).__name__}: {str(e)[:200]}")
pathlib.Path("debug/summary.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
