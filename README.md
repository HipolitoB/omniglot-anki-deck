# Omniglot Useful Phrases extractor — Python Fetcher & Anki Deck Builder.

Zero-dependency Python tool that scrapes **Omniglot Useful Foreign Phrases** tables and native speaker MP3 recordings across **395+ languages** (`https://www.omniglot.com/language/phrases/`) and packages them into **1-click downloadable Anki `.apkg` decks**, `.tsv` imports, and JSON datasets.

---

## Direct Anki Deck Download (`.apkg`)

| Deck | Languages Included | Download |
|---|---|---|
| **Omniglot 10-Language Polyglot Pack** | **Basque · Galician · Catalan · Greek · Russian · Mandarin · Japanese · Italian · French · Hebrew** (with embedded native MP3 clips) | [Download from Latest Release](https://github.com/HipolitoB/omniglot-anki-deck/releases/latest) · [Repo copy (`output/`)](./output/Omniglot_Polyglot_Phrases.apkg) |
| **Phrases TSV / JSON** | All fetched phrase rows with Omniglot source links | [`output/omniglot_phrases.tsv`](./output/omniglot_phrases.tsv) · [`output/omniglot_phrases.json`](./output/omniglot_phrases.json) |

> **Import into Anki:** Double-click `Omniglot_Polyglot_Phrases.apkg` (or Anki → `File → Import...`). Audio clips are bundled directly inside the `.apkg`.

---

## Quick Usage (Zero `pip` Dependencies)

```powershell
# 1. List all ~395 available Omniglot phrase pages
python omniglot_fetcher.py --list-languages

# 2. Build the default 10-language pack with MP3 audio
python omniglot_fetcher.py --download-audio --max-audio-per-lang 15

# 3. Build a custom deck for any language slugs
python omniglot_fetcher.py --languages basque.php galician.php greek.php --download-audio --max-audio-per-lang 30 --apkg-name Custom_Omniglot.apkg
```
