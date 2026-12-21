# Bible Study Desk — Mugabi Life Ministries

A fast, offline-first desktop Bible reader and study companion built with Python and CustomTkinter.

## Features

- **Offline KJV Bible (All 66 Books / 31,102 Verses):** Loads local JSON files from `Bible-kjv-master/` with zero internet required. Supports spaced and unspaced numbered book names and abbreviations (e.g., `1 Cor 13:4`, `1corinthians 13:4`, `1co 13:4`, `Mal. 3:1`, `II Kings 1:8`).
- **Online Translations (`WEB`, `ASV`, `BBE`):** Fetches numbered chapters from `bible-api.com` in a background thread and caches them locally in `online_chapters_cache.json` for instant offline reuse.
- **4 Live-Switchable Themes:** Switch instantly from the sidebar (saved automatically in `study_settings.json`):
  - *Warm Parchment & Olive* (Dwell-inspired)
  - *Midnight Scholar* (Logos-inspired dark mode)
  - *Paper & Ink Classic* (Literal Word-inspired)
  - *Nordic Calm* (Cool slate & mist)
- **Scripture Reader & Study Drawer:**
  - Inline **Book & Chapter Quick-Picker** (`Mark 1 ▾`) with OT/NT pills
  - Real styled verse numbers, soft keyword highlighting toggle, and `◆` markers on verses with study notes
  - Toggleable right-hand **Study Notes** drawer showing commentary, clickable cross-references, and a related Early Church Father quote
- **Christian Answers to Objections (Apologetics Q&A):** 14 searchable, category-filtered answers covering the Problem of Evil, Trinity, Bible reliability, Resurrection, Science & Faith, Exclusivity of Christ, Hell & Justice, Old Testament ethics, Faith vs. Works, and more—each with clickable Scripture links and early church witness notes.
- **Early Church Fathers Gems:** 18 searchable, author-filtered quotes from Augustine, Athanasius, John Chrysostom, Irenaeus, Ignatius, Polycarp, Justin Martyr, Tertullian, Basil the Great, Gregory of Nazianzus, Clement of Rome, Clement of Alexandria, Cyprian, Jerome, Ambrose, and the Didache.
- **Full-Bible Search:** Substring/phrase search across all 66 books with scope filters (`All`, `Old Testament`, `New Testament`, `Book`), highlighted matches, and paginated *Load More*.
- **Bookmarks & Personal Study Notes:** Save verses (preserving translation and date), write personal notes, jump straight back to the verse, copy, or delete.
- **Daily Reflection:** Date-seeded *Verse of the Day* + *Early Church Father Gem* (stays consistent all day, with a *Shuffle Another* button).

## Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+G` / `Ctrl+L` | Focus Quick Jump in Reader |
| `Ctrl+F` | Open Full-Bible Search |
| `Ctrl+B` | Bookmark selected verse (in Reader) |
| `Alt+←` / `Alt+→` | Previous / Next chapter |
| `Ctrl++` / `Ctrl+-` | Increase / Decrease reading font size |
| `↑` / `↓` | Move selection inside lists |

## Running from Source

Requires Python 3.10+, `customtkinter`, and `requests`:

```powershell
python "C:\Users\HP\OneDrive\Desktop\Bible\study_desk.py"
```

## Running the Executable

Build or launch `dist\BibleStudyDesk.exe` (no Python installation required). User data (`bookmarks_study.json`, `study_settings.json`, `online_chapters_cache.json`) is stored right next to the `.exe`.

## Project Structure

| File / Folder | Purpose |
| --- | --- |
| `study_desk.py` | Main multi-theme CustomTkinter desktop UI |
| `bible_core.py` | Offline KJV loader, reference parser, search, online cache, commentary, bookmarks & settings engine |
| `study_library.json` | Editable commentary notes, Apologetics Q&A, and Early Church Fathers quotes |
| `Mark_Chapter1_Commentary.json` | Structured Mark Chapter 1 commentary (auto-merged with `study_library.json`) |
| `Bible-kjv-master/` | Complete KJV Bible JSON dataset (66 books) |
| `bookmarks_study.json` | Saved bookmarks & personal notes (auto-created) |
| `study_settings.json` | Theme, window geometry, font size, and last read position (auto-created) |
| `online_chapters_cache.json` | Cached online translation chapters (auto-created when using WEB/ASV/BBE) |

### Legacy Prototypes

Earlier CLI/GUI experiments remain untouched in the folder for reference: `app.py`, `app_gui.py`, `vs.py`, `offline_bible_cli.py`, `offline_gui.py`, `verse_explainer.py`, `new.py`, and `Gospel_of_Mark_Commentary_Summary.markdown`.

## Adding More Content

Edit `study_library.json` directly:
- Add verse commentary under `"commentary"` keyed by `"Book Chapter:Verse"`.
- Add apologetics entries under `"apologetics"`.
- Add quotes under `"church_fathers"`.
