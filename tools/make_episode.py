#!/usr/bin/env python3
"""Voice a written episode script with Kokoro and finish it for the player.

The input is episodes/<YYYY-MM-DD>-en.json holding the written script: title, opening, news[] (label, points,
details, lines, url, optional section), closing, highlight. This tool:
  1. checks the script (docs/formats.md),
  2. fills news[].link from each source's OGP tags (best effort; skipped with --no-links),
  3. speaks every line with Kokoro and writes audio/<date>-en.mp3,
  4. writes lines_timed, segments, seconds, made_at into the script, and
  5. adds or replaces the date in episodes.json.

usage: .tts/venv/Scripts/python.exe tools/make_episode.py episodes/2026-11-28-en.json [--check] [--no-links]
Needs the venv and models from tools/requirements-tts.txt and .tts/models (kokoro-v1.0.onnx, voices-v1.0.bin).
"""
import argparse
import datetime as dt
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / ".tts" / "models"
LEAD, GAP_LINE, GAP_PART = 0.6, 0.25, 1.05  # seconds of silence: before the first line, between lines, between parts
SR = 24000
TIMING_KEYS = ("seconds", "lines_timed", "segments", "made_at")


def check(ep):
    errs = []
    if not isinstance(ep.get("title"), str) or not ep["title"].strip():
        errs.append("title: missing")
    for key in ("opening", "closing"):
        errs += check_lines(ep.get(key), key)
    news = ep.get("news")
    if not isinstance(news, list) or not news:
        errs.append("news: must be a non-empty list")
        news = []
    for i, n in enumerate(news):
        where = f"news[{i}]"
        if not isinstance(n.get("label"), str) or not n["label"].strip():
            errs.append(f"{where}.label: missing")
        pts = n.get("points")
        if not isinstance(pts, list) or not pts or not all(isinstance(p, str) for p in pts):
            errs.append(f"{where}.points: must be a non-empty list of strings")
            pts = []
        det = n.get("details")
        if det is not None and (not isinstance(det, list) or len(det) != len(pts)):
            errs.append(f"{where}.details: must have one entry (string or null) per point")
        if not re.match(r"https?://", str(n.get("url", ""))):
            errs.append(f"{where}.url: every story needs its source URL")
        errs += check_lines(n.get("lines"), f"{where}.lines")
    h = ep.get("highlight")
    if h is not None and not (isinstance(h, int) and 0 <= h < len(news)):
        errs.append(f"highlight: must be a news index 0..{len(news) - 1}")
    return errs


def check_lines(lines, where):
    if not isinstance(lines, list) or not lines:
        return [f"{where}: must be a non-empty list"]
    return [f"{where}[{j}]: needs non-empty say and show" for j, l in enumerate(lines)
            if not (isinstance(l, dict) and str(l.get("say", "")).strip() and str(l.get("show", "")).strip())]


def parts(ep):
    """[(kind, index, lines)] in speaking order; the position is the part number used by lines_timed."""
    return ([("opening", None, ep["opening"])] + [("news", j, n["lines"]) for j, n in enumerate(ep["news"])]
            + [("closing", None, ep["closing"])])


# ---------- link cards ----------
META = re.compile(r"<meta\b[^>]*>", re.I)
LINK = re.compile(r"<link\b[^>]*>", re.I)
ATTR = re.compile(r"([\w:-]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')")


def attrs(tag):
    return {m.group(1).lower(): html.unescape(m.group(2) if m.group(2) is not None else m.group(3)) for m in ATTR.finditer(tag)}


def fetch_link(url):
    host = urllib.parse.urlsplit(url).hostname or url
    card = {"url": url, "title": None, "site": host, "description": None, "image": None, "icon": None}
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; myradio-linkcard)",
                                               "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            page = r.read(600_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
            base = r.geturl()
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            card["status"] = e.code
        return card
    except Exception:
        return card
    og = {}
    for tag in META.findall(page):
        a = attrs(tag)
        k = (a.get("property") or a.get("name") or "").lower()
        if k and "content" in a and k not in og:
            og[k] = a["content"].strip()
    title = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
    card["title"] = og.get("og:title") or og.get("twitter:title") or (html.unescape(title.group(1)).strip() if title else None)
    card["site"] = og.get("og:site_name") or host
    card["description"] = og.get("og:description") or og.get("description")
    img = og.get("og:image") or og.get("twitter:image")
    card["image"] = urllib.parse.urljoin(base, img) if img else None
    for tag in LINK.findall(page):
        a = attrs(tag)
        if "apple-touch-icon" in a.get("rel", "").lower() and a.get("href"):
            card["icon"] = urllib.parse.urljoin(base, a["href"])
            break
    if card["description"] and len(card["description"]) > 200:
        card["description"] = card["description"][:197].rstrip() + "..."
    return card


# ---------- voice ----------
def trim(x, thr=0.004, pad=0.03):
    loud = abs(x) > thr
    if not loud.any():
        return x[:0]
    a, b = loud.argmax(), len(x) - loud[::-1].argmax()
    p = int(pad * SR)
    return x[max(0, a - p):min(len(x), b + p)]


def voice(ep, voice_name, speed):
    import numpy as np
    from kokoro_onnx import Kokoro
    tts = Kokoro(str(MODELS / "kokoro-v1.0.onnx"), str(MODELS / "voices-v1.0.bin"))
    chunks, timed, segs, t = [np.zeros(int(LEAD * SR), np.float32)], [], [], LEAD
    plist = parts(ep)
    total_lines = sum(len(p[2]) for p in plist)
    done = 0
    for part_no, (kind, index, lines) in enumerate(plist):
        if part_no:
            chunks.append(np.zeros(int((GAP_PART - GAP_LINE) * SR), np.float32))
            t += GAP_PART - GAP_LINE
        segs.append({"kind": kind, "index": index, "start": round(t, 3)})
        for line in lines:
            samples, sr = tts.create(line["say"], voice=voice_name, speed=speed, lang="en-us")
            assert sr == SR, sr
            clip = trim(np.asarray(samples, np.float32))
            start, t = t, t + len(clip) / SR
            timed.append({"start": round(start, 3), "end": round(t, 3), "show": line["show"], "part": part_no})
            chunks += [clip, np.zeros(int(GAP_LINE * SR), np.float32)]
            t += GAP_LINE
            done += 1
            print(f"\r  voiced {done}/{total_lines} lines", end="", flush=True)
    print()
    chunks.pop()  # no gap after the last line
    t -= GAP_LINE
    for a, b in zip(segs, segs[1:]):
        a["end"] = b["start"]
    segs[-1]["end"] = round(t, 3)
    pcm = np.concatenate(chunks)
    return pcm, timed, segs, round(len(pcm) / SR, 2)


def write_mp3(pcm, path):
    import lameenc
    import numpy as np
    enc = lameenc.Encoder()
    enc.set_bit_rate(64)
    enc.set_in_sample_rate(SR)
    enc.set_channels(1)
    enc.set_quality(2)
    data = (np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(enc.encode(data) + enc.flush())


def update_list(date, lang, title, seconds):
    path = ROOT / "episodes.json"
    eps = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    entry = next((e for e in eps if e.get("date") == date), None)
    if entry is None:
        entry = {"date": date}
        eps.append(entry)
    entry[lang] = {"title": title, "seconds": seconds}
    eps.sort(key=lambda e: e["date"], reverse=True)
    path.write_text(json.dumps(eps, ensure_ascii=False), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("script", type=Path, help="episodes/<YYYY-MM-DD>-<lang>.json")
    ap.add_argument("--check", action="store_true", help="only check the script; make nothing")
    ap.add_argument("--no-links", action="store_true", help="do not fetch link cards")
    ap.add_argument("--voice", default="af_heart")
    ap.add_argument("--speed", type=float, default=1.0)
    a = ap.parse_args()

    path = a.script if a.script.is_absolute() else (Path.cwd() / a.script)
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})-([a-z]{2})\.json", path.name)
    if not m:
        sys.exit(f"name the script episodes/<YYYY-MM-DD>-<lang>.json (got {path.name})")
    date, lang = m.groups()
    ep = json.loads(path.read_text(encoding="utf-8"))
    errs = check(ep)
    if errs:
        sys.exit("script problems:\n  " + "\n  ".join(errs))
    words = sum(len(l["say"].split()) for _, _, lines in parts(ep) for l in lines)
    print(f"{path.name}: {len(ep['news'])} stories, {words} words (about {words / 150:.1f} min spoken)")
    if a.check:
        return

    if not a.no_links:
        got = 0
        for n in ep["news"]:
            if not (n.get("link") or {}).get("title"):
                n["link"] = fetch_link(n["url"])
            got += bool(n["link"].get("title"))
        print(f"  link cards: {got}/{len(ep['news'])} with a title")

    for k in TIMING_KEYS:
        ep.pop(k, None)
    pcm, timed, segs, seconds = voice(ep, a.voice, a.speed)
    mp3 = ROOT / "audio" / f"{date}-{lang}.mp3"
    write_mp3(pcm, mp3)
    ep.update({"format": ep.get("format", "monoradio/news-1"), "date": date, "lang": lang, "seconds": seconds,
               "lines_timed": timed, "segments": segs, "made_at": dt.datetime.now().isoformat(timespec="seconds")})
    path.write_text(json.dumps(ep, ensure_ascii=False, indent=1), encoding="utf-8")
    update_list(date, lang, ep["title"], seconds)
    print(f"  wrote {mp3.relative_to(ROOT)} ({seconds / 60:.1f} min, {mp3.stat().st_size // 1024} KB) and updated episodes.json")


if __name__ == "__main__":
    main()
