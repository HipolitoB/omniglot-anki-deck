# omniglot-anki-deck

[![CI](https://github.com/HipolitoB/omniglot-anki-deck/actions/workflows/ci.yml/badge.svg)](https://github.com/HipolitoB/omniglot-anki-deck/actions/workflows/ci.yml)

## About

`omniglot-anki-deck` is a zero-dependency Python utility that extracts *Omniglot* Useful Foreign Phrases and native speaker MP3 recordings across 395+ languages and compiles them into multi-subdeck Anki `.apkg` packages.

## Download

📦 **[Download the ready-to-import `.apkg` deck from the latest release](https://github.com/HipolitoB/omniglot-anki-deck/releases/latest)** — then open it in Anki via *File → Import*.

## Features

- **Automated Phrase & Audio Extraction (`omniglot_fetcher.py`):** Fetches multilingual phrase tables and paired MP3 pronunciations.
- **Stdlib `.apkg` Packager (`apkg_builder.py`):** Builds clean Anki packages without external dependencies.

## How to Use

### Run Smoke Tests

```bash
python -m unittest discover -s tests -v
```
