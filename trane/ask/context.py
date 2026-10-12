"""What is on screen, as a short block of text for the model.

The browser sends the route and the player: {route, album, track, stop, concept, thread, player: {album, track, t}}.
Unknown ids drop out. The model never sees the whole app, only this block and what its tools return.
"""

from trane import content

ROUTES = ("track", "album", "stop", "theory", "thread", "concept")


def _fmt(t: float) -> str:
    t = max(0, int(t or 0))
    return f"{t // 60}:{t % 60:02d}"


def _track_lines(albums: dict, album_id: str, track_id: str, t: float | None) -> list[str]:
    a = albums.get(album_id)
    tr = next((x for x in a["tracks"] if x["id"] == track_id), None) if a else None
    if tr is None:
        return []
    lines = [f"Track: {tr['title']} on {a['title']}, {a.get('artist', '')}, {a.get('year', '')}. Tool ids: album={album_id} track={track_id}."]
    if t is not None:
        lines.append(f"The player is at {_fmt(t)} ({t:.1f} s).")
        sec = next((s for s in reversed(tr["sections"]) if s.get("start", 0) <= t and (s.get("end") is None or t < s["end"])), None)
        if sec:
            lines.append(f"Section here: {sec.get('label') or sec['id']} ({_fmt(sec.get('start', 0))}–{_fmt(sec['end']) if sec.get('end') else 'end'}).")
        note = next((n for n in reversed(tr["notes"]) if n.get("t", 0) <= t), None)
        if note:
            lines.append(f"Current note at {_fmt(note.get('t', 0))}: {note.get('title', '')}.")
    return lines


def _album_line(albums: dict, album_id: str) -> str | None:
    a = albums.get(album_id)
    if a is None:
        return None
    tracks = ", ".join(f"{t['title']} ({t['id']})" for t in a["tracks"])
    return f"Album: {a['title']}, {a.get('artist', '')}, {a.get('year', '')}. Tool id: album={a['id']}. Tracks (title, track id): {tracks}."


def build(ctx: dict) -> dict:
    """{text, subject}: the block for the model, and a short line that names the subject for the listener."""
    ctx = ctx or {}
    albums = content.load_albums()
    route = ctx.get("route") if ctx.get("route") in ROUTES else None
    lines, subject = [], ""
    player = ctx.get("player") or {}
    p_album, p_track, p_t = player.get("album"), player.get("track"), player.get("t")
    p_t = float(p_t) if isinstance(p_t, (int, float)) else None

    if route == "track":
        here = p_t if (p_album, p_track) == (ctx.get("album"), ctx.get("track")) else None
        if here is None and isinstance(ctx.get("t"), (int, float)):
            here = float(ctx["t"])
        tl = _track_lines(albums, ctx.get("album"), ctx.get("track"), here)
        if tl:
            lines.append("The listener is on the track view.")
            lines += tl
            tr = next(x for x in albums[ctx["album"]]["tracks"] if x["id"] == ctx["track"])
            subject = tr["title"] + (f" at {_fmt(here)}" if here is not None else "")
    elif route == "album":
        line = _album_line(albums, ctx.get("album"))
        if line:
            lines += ["The listener is on the album page.", line]
            subject = albums[ctx["album"]]["title"]
    elif route in ("stop", "theory"):
        records = content.load_records()
        classic = next((r for r in records if r["id"] == ctx.get("stop")), None)
        if classic:
            lines.append(f"The listener is on the {'theory page of the' if route == 'theory' else ''} stop "
                         f"(a classic record and its avant cousin): {classic['title']}, {classic['artist']}, {classic['year']}.")
            group = [r for r in records if r["id"] != classic["id"] and content.stop_id(r, records) == classic["id"]]
            for r in [classic] + group:
                al = _album_line(albums, r["album"]) if r["album"] else None
                lines.append(f"{r['role']}: {r['title']}, {r['artist']}, {r['year']}." + (f" {al}" if al else " (no album in the app)"))
            if classic.get("question"):
                lines.append(f"The stop's question: {classic['question']}")
            subject = classic["title"] + (" · theory" if route == "theory" else "")
    elif route == "thread":
        th = next((x for x in content.load_threads() if x["id"] == ctx.get("thread")), None)
        if th:
            lines.append(f"The listener is on a thread (one idea followed across records): {th['title']}.")
            for c in th["clips"]:
                lines.append(f"Clip: {c['album']}/{c['track']} {_fmt(c.get('start', 0))}–{_fmt(c['end']) if c.get('end') else ''} {c.get('line', '')}".strip())
            subject = th["title"]
    elif route == "concept":
        c = next((x for x in content.load_yaml("concepts.yaml", []) or [] if x["id"] == ctx.get("concept")), None)
        if c:
            lines.append(f"The listener is reading the concept \"{c['name']}\" (concept id {c['id']}): {c.get('short', '')}")
            subject = c["name"]

    if p_album and p_track and not (route == "track" and (p_album, p_track) == (ctx.get("album"), ctx.get("track"))):
        tl = _track_lines(albums, p_album, p_track, p_t)
        if tl:
            lines.append("Now playing in the background:")
            lines += tl
    if not lines:
        lines.append("No particular record is on screen.")
    return {"text": "\n".join(lines), "subject": subject}
