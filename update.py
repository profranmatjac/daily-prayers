"""Points each big button at today's video. Run by GitHub Actions; needs only Python 3.9+.
Reads each channel's public YouTube feed, matches the date in the title (India time),
and rewrites index.html. To change a button, edit BUTTONS."""
import json, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
IST = timezone(timedelta(hours=5, minutes=30))
# key, channel id, title must match, Malayalam label, small label, colour, icon
BUTTONS = [
    ("goodness", "UCEp6wI1bKW2BiZoPl2lRUow", r"^HOLY MASS MALAYALAM", "വിശുദ്ധ കുർബാന", "Goodness TV", "#7a1f2b", "cross"),
    ("frjinu", "UC5LZBPbpKh8jNJUcEx1E4GQ", r"\bHoly Mass\b", "സീറോ മലബാർ", "Holy Mass, Fr Jinu Pallipatt", "#5b2a86", "cross"),
    ("blessing", "UCsEfdsXejpne93addKoOhIw", r"DAILY BLESSING", "ഡെയിലി ബ്ലെസ്സിംഗ്", "Fr Mathew Vayalamannil", "#0b4f8a", "sun"),
    ("rosary", "UC87zLq6mou94YydhIx3jjXQ", r"^കൊന്ത", "ജപമാല", "Rosary, Sunday Music", "#0c5c4c", "beads"),
]
ICONS = {
    "cross": '<path fill="#fff" d="M27 4h10v16h15v10H37v30H27V30H12V20h15z"/>',
    "sun": '<g fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round"><circle cx="32" cy="32" r="11"/><path d="M32 5v7M32 52v7M5 32h7M52 32h7M13 13l5 5M46 46l5 5M51 13l-5 5M18 46l-5 5"/></g>',
    "beads": '<g fill="#fff"><circle cx="32" cy="7" r="5"/><circle cx="18" cy="11" r="5"/><circle cx="46" cy="11" r="5"/><circle cx="11" cy="23" r="5"/><circle cx="53" cy="23" r="5"/><circle cx="18" cy="34" r="5"/><circle cx="46" cy="34" r="5"/><path d="M29 36h6v7h7v6h-7v12h-6V49h-7v-6h7z"/></g>',
}
MON = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
ML_MON = "ജനുവരി ഫെബ്രുവരി മാർച്ച് ഏപ്രിൽ മേയ് ജൂൺ ജൂലൈ ഓഗസ്റ്റ് സെപ്റ്റംബർ ഒക്ടോബർ നവംബർ ഡിസംബർ".split()
M = r"(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*"
DATE = re.compile(rf"\b(\d{{1,2}})(?:ST|ND|RD|TH)?[\s./-]*{M}\b|{M}[\s./-]*(\d{{1,2}})(?!\d)", re.I)
NS = {"a": "http://www.w3.org/2005/Atom", "y": "http://www.youtube.com/xml/schemas/2015"}


def title_date(title, published):
    m = DATE.search(title)
    if not m:
        return None
    day, mon = int(m[1] or m[4]), MON.index((m[2] or m[3])[:3].upper()) + 1
    found = []
    for y in (published.year - 1, published.year, published.year + 1):
        try:
            found.append(date(y, mon, day))
        except ValueError:
            pass
    return min(found, key=lambda d: abs(d - published)) if found else None


def pick(xml, pattern, today):
    """Newest-dated matching video that is not dated in the future."""
    best = None
    for e in ET.fromstring(xml).findall("a:entry", NS):
        vid, title = e.findtext("y:videoId", "", NS), e.findtext("a:title", "", NS)
        pub = datetime.fromisoformat(e.findtext("a:published", "", NS).replace("Z", "+00:00"))
        if not re.fullmatch(r"[\w-]{11}", vid) or not re.search(pattern, title, re.I):
            continue
        d = title_date(title, pub.astimezone(IST).date())
        if d and d <= today and (best is None or (d, pub) > best[:2]):
            best = (d, pub, vid)
    return best and {"date": best[0].isoformat(), "video": best[2]}


def pick_from_search(chan, pattern, today):
    """Fallback for busy channels, whose feed (last 15 videos) no longer holds today's video."""
    words = re.sub(r"[^\w ]", "", re.sub(r"\\b", "", pattern))
    url = f"https://www.youtube.com/channel/{chan}/search?query=" + urllib.parse.quote(f"{words} {today.day} {MON[today.month - 1]} {today.year}")
    req = urllib.request.Request(url, headers={"Accept-Language": "en", "Cookie": "SOCS=CAI", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        page = r.read().decode("utf-8", "replace")
    m = re.search(r"ytInitialData\s*=\s*(\{.*?\});</script>", page, re.S)
    stack = [json.loads(m[1])] if m else []
    while stack:
        n = stack.pop()
        if isinstance(n, dict):
            v = n.get("videoRenderer")
            if v:
                title = "".join(x.get("text", "") for x in v.get("title", {}).get("runs", []))
                vid = v.get("videoId", "")
                if re.fullmatch(r"[\w-]{11}", vid) and re.search(pattern, title, re.I) and title_date(title, today) == today:
                    return {"date": today.isoformat(), "video": vid}
            stack.extend(n.values())
        elif isinstance(n, list):
            stack.extend(n)
    return None


def render(state):
    tiles = []
    for key, chan, _, label, small, colour, icon in BUTTONS:
        s = state.get(key)
        if s:
            d = date.fromisoformat(s["date"])
            href, when = f"https://www.youtube.com/watch?v={s['video']}", f"{ML_MON[d.month - 1]} {d.day}"
        else:
            href, when = f"https://www.youtube.com/channel/{chan}/videos", ""
        tiles.append(f'<a style="background:{colour}" href="{href}"><svg viewBox="0 0 64 64" aria-hidden="true">{ICONS[icon]}</svg>'
                     f'<span><b>{label}</b><small>{small}</small><i>{when}</i></span></a>')
    return (HERE / "template.html").read_text(encoding="utf-8").replace("<!--TILES-->", "\n".join(tiles))


def main():
    today = datetime.now(IST).date()
    path = HERE / "state.json"
    state = json.loads(path.read_text()) if path.exists() else {}
    failed = 0
    for key, chan, pattern, *_ in BUTTONS:
        try:
            url = f"https://www.youtube.com/feeds/videos.xml?channel_id={chan}"
            with urllib.request.urlopen(url, timeout=15) as r:
                new = pick(r.read(), pattern, today)
        except Exception as ex:  # keep the last good link if YouTube does not answer
            print(f"{key}: feed failed ({ex}), keeping last link")
            failed += 1
            continue
        if today.isoformat() not in ((new or {}).get("date"), state.get(key, {}).get("date")):
            try:
                new = pick_from_search(chan, pattern, today) or new
            except Exception as ex:
                print(f"{key}: search failed ({ex})")
        if new and new["date"] >= state.get(key, {}).get("date", ""):
            state[key] = new
        print(key, state.get(key), "TODAY" if state.get(key, {}).get("date") == today.isoformat() else "not today's yet")
    path.write_text(json.dumps(state, indent=1))
    (HERE / "index.html").write_text(render(state), encoding="utf-8")
    sys.exit(1 if failed == len(BUTTONS) else 0)


if __name__ == "__main__":
    main()
