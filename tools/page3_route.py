"""python tools/page3_route.py "<label>=<Town|ST or lat,lon>" "<label>=<...>" [more stops]
Prints a Page 3 `map` block: the driving route between the stops, traced from OpenStreetMap by the public
OSRM router, thinned to about 120 points so it sits in the JSON. Paste it into a page's blocks and add a title.
Town keys come from data/venues.json ("Toledo|OH"); "?query" looks a place up in OpenStreetMap and prints what it found."""
import json
import math
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
venues = json.loads((ROOT / "data" / "venues.json").read_text())


def point(spec: str) -> tuple[str, float, float]:
    label, _, where = spec.partition("=")
    if where.startswith("?"):  # look it up in OpenStreetMap (Nominatim), e.g. "Savage Arena=?Savage Arena, Toledo"
        q = urllib.parse.quote(where[1:])
        hit = json.load(urllib.request.urlopen(urllib.request.Request(
            f"https://nominatim.openstreetmap.org/search?format=json&limit=1&q={q}", headers={"User-Agent": "page3-route/1"}), timeout=30))
        if not hit:
            sys.exit(f"not found in OpenStreetMap: {where[1:]}")
        print(f"# {label}: {hit[0]['display_name']}", file=sys.stderr)
        return label, float(hit[0]["lat"]), float(hit[0]["lon"])
    if "|" in where:
        v = venues[where]
        return label, v["lat"], v["lon"]
    lat, lon = (float(x) for x in where.split(","))
    return label, lat, lon


def thin(pts: list[list[float]], keep: int = 120) -> list[list[float]]:
    if len(pts) <= keep:
        return pts
    step = (len(pts) - 1) / (keep - 1)
    return [pts[round(i * step)] for i in range(keep)]


stops = [point(s) for s in sys.argv[1:]]
coords = ";".join(f"{lon},{lat}" for _, lat, lon in stops)
url = f"https://router.project-osrm.org/route/v1/driving/{coords}?overview=full&geometries=geojson"
r = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "page3-route/1"}), timeout=30))["routes"][0]
route = [[round(x, 4), round(y, 4)] for x, y in thin(r["geometry"]["coordinates"])]
osm = "https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=" + "%3B".join(f"{lat}%2C{lon}" for _, lat, lon in stops)
print(json.dumps({"form": "map", "title": "", "stops": [{"label": l, "lat": round(a, 4), "lon": round(o, 4)} for l, a, o in stops],
                  "route": route, "miles": round(r["distance"] / 1609.344, 1), "minutes": round(r["duration"] / 60),
                  "src": osm}, ensure_ascii=False))
