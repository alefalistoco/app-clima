import json, urllib.request, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

FEEDS = ["https://ssl.smn.gob.ar/CAP/AR.php",
         "https://ssl.smn.gob.ar/feeds/CAP/avisocortoplazo/rss_acpCAP.xml"]

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "app-clima"})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    for e in root.iter():
        e.tag = e.tag.split("}")[-1]
    return root

def read(url):
    try:
        return get(url)
    except Exception as e:
        print("Fallo", url, e)

links, partial = [], False
for i, feed in enumerate(FEEDS):
    root = read(feed)
    if root is None:
        if i == 0:
            raise SystemExit("Sin feed principal")
        partial = True
        continue
    links += [x.findtext("link", "").strip() for x in root.iter("item")]

with ThreadPoolExecutor(8) as pool:
    docs = list(pool.map(read, filter(None, set(links))))
partial = partial or None in docs
docs = [d for d in docs if d is not None]

# Avisos reemplazados o cancelados
old = set()
for d in docs:
    if d.findtext("msgType") in ("Update", "Cancel"):
        old.update(p.split(",")[1] for p in d.findtext("references", "").split() if "," in p)

now, alerts = datetime.now(timezone.utc), []
for d in docs:
    if d.findtext("status") != "Actual" or d.findtext("msgType") == "Cancel" or d.findtext("identifier") in old:
        continue
    for info in d.findall("info"):
        expires = info.findtext("expires")
        if not expires or datetime.fromisoformat(expires) < now:
            continue
        polygons = [[[float(n) for n in pair.split(",")] for pair in p.text.split()]
                    for p in info.iter("polygon") if p.text]
        alerts.append({"event": info.findtext("event"), "severity": info.findtext("severity"),
                       "onset": info.findtext("onset") or info.findtext("effective") or d.findtext("sent"),
                       "expires": expires, "description": info.findtext("description", ""),
                       "polygons": polygons})

with open("smn.json", "w", encoding="utf-8") as f:
    json.dump({"updated": now.isoformat(), "partial": partial, "alerts": alerts}, f, ensure_ascii=False)
print(len(alerts), "alertas")
