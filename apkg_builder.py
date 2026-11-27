"""Zero-dependency Python standard-library Anki .apkg archive builder."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path


DEFAULT_CSS = """
.card {
  font-family: "Segoe UI", Arial, sans-serif;
  font-size: 20px;
  text-align: center;
  color: #e8eef5;
  background-color: #161b22;
  padding: 24px;
}
.meta { font-size: 13px; color: #8b949e; text-transform: uppercase; letter-spacing: 0.06em; }
.native { font-size: 25px; font-weight: 700; margin: 14px 0 8px; color: #ffffff; }
.roman { font-size: 16px; color: #79c0ff; font-style: italic; margin-bottom: 10px; }
.trans { font-size: 22px; color: #7ee787; margin-top: 12px; }
.media { margin-top: 14px; }
hr { border: none; border-top: 1px solid #30363d; margin: 16px 0; }
a { color: #79c0ff; text-decoration: none; font-size: 12px; }
""".strip()


@dataclass
class AnkiCardInput:
    deck_name: str
    guid_seed: str
    fields: list[str]
    tags: list[str]
    media_paths: list[Path]


def stable_id(seed: str, floor: int = 1_000_000_000) -> int:
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()
    return floor + (int(digest[:10], 16) % 9_000_000_000)


def short_guid(seed: str) -> str:
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:10]


def field_checksum(first_field: str) -> int:
    return int(hashlib.sha1(first_field.encode("utf-8")).hexdigest()[:8], 16)


def write_apkg(
    output_apkg: Path,
    model_name: str,
    field_names: list[str],
    front_html: str,
    back_html: str,
    cards: list[AnkiCardInput],
    css: str = DEFAULT_CSS,
) -> tuple[int, int]:
    """Package cards and media files into an Anki .apkg zip archive."""
    now_sec = int(time.time())
    model_id = stable_id(f"model:{model_name}")
    deck_ids: dict[str, int] = {"Default": 1}

    for item in cards:
        parts = item.deck_name.split("::")
        for idx in range(1, len(parts) + 1):
            sub_name = "::".join(parts[:idx])
            if sub_name not in deck_ids:
                deck_ids[sub_name] = stable_id(f"deck:{sub_name}")

    decks_json = {
        str(did): {
            "id": did,
            "name": name,
            "mod": now_sec,
            "usn": 0,
            "lrnToday": [0, 0],
            "revToday": [0, 0],
            "newToday": [0, 0],
            "timeToday": [0, 0],
            "collapsed": False,
            "browserCollapsed": False,
            "desc": "",
            "dyn": 0,
            "conf": 1,
            "extendNew": 10,
            "extendRev": 50,
        }
        for name, did in deck_ids.items()
    }

    models_json = {
        str(model_id): {
            "id": model_id,
            "name": model_name,
            "type": 0,
            "mod": now_sec,
            "usn": 0,
            "sortf": 0,
            "did": next(iter(deck_ids.values())),
            "tmpls": [
                {
                    "name": "Card 1",
                    "ord": 0,
                    "qfmt": front_html,
                    "afmt": back_html,
                    "bqfmt": "",
                    "bafmt": "",
                    "did": None,
                    "bfont": "",
                    "bsize": 0,
                }
            ],
            "flds": [
                {
                    "name": fname,
                    "ord": idx,
                    "sticky": False,
                    "rtl": False,
                    "font": "Arial",
                    "size": 20,
                    "media": [],
                }
                for idx, fname in enumerate(field_names)
            ],
            "css": css,
            "latexPre": "",
            "latexPost": "",
            "latexsvg": False,
            "req": [[0, "any", [0]]],
            "tags": [],
        }
    }

    dconf_json = {
        "1": {
            "id": 1,
            "name": "Default",
            "mod": 0,
            "usn": 0,
            "maxTaken": 60,
            "autoplay": True,
            "timer": 0,
            "replayq": True,
            "new": {
                "bury": True,
                "delays": [1, 10],
                "initialFactor": 2500,
                "ints": [1, 4, 7],
                "order": 1,
                "perDay": 20,
            },
            "rev": {
                "bury": True,
                "ease4": 1.3,
                "fuzz": 0.05,
                "ivlFct": 1,
                "maxIvl": 36500,
                "minSpace": 1,
                "perDay": 200,
            },
            "lapse": {
                "delays": [10],
                "leechAction": 0,
                "leechFails": 8,
                "minInt": 1,
                "mult": 0,
            },
        }
    }

    conf_json = {
        "activeDecks": [1],
        "curDeck": 1,
        "newSpread": 0,
        "collapseTime": 1200,
        "timeLim": 0,
        "estTimes": True,
        "dueCounts": True,
        "curModel": str(model_id),
        "nextPos": len(cards) + 1,
        "sortType": "noteFld",
        "sortBackwards": False,
        "addToCur": True,
    }

    media_map: dict[str, Path] = {}
    media_names: dict[str, str] = {}
    seen_filename: set[str] = set()

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "collection.anki2"
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.executescript(
                """
                CREATE TABLE col (
                    id integer PRIMARY KEY, crt integer NOT NULL, mod integer NOT NULL,
                    scm integer NOT NULL, ver integer NOT NULL, dty integer NOT NULL,
                    usn integer NOT NULL, ls integer NOT NULL, conf text NOT NULL,
                    models text NOT NULL, decks text NOT NULL, dconf text NOT NULL,
                    tags text NOT NULL
                );
                CREATE TABLE notes (
                    id integer PRIMARY KEY, guid text NOT NULL, mid integer NOT NULL,
                    mod integer NOT NULL, usn integer NOT NULL, tags text NOT NULL,
                    flds text NOT NULL, sfld text NOT NULL, csum integer NOT NULL,
                    flags integer NOT NULL, data text NOT NULL
                );
                CREATE TABLE cards (
                    id integer PRIMARY KEY, nid integer NOT NULL, did integer NOT NULL,
                    ord integer NOT NULL, mod integer NOT NULL, usn integer NOT NULL,
                    type integer NOT NULL, queue integer NOT NULL, due integer NOT NULL,
                    ivl integer NOT NULL, factor integer NOT NULL, reps integer NOT NULL,
                    lapses integer NOT NULL, left integer NOT NULL, odue integer NOT NULL,
                    odid integer NOT NULL, flags integer NOT NULL, data text NOT NULL
                );
                CREATE TABLE revlog (
                    id integer PRIMARY KEY, cid integer NOT NULL, usn integer NOT NULL,
                    ease integer NOT NULL, ivl integer NOT NULL, lastIvl integer NOT NULL,
                    factor integer NOT NULL, time integer NOT NULL, type integer NOT NULL
                );
                CREATE TABLE graves (
                    usn integer NOT NULL, oid integer NOT NULL, type integer NOT NULL
                );
                CREATE INDEX ix_notes_usn ON notes (usn);
                CREATE INDEX ix_cards_usn ON cards (usn);
                CREATE INDEX ix_revlog_usn ON revlog (usn);
                CREATE INDEX ix_cards_nid ON cards (nid);
                CREATE INDEX ix_cards_sched ON cards (did, queue, due);
                CREATE INDEX ix_revlog_cid ON revlog (cid);
                CREATE INDEX ix_notes_csum ON notes (csum);
                """
            )

            cur.execute(
                "INSERT INTO col VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    1,
                    now_sec,
                    now_sec * 1000,
                    now_sec * 1000,
                    11,
                    0,
                    0,
                    0,
                    json.dumps(conf_json),
                    json.dumps(models_json),
                    json.dumps(decks_json),
                    json.dumps(dconf_json),
                    "{}",
                ),
            )

            base_ms = now_sec * 1000
            for idx, card in enumerate(cards, start=1):
                note_id = base_ms + idx
                card_id = base_ms + 100_000 + idx
                did = deck_ids[card.deck_name]
                padded = (card.fields + [""] * len(field_names))[: len(field_names)]
                flds = "\x1f".join(padded)
                tags_text = f" {' '.join(card.tags)} " if card.tags else ""
                cur.execute(
                    "INSERT INTO notes VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        note_id,
                        short_guid(card.guid_seed),
                        model_id,
                        now_sec,
                        -1,
                        tags_text,
                        flds,
                        padded[0],
                        field_checksum(padded[0]),
                        0,
                        "",
                    ),
                )
                cur.execute(
                    "INSERT INTO cards VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (card_id, note_id, did, 0, now_sec, -1, 0, 0, idx, 0, 0, 0, 0, 0, 0, 0, 0, ""),
                )

                for mpath in card.media_paths:
                    if mpath.is_file() and mpath.name not in seen_filename:
                        seen_filename.add(mpath.name)
                        key = str(len(media_names))
                        media_names[key] = mpath.name
                        media_map[key] = mpath

            conn.commit()
        finally:
            conn.close()

        output_apkg.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output_apkg, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(db_path, "collection.anki2")
            zf.writestr("media", json.dumps(media_names, ensure_ascii=False))
            for key, mpath in media_map.items():
                zf.write(mpath, key)

    return len(cards), len(media_names)
