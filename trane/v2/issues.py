"""The whole issue of a magazine as a source: which magazine, of which date (trane-a100).

    uv run python -m trane.v2.issues mend [--dry]

worldradiohistory.com holds scans of whole issues. A harvest finds one through an article or a review in it, and the model
then named that article's writer as the author of the whole file, or read the name of the magazine off a bad scan. The
address says it right. An issue is a source with no author: a claim or a passage from it is the magazine's, unless the
reader names who wrote it (`speaker`). `harvest.bibliography` asks here first; `mend` does the same for the sources that
an earlier harvest stored, and keeps in the note what they were found through.
"""

import argparse
import re
import urllib.parse

from trane import content
from trane.v2 import store

HOST = re.compile(r"worldradiohistory\.com/", re.I)
# A part of the address -> the magazine. The first that fits counts.
MAGAZINES = (("DownBeat", "Down Beat"), ("CODA", "Coda"), ("Jazz-Journal", "Jazz Journal"), ("Billboard", "Billboard"), ("Cash-Box", "Cash Box"),
             ("Record-World", "Record World"), ("International-Musician", "International Musician"), ("/Musician/", "Musician"), ("/BAM/", "BAM"),
             ("CMJ", "CMJ New Music"), ("BMI-Magazine", "BMI"), ("ASCAP", "ASCAP Playback"), ("Phonograph-Record", "Phonograph Record"),
             ("Music-Views", "Capitol Record Club Review"), ("Pro-Sound", "Pro Sound News"), ("Audiophile", "Audiophile Voice"),
             ("HI-Fi-Stereo-Buyers", "Hi-Fi Stereo Buyers’ Guide"), ("High-Fidelity", "High Fidelity"), ("Modern-Recording", "Modern Recording"),
             ("Archive-Audio", "Audio"), ("UK/Hi-Fi", "Hi-Fi+"))
TWO_MONTHS = ("Coda", "ASCAP Playback", "Hi-Fi Stereo Buyers’ Guide")     # 2002-09-10 is September and October there
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def _month(word: str) -> str:
    return next((m for m in MONTHS if m.lower().startswith(word.lower()[:3])), "")


def _date(name: str, path: str, magazine: str) -> tuple[str, int | None]:
    """(the date in words, the year) from the name of the file, else from its folder."""
    if m := re.search(r"(19\d\d|20\d\d)-(\d\d)-(\d\d)(?!\d)", name):
        y, a, b = m.groups()
        if magazine in TWO_MONTHS and 1 <= int(b) <= 12:
            return f"{MONTHS[int(a) - 1]}–{MONTHS[int(b) - 1]} {y}", int(y)
        return f"{int(b)} {MONTHS[int(a) - 1]} {y}", int(y)
    if m := re.search(r"(19\d\d|20\d\d)-(0[1-9]|1[0-2])(?!\d)", name):
        return f"{MONTHS[int(m[2]) - 1]} {m[1]}", int(m[1])
    year = next(iter(re.findall(r"(?<!\d)(19\d\d|20\d\d)(?!\d)", name) + re.findall(r"/(19\d\d|20\d\d)/", path)), None)
    y = int(year) if year else None
    if m := re.search(r"(?<![a-z])(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*(?:-(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*)?(?![a-z])",
                     name, re.I):
        return "–".join(_month(x) for x in m.groups() if x) + (f" {year}" if year else ""), y
    if m := re.search(r"(?:issue|hi-fi)[- ]0*(\d+)$", name, re.I):
        return f"issue {m[1]}" + (f" of {year}" if year else ""), y
    return year or "", y


def of(url: str) -> dict | None:
    """{"venue", "title", "year"} when the address is a whole issue of a magazine."""
    if not url or not HOST.search(url):
        return None
    path = "/" + urllib.parse.unquote(url.split(".com/", 1)[1])
    magazine = next((name for part, name in MAGAZINES if part.lower() in path.lower()), None)
    if magazine is None or not path.lower().endswith(".pdf"):
        return None
    when, year = _date(path.rsplit("/", 1)[-1][:-4], path, magazine)
    return {"venue": magazine, "title": f"{magazine}, {when}" if when else magazine, "year": year}


def mend(conn) -> list:
    """The sources that a harvest stored for a whole issue, with the right magazine and date. The hand-made list stays."""
    own, out = content.load_sources(), []
    for r in conn.execute("SELECT id, author, title, venue, year, url, note FROM sources WHERE url LIKE '%worldradiohistory.com/%' ORDER BY id").fetchall():
        i = of(r["url"])
        if i is None or r["id"] in own or (not r["author"] and r["title"] == i["title"] and r["venue"] == i["venue"]):
            continue
        what = ", ".join(x for x in (r["author"], "" if r["title"].startswith("worldradiohistory.com") else r["title"]) if x)
        note = " ".join(x for x in (r["note"], f"A whole issue, found through: {what}." if what else "A whole issue.") if x)
        conn.execute("UPDATE sources SET author = '', title = ?, venue = ?, year = ?, note = ? WHERE id = ?",
                     (i["title"], i["venue"], i["year"] or r["year"], note, r["id"]))
        out.append((r["id"], i["title"], i["year"] or r["year"]))
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="The whole issues of magazines among the sources of the store.")
    ap.add_argument("do", choices=("mend",))
    ap.add_argument("--dry", action="store_true", help="say what would change, and write nothing")
    args = ap.parse_args(argv)
    if not args.dry:
        store.backup()
    with store.writer() as conn:
        conn.execute("SAVEPOINT issues")
        got = mend(conn)
        if args.dry:
            conn.execute("ROLLBACK TO issues")
    for sid, title, year in got:
        print(f"{sid} | {title} | {year}")
    print(len(got))


if __name__ == "__main__":
    main()
