"""Fetch Omniglot Useful Phrases tables and MP3 audio into downloadable Anki .apkg and TSV decks."""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from apkg_builder import AnkiCardInput, write_apkg

BASE_DIR = Path(__file__).resolve().parent
OMNIGLOT_BASE = "https://www.omniglot.com"
INDEX_URL = f"{OMNIGLOT_BASE}/language/phrases/index.htm"
USER_AGENT = "Mozilla/5.0 (compatible; OmniglotAnkiBuilder/1.0)"

DEFAULT_LANGUAGES = [
    "basque.php",
    "galician.php",
    "catalan.php",
    "greek.php",
    "russian.php",
    "mandarin.php",
    "japanese.php",
    "italian.php",
    "french.php",
    "hebrew.php",
]

FRONT_HTML = """
<div class="meta">Omniglot · {{Language}}</div>
<div class="trans">{{English}}</div>
""".strip()

BACK_HTML = """
{{FrontSide}}
<hr id="answer">
<div class="native">{{Phrase}}</div>
<div class="media">{{Audio}}</div>
<div class="meta"><a href="{{SourceURL}}">Omniglot Source</a></div>
""".strip()


@dataclass
class PhraseRow:
    language: str
    slug: str
    english: str
    phrase: str
    audio_urls: list[str]
    source_url: str


class PhraseTableParser(HTMLParser):
    """Parse Omniglot two-column useful phrase tables cleanly with stdlib HTMLParser."""

    def __init__(self) -> None:
        super().__init__()
        self._in_td = False
        self._cur_text: list[str] = []
        self._cur_hrefs: list[str] = []
        self._cur_row: list[tuple[str, list[str]]] = []
        self.rows: list[list[tuple[str, list[str]]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag == "tr":
            self._cur_row = []
        elif tag in ("td", "th"):
            self._in_td = True
            self._cur_text = []
            self._cur_hrefs = []
        elif tag == "a" and self._in_td and attr_map.get("href"):
            self._cur_hrefs.append(attr_map["href"] or "")
        elif tag == "br" and self._in_td:
            self._cur_text.append(" / ")

    def handle_data(self, data: str) -> None:
        if self._in_td:
            self._cur_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._in_td:
            self._in_td = False
            text = re.sub(r"\s+", " ", html.unescape("".join(self._cur_text))).strip(" /")
            self._cur_row.append((text, list(self._cur_hrefs)))
        elif tag == "tr" and self._cur_row:
            self.rows.append(self._cur_row)
            self._cur_row = []


def fetch_bytes(url: str) -> bytes:
    """Download URL via urllib, falling back to Windows curl.exe when CA bundle is missing."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read()
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, ssl.SSLCertVerificationError):
            return subprocess.check_output(["curl.exe", "-fsSL", "-A", USER_AGENT, url], timeout=25)
        raise


def list_available_languages() -> list[str]:
    """Return sorted language phrase page slugs linked from Omniglot's phrase index."""
    raw = fetch_bytes(INDEX_URL).decode("utf-8", errors="replace")
    slugs = sorted(
        {
            m.lower()
            for m in re.findall(r"/language/phrases/([a-z0-9_-]+\.(?:php|htm))", raw, re.I)
            if m.lower() != "index.htm"
        }
    )
    return slugs


def slug_to_label(slug: str) -> str:
    stem = slug.rsplit(".", 1)[0].replace("_", " ").replace("-", " ")
    return " ".join(w.capitalize() for w in stem.split())


def scrape_language_phrases(slug: str) -> list[PhraseRow]:
    """Fetch and parse all useful phrase rows for one Omniglot language page."""
    url = f"{OMNIGLOT_BASE}/language/phrases/{slug}"
    raw_html = fetch_bytes(url).decode("utf-8", errors="replace")
    parser = PhraseTableParser()
    parser.feed(raw_html)

    lang_label = slug_to_label(slug)
    parsed: list[PhraseRow] = []

    for row in parser.rows:
        if len(row) < 2:
            continue
        eng_text, _ = row[0]
        target_text, target_hrefs = row[1]
        if not eng_text or not target_text:
            continue
        if eng_text.lower() == "english":
            # Extract clean language header if Omniglot provides one without parenthetical notes bloat
            continue
        if eng_text.lower().startswith(("useful ", "phrases ", "key to ")):
            continue

        mp3_urls = [
            urllib.parse.urljoin(OMNIGLOT_BASE, href)
            for href in target_hrefs
            if href.lower().endswith(".mp3")
        ]
        parsed.append(
            PhraseRow(
                language=lang_label,
                slug=slug,
                english=eng_text,
                phrase=target_text,
                audio_urls=mp3_urls,
                source_url=url,
            )
        )

    return parsed


def download_mp3(url: str, dest: Path) -> bool:
    if dest.is_file() and dest.stat().st_size > 0:
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = fetch_bytes(url)
        if data:
            dest.write_bytes(data)
            return True
    except Exception:
        return False
    return False


def build_outputs(
    slugs: list[str],
    output_dir: Path,
    apkg_name: str,
    download_audio: bool,
    max_audio_per_lang: int,
    delay_sec: float,
) -> None:
    media_cache = BASE_DIR / "media_cache"
    all_rows: list[PhraseRow] = []
    anki_cards: list[AnkiCardInput] = []

    for slug in slugs:
        rows = scrape_language_phrases(slug)
        print(f"Fetched {slug:20s} -> {len(rows):3d} phrases")
        all_rows.extend(rows)

        audio_saved = 0
        slug_prefix = slug.rsplit(".", 1)[0]
        for idx, row in enumerate(rows, start=1):
            local_files: list[Path] = []
            audio_tags: list[str] = []
            if download_audio and row.audio_urls and audio_saved < max_audio_per_lang:
                first_url = row.audio_urls[0]
                fname = f"omniglot_{slug_prefix}_{Path(urllib.parse.urlparse(first_url).path).name}"
                dest = media_cache / slug_prefix / fname
                if download_mp3(first_url, dest):
                    local_files.append(dest)
                    audio_tags.append(f"[sound:{dest.name}]")
                    audio_saved += 1
                    if delay_sec > 0:
                        time.sleep(delay_sec * 0.4)

            anki_cards.append(
                AnkiCardInput(
                    deck_name=f"Omniglot Useful Phrases::{row.language}",
                    guid_seed=f"omniglot:{slug}:{idx}:{row.english}",
                    fields=[
                        row.english,
                        row.phrase,
                        row.language,
                        " ".join(audio_tags),
                        row.source_url,
                    ],
                    tags=["omniglot", slug_prefix],
                    media_paths=local_files,
                )
            )
        if delay_sec > 0:
            time.sleep(delay_sec)

    output_dir.mkdir(parents=True, exist_ok=True)
    tsv_path = output_dir / "omniglot_phrases.tsv"
    with tsv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, delimiter="\t")
        writer.writerow(["#deck column:1"])
        writer.writerow(["TargetDeck", "English", "Phrase", "Language", "Audio", "SourceURL"])
        for card in anki_cards:
            writer.writerow([card.deck_name, *card.fields])

    json_path = output_dir / "omniglot_phrases.json"
    json_path.write_text(
        json.dumps([r.__dict__ for r in all_rows], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    apkg_path = output_dir / apkg_name
    notes_count, media_count = write_apkg(
        output_apkg=apkg_path,
        model_name="Omniglot Useful Phrase Note",
        field_names=["English", "Phrase", "Language", "Audio", "SourceURL"],
        front_html=FRONT_HTML,
        back_html=BACK_HTML,
        cards=anki_cards,
    )
    print(f"Built {apkg_path} ({notes_count} cards, {media_count} audio files)")
    print(f"Built {tsv_path} and {json_path}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scrape Omniglot Useful Phrases into Anki .apkg and TSV decks.")
    parser.add_argument("--list-languages", action="store_true", help="Print all ~395 Omniglot phrase slugs and exit.")
    parser.add_argument(
        "--languages",
        nargs="+",
        default=DEFAULT_LANGUAGES,
        help="Omniglot phrase page filenames (e.g. basque.php greek.php mandarin.php).",
    )
    parser.add_argument("--output-dir", type=Path, default=BASE_DIR / "output", help="Output directory.")
    parser.add_argument("--apkg-name", default="Omniglot_Polyglot_Phrases.apkg", help="Output .apkg filename.")
    parser.add_argument("--download-audio", action="store_true", help="Download MP3 recordings into the .apkg.")
    parser.add_argument(
        "--max-audio-per-lang",
        type=int,
        default=15,
        help="Max MP3 clips downloaded per language when --download-audio is set (default: 15).",
    )
    parser.add_argument("--delay", type=float, default=0.2, help="Polite delay in seconds between requests.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.list_languages:
        slugs = list_available_languages()
        print(f"Found {len(slugs)} Omniglot phrase pages:")
        print("\n".join(slugs))
        return

    build_outputs(
        slugs=args.languages,
        output_dir=args.output_dir,
        apkg_name=args.apkg_name,
        download_audio=args.download_audio,
        max_audio_per_lang=args.max_audio_per_lang,
        delay_sec=args.delay,
    )


if __name__ == "__main__":
    main()
