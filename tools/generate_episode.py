#!/usr/bin/env python3
"""Generate today's Axoim Radio episode script using the Gemini API.

Reads docs/daily-brief.md on every run, gathers recent RSS headlines + uses
Gemini Interactions API with Google Search grounding for live research, then
produces a validated episodes/<YYYY-MM-DD>-en.json ready for tools/make_episode.py.

Usage:
    GEMINI_API_KEY=... python tools/generate_episode.py [--date YYYY-MM-DD] [--model gemini-4-hydrogen] [--force]
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Optional
from zoneinfo import ZoneInfo

from google import genai
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import make_episode  # noqa: E402

TZ = ZoneInfo("America/Toronto")
DEFAULT_MODEL = "gemini-4-hydrogen"

# Curated RSS feeds to anchor real, fresh, directly linkable URLs from the past 24h
RSS_FEEDS = [
    ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("BBC Tech", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
    ("CBC Top Stories", "https://www.cbc.ca/webfeed/rss/rss-topstories"),
    ("CBC World", "https://www.cbc.ca/webfeed/rss/rss-world"),
    ("NHK World", "https://www3.nhk.or.jp/rss/news/cat0.xml"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("CISA Advisories", "https://www.cisa.gov/cybersecurity-advisories/all.xml"),
    ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews"),
    ("NPR World", "https://feeds.npr.org/1004/rss.xml"),
]


class SpokenLine(BaseModel):
    say: str = Field(
        description=(
            "Spoken text for Kokoro TTS. Spell out numbers, percentages, tickers, "
            "and abbreviations (e.g. 'three point two percent', 'U S', 'U K'). "
            "No parentheses, URLs, or abbreviations with periods. Under ~30 words."
        )
    )
    show: str = Field(description="Normal written subtitle text matching the spoken line.")


class ExtraSource(BaseModel):
    url: str = Field(description="Direct https:// article URL.")
    title: str = Field(description="Article headline.")
    site: str = Field(description="Publisher name (e.g. Reuters, BBC, CBC).")


class NewsItem(BaseModel):
    section: str = Field(description="Either 'Business & Tech' or 'War & Conflict'.")
    label: str = Field(description="Short slide heading under 45 characters.")
    points: List[str] = Field(description="2-4 short scannable bullet phrases.")
    details: List[Optional[str]] = Field(
        description="One sentence of context per point (same length as points), or null."
    )
    lines: List[SpokenLine] = Field(
        description="2-4 spoken lines (5-7 for the final Deep dive)."
    )
    url: str = Field(description="Direct https:// URL to the main source article.")
    sources: Optional[List[ExtraSource]] = Field(
        default=None,
        description="Optional additional sources for other items mentioned in this story.",
    )


class EpisodeScript(BaseModel):
    format: str = Field(default="monoradio/news-1")
    title: str = Field(description="Short headline for the day's lead story, under 70 characters.")
    opening: List[SpokenLine] = Field(description="2-3 opening lines introducing Axoim Radio and today's date.")
    news: List[NewsItem] = Field(description="Ordered stories following Part 1 then Part 2.")
    closing: List[SpokenLine] = Field(
        description="3-4 closing lines highlighting the Part 1 story worth reading in depth, ending with 'That's Axoim Radio. See you tomorrow.'"
    )
    highlight: int = Field(description="0-based index into news[] of the Part 1 story highlighted in closing.")


def fetch_rss_digest(max_per_feed: int = 8) -> str:
    """Fetch recent headlines and direct article URLs from curated RSS feeds."""
    lines = []
    for name, url in RSS_FEEDS:
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0 (compatible; axoim-radio-bot)"}
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                xml_bytes = resp.read(400_000)
            root = ET.fromstring(xml_bytes)
        except Exception:
            continue
        items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        feed_entries = []
        for item in items[:max_per_feed]:
            title = (
                item.findtext("title")
                or item.findtext("{http://www.w3.org/2005/Atom}title")
                or ""
            ).strip()
            link = (item.findtext("link") or "").strip()
            if not link:
                atom_link = item.find("{http://www.w3.org/2005/Atom}link")
                if atom_link is not None:
                    link = (atom_link.attrib.get("href") or "").strip()
            pub = (
                item.findtext("pubDate")
                or item.findtext("{http://www.w3.org/2005/Atom}updated")
                or ""
            ).strip()
            if title and link.startswith(("http://", "https://")):
                feed_entries.append(f"- {title} ({pub}) -> {link}")
        if feed_entries:
            lines.append(f"### {name}\n" + "\n".join(feed_entries))
    return "\n\n".join(lines)


def generate(date_str: str, model: str) -> dict:
    runbook = (ROOT / "docs" / "daily-brief.md").read_text(encoding="utf-8")
    today = dt.date.fromisoformat(date_str)
    weekday_long = today.strftime("%A, %B %d, %Y")

    print("Fetching curated RSS feeds...")
    rss_digest = fetch_rss_digest()
    print(f"  RSS digest: {len(rss_digest)} chars")

    client = genai.Client()

    system_instruction = (
        "You are the executive producer and scriptwriter for Axoim Radio, a calm, neutral "
        "morning English news and intelligence radio broadcast. Follow the runbook strictly. "
        "Only report verified facts from the past 24 hours, attribute claims clearly, and "
        "only use real article URLs that appeared in the RSS digest or Google Search results."
    )

    research_prompt = (
        f"Today is {weekday_long} ({date_str}, America/Toronto).\n\n"
        "Use Google Search and the fresh RSS digest below to research today's complete two-part "
        "Axoim Radio episode according to the runbook. Gather verified facts, exact figures with "
        "timeframes, and real direct article URLs for every story slot you can solidly fill.\n\n"
        "=== RUNBOOK (docs/daily-brief.md) ===\n"
        f"{runbook}\n\n"
        "=== FRESH RSS DIGEST ===\n"
        f"{rss_digest or '(No RSS items fetched; rely on Google Search.)'}\n\n"
        "Compile detailed, well-sourced research notes organized by the exact story slots in the "
        "runbook (Part 1: Business & Tech, then Part 2: War & Conflict), including the exact "
        "article URL for every item."
    )

    print(f"Step 1/2: Researching today's news with {model} + Google Search...")
    research = client.interactions.create(
        model=model,
        system_instruction=system_instruction,
        input=research_prompt,
        tools=[{"type": "google_search"}],
    )
    if not research.output_text:
        raise RuntimeError(f"Research interaction returned no text (status={research.status})")
    print(f"  Research notes: {len(research.output_text)} chars")

    script_prompt = (
        f"Now write the complete Axoim Radio episode JSON for {weekday_long} ({date_str}) "
        "based strictly on your research notes above and all rules in the runbook.\n\n"
        "Double-check:\n"
        "- Opening greets listeners to 'Axoim Radio' with today's weekday and date.\n"
        "- Closing highlights one Part 1 story worth reading in depth (matching `highlight` index) "
        "and ends with 'That's Axoim Radio. See you tomorrow.'\n"
        "- Part 1 stories have section='Business & Tech'; Part 2 stories have section='War & Conflict', "
        "and the first Part 2 story's first line opens with 'Now to part two: war and conflict.'\n"
        "- Every story has a real, direct https:// article URL (never a homepage or invented URL).\n"
        "- Every `say` field is written cleanly for Kokoro TTS (no symbols, parentheses, URLs, or "
        "dotted abbreviations), and `details` has the exact same length as `points`.\n"
        "- Total spoken length is around 1,200-1,600 words."
    )

    schema = EpisodeScript.model_json_schema()

    print(f"Step 2/2: Generating structured episode JSON with {model}...")
    draft = client.interactions.create(
        model=model,
        system_instruction=system_instruction,
        previous_interaction_id=research.id,
        input=script_prompt,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": schema,
        },
    )
    ep = json.loads(draft.output_text)

    # Validate with make_episode.check(); attempt one automated repair if needed
    errs = make_episode.check(ep)
    if errs:
        print("  Validation issues found; requesting automated fix:\n  " + "\n  ".join(errs))
        fix = client.interactions.create(
            model=model,
            system_instruction=system_instruction,
            previous_interaction_id=draft.id,
            input=(
                "The JSON failed validation with these errors:\n- "
                + "\n- ".join(errs)
                + "\nReturn the corrected full episode JSON."
            ),
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": schema,
            },
        )
        ep = json.loads(fix.output_text)
        errs = make_episode.check(ep)
        if errs:
            raise SystemExit("Episode still failed validation:\n  " + "\n  ".join(errs))

    return ep


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--date",
        default=dt.datetime.now(TZ).date().isoformat(),
        help="Episode date YYYY-MM-DD (default: today in America/Toronto)",
    )
    ap.add_argument("--model", default=os.environ.get("GEMINI_MODEL", DEFAULT_MODEL))
    ap.add_argument("--force", action="store_true", help="Overwrite even if today's episode is already voiced")
    args = ap.parse_args()

    out_path = ROOT / "episodes" / f"{args.date}-en.json"
    if out_path.exists() and not args.force:
        existing = json.loads(out_path.read_text(encoding="utf-8"))
        if existing.get("lines_timed"):
            print(f"{out_path.name} already exists and is voiced; skipping (use --force to regenerate).")
            return

    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY environment variable is required.")

    ep = generate(args.date, args.model)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(ep, ensure_ascii=False, indent=1), encoding="utf-8")
    words = sum(len(l["say"].split()) for _, _, lines in make_episode.parts(ep) for l in lines)
    print(f"Wrote {out_path.relative_to(ROOT)}: {len(ep['news'])} stories, {words} words")


if __name__ == "__main__":
    main()
