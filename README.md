# The Daily Brief

[![ON AIR — The Daily Brief](https://img.shields.io/badge/%E2%96%B6%20ON%20AIR-The%20Daily%20Brief-ffd028?style=for-the-badge&labelColor=ff4468)](https://axoim.github.io/MyRadio/)

A [myradio](docs/myradio-README.ja.md) station hosted on GitHub Pages. A character reads one episode every morning at 6:00 AM (America/Toronto), in two parts:

1. **Business & Tech:** the top world, business and tech headlines from the past 24 hours, overnight market moves, and a sweep of every major region and sub-region, with a closer look at Canada, the USA, Japan, the UK and China. It ends with one story worth reading in depth.
2. **War & Conflict:** an intelligence brief covering kinetic and conventional operations, cyber and digital operations, and psychological, cognitive and irregular warfare. It ends with a deep dive into one asymmetric or strategic development.

Every story links its sources.

## Listen

Double-click `start-radio.bat`. It serves the station at http://localhost:8000/ and opens it in your browser.

## How an episode is made

- A scheduled Antigravity automation, **Daily Brief Radio**, follows [docs/daily-brief.md](docs/daily-brief.md): it researches the news, then writes `episodes/<date>-en.json`.
- [tools/make_episode.py](tools/make_episode.py) checks the script, fetches link cards, voices it with Kokoro (offline, voice `af_heart`), writes `audio/<date>-en.mp3`, and adds the episode to `episodes.json`.
- Voice setup (one time): a Python 3.13 venv in `.tts/venv` (packages in `tools/requirements-tts.txt`) and the Kokoro model files in `.tts/models/`. Both are git-ignored.

Episode JSON format: [docs/formats.md](docs/formats.md). The sample station's episodes and audio are archived in `_sample/` (git-ignored).

## Credits

- Player and station format: myradio (see [docs/myradio-README.ja.md](docs/myradio-README.ja.md) for its license and the sample character's terms of use)
- Voice: Kokoro-82M (Apache-2.0), voice `af_heart`
- Character: the myradio sample character (AI-generated)
