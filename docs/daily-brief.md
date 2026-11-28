# Daily Brief: run book

The **Daily Brief Radio** automation follows this file every morning. It makes one English episode for today's date (America/Toronto) and puts it in the station. Edit this file to change the show; the automation reads it fresh on every run.

## The two briefs (what the listener asked for)

**Part 1 — Business & Tech** (`"section": "Business & Tech"`)

> Give me the top world, business, and tech headlines from the past 24 hours with summaries and any major overnight market moves. Furthermore to those headlines, add focus to each major and sub-regions of the world, with granular focus on Canada, USA, Japan, UK, and China. Include links to the sources for each item. End with one story worth reading in depth and why. Keep the whole thing scannable.

**Part 2 — War & Conflict** (`"section": "War & Conflict"`)

> Give me a daily intelligence brief on war and conflict developments from the past 24 hours, covering kinetic and conventional operations, cyber warfare and digital operations, and psychological, cognitive, and irregular warfare. Include links to the sources for each item. End with a deep-dive analysis of one key asymmetric or strategic development and why it matters. Keep the whole thing scannable.

## Steps

All paths are relative to the station folder `F:\AI Shit\ANTIGRAV\MyRadio`.

1. **Date.** `DATE` = today's date in America/Toronto (`YYYY-MM-DD`). If `episodes/DATE-en.json` already exists and has `lines_timed`, the episode is done: report that and stop.
2. **Research.** Search the web for news from the past 24 hours (before 6:00 AM ET today). Prefer primary and established outlets: Reuters, AP, Bloomberg, Financial Times, WSJ, BBC, CBC, Globe and Mail, NHK, Nikkei Asia, Japan Times, SCMP, Caixin, Al Jazeera, plus official sources (governments, central banks, militaries, CERT/CISA advisories, company releases). Open each article you use and confirm the URL is real and loads, and that the date falls within the window.
3. **Write** `episodes/DATE-en.json` with the story plan and rules below.
4. **Check:** `.tts\venv\Scripts\python.exe tools\make_episode.py episodes\DATE-en.json --check`. Fix every problem it lists.
5. **Make:** `.tts\venv\Scripts\python.exe tools\make_episode.py episodes\DATE-en.json`. This fetches link cards, voices the script with Kokoro, writes `audio/DATE-en.mp3`, and adds the episode to `episodes.json`. If link fetching fails (for example, no network), rerun with `--no-links`. Voicing takes a few minutes.
6. **Report** in your final message: the episode title, its length, the list of story labels, and anything you couldn't verify or left out. Don't commit or push anything.

## Story plan (the order of `news[]`)

Part 1 — Business & Tech. Each story: `"section": "Business & Tech"`.

| # | Story | Notes |
|---|---|---|
| 1–3 | Top world headlines | The biggest stories of the past 24 hours |
| 4 | Markets overnight | Asia close, Europe, US futures or close; FX (USD/CAD, USD/JPY, GBP/USD, USD/CNY), oil, gold, 10-year yields. Only figures stated in a source, with the time they refer to |
| 5–6 | Business | Deals, earnings, central banks, trade |
| 7–8 | Tech | AI, chips, platforms, regulation |
| 9–13 | Country focus | One story each, in this order, with the label starting with the country: `Canada: …`, `USA: …`, `Japan: …`, `UK: …`, `China: …`. Use the points for 2–3 more items from that country |
| 14–19 | Regional sweep | One story per region, labels starting with the region: `Europe`, `Middle East & North Africa`, `Sub-Saharan Africa`, `South & Central Asia`, `Asia-Pacific` (not Japan or China), `Latin America & Caribbean`. Use the points for sub-regions (e.g. Nordics, Gulf, Sahel, Southeast Asia, Andes). Put each point's source in `sources` |

Part 2 — War & Conflict. Each story: `"section": "War & Conflict"`. The first story's first line opens the part ("Now to part two: war and conflict.").

| # | Story | Notes |
|---|---|---|
| 20–22 | Kinetic & conventional | Front lines, strikes, deployments, ceasefires; label starts `Kinetic:` |
| 23–24 | Cyber & digital | Attacks, attributions, advisories, takedowns, space and electronic warfare; label starts `Cyber:` |
| 25–26 | Psychological, cognitive & irregular | Influence and disinformation operations, proxies, sabotage, insurgency; label starts `Irregular:` |
| 27 | Deep dive | Label starts `Deep dive:`. One key asymmetric or strategic development: what happened, why it matters, what to watch. 5–7 spoken lines, 3–4 points with details |

Skip a slot when there's no solid, sourced story for it. Never pad with old or unsourced news. If a single story counts as both "top world headline" and a country or region slot, use it once and fill the other slot with the next story.

**Opening** (2–3 lines): "Good morning, this is The Daily Brief. It's <Weekday>, <Month> <day>." Then say what's in the show: part one world, business and tech; part two war and conflict.

**Closing** (3–4 lines): the Part 1 **story worth reading in depth** and why it's worth the time. Set `highlight` to that story's index in `news`. End with "That's The Daily Brief. See you tomorrow."

**Title:** a short headline for the day's lead story (under 70 characters).

## Writing rules

- **JSON shape** (see `docs/formats.md`): `title`, `opening`, `news[]`, `closing`, `highlight`, `format: "monoradio/news-1"`. Each story: `section`, `label` (under 45 characters), `points` (2–4 short phrases, scannable), `details` (one sentence of context per point, or `null`), `lines` (2–4 spoken lines; the deep dive 5–7), `url` (the main source), and optionally `sources` (`[{"url", "title", "site"}]`) for the other items in that story. Don't write `lines_timed`, `segments`, `seconds`, `made_at`, or `link`; the tool makes them.
- **Spoken lines** are `{"say": …, "show": …}`. `show` is the normal subtitle text. `say` is written for the voice: spell out symbols and anything a TTS engine misreads ("S and P five hundred", "three point two percent", "one point five billion dollars", "the third quarter", "U S", "U K"). No parentheses, URLs or abbreviations with periods in `say`. Keep each line under about 30 words.
- **Length:** about 1,200–1,600 spoken words in all (8–11 minutes). Run `--check` to see the count.
- **Facts:** only what the sources say. Give numbers with their units and time frame. Attribute claims ("Ukraine says…", "according to Reuters…"). In Part 2, separate confirmed facts from one side's claims, and say when casualty figures or attributions are unverified. No graphic detail.
- **Sources:** every story has a `url` you opened and confirmed. Link to the article itself, not a search page or a homepage. Never invent or guess a URL.
- **Tone:** calm and neutral, like a morning radio newsreader. No opinions on who is right in a conflict; the "why it matters" parts explain consequences, not sides.
- The script is public material: nothing about the listener personally, and no secrets or keys.
