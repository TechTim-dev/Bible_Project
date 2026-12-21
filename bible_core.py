"""Core data engine for the Bible Study Desk (offline KJV + optional API + commentary + apologetics + church fathers)."""

from __future__ import annotations

import datetime
import json
import os
import random
import re
import sys
from typing import Any
from urllib.parse import quote

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

if getattr(sys, "frozen", False):
    RESOURCE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    USER_DATA_DIR = os.path.dirname(sys.executable)
else:
    RESOURCE_DIR = os.path.dirname(os.path.abspath(__file__))
    USER_DATA_DIR = RESOURCE_DIR

BASE_DIR = RESOURCE_DIR
BIBLE_DATA_DIR = os.path.join(RESOURCE_DIR, "Bible-kjv-master")
STUDY_LIBRARY_FILE = os.path.join(RESOURCE_DIR, "study_library.json")
MARK_COMMENTARY_FILE = os.path.join(RESOURCE_DIR, "Mark_Chapter1_Commentary.json")
BOOKMARKS_FILE = os.path.join(USER_DATA_DIR, "bookmarks_study.json")
SETTINGS_FILE = os.path.join(USER_DATA_DIR, "study_settings.json")
ONLINE_CACHE_FILE = os.path.join(USER_DATA_DIR, "online_chapters_cache.json")

TRANSLATIONS = ["kjv", "web", "asv", "bbe"]

KEYWORDS = [
    "God", "Lord", "Jesus", "Christ", "Spirit",
    "love", "faith", "hope", "grace", "peace", "truth", "salvation",
]

# Maps lowercase aliases (with or without spaces/periods) -> canonical Books.json name
BOOK_NAME_MAP: dict[str, str] = {
    "genesis": "Genesis", "gen": "Genesis", "ge": "Genesis",
    "exodus": "Exodus", "exod": "Exodus", "ex": "Exodus",
    "leviticus": "Leviticus", "lev": "Leviticus", "le": "Leviticus",
    "numbers": "Numbers", "num": "Numbers", "nu": "Numbers",
    "deuteronomy": "Deuteronomy", "deut": "Deuteronomy", "dt": "Deuteronomy",
    "joshua": "Joshua", "josh": "Joshua", "jos": "Joshua",
    "judges": "Judges", "judg": "Judges", "jdg": "Judges",
    "ruth": "Ruth", "rth": "Ruth",
    "1 samuel": "1 Samuel", "1samuel": "1 Samuel", "1sam": "1 Samuel", "1sa": "1 Samuel", "i samuel": "1 Samuel",
    "2 samuel": "2 Samuel", "2samuel": "2 Samuel", "2sam": "2 Samuel", "2sa": "2 Samuel", "ii samuel": "2 Samuel",
    "1 kings": "1 Kings", "1kings": "1 Kings", "1kgs": "1 Kings", "1ki": "1 Kings", "i kings": "1 Kings",
    "2 kings": "2 Kings", "2kings": "2 Kings", "2kgs": "2 Kings", "2ki": "2 Kings", "ii kings": "2 Kings",
    "1 chronicles": "1 Chronicles", "1chronicles": "1 Chronicles", "1chr": "1 Chronicles", "1ch": "1 Chronicles",
    "2 chronicles": "2 Chronicles", "2chronicles": "2 Chronicles", "2chr": "2 Chronicles", "2ch": "2 Chronicles",
    "ezra": "Ezra", "ezr": "Ezra",
    "nehemiah": "Nehemiah", "neh": "Nehemiah",
    "esther": "Esther", "esth": "Esther", "est": "Esther",
    "job": "Job",
    "psalm": "Psalms", "psalms": "Psalms", "ps": "Psalms", "psa": "Psalms",
    "proverbs": "Proverbs", "prov": "Proverbs", "prv": "Proverbs", "pr": "Proverbs",
    "ecclesiastes": "Ecclesiastes", "eccl": "Ecclesiastes", "ecc": "Ecclesiastes",
    "song of solomon": "Song of Solomon", "song": "Song of Solomon", "sos": "Song of Solomon", "sol": "Song of Solomon",
    "isaiah": "Isaiah", "isa": "Isaiah",
    "jeremiah": "Jeremiah", "jer": "Jeremiah",
    "lamentations": "Lamentations", "lam": "Lamentations",
    "ezekiel": "Ezekiel", "ezek": "Ezekiel", "eze": "Ezekiel",
    "daniel": "Daniel", "dan": "Daniel",
    "hosea": "Hosea", "hos": "Hosea",
    "joel": "Joel",
    "amos": "Amos",
    "obadiah": "Obadiah", "obad": "Obadiah", "ob": "Obadiah",
    "jonah": "Jonah", "jon": "Jonah",
    "micah": "Micah", "mic": "Micah",
    "nahum": "Nahum", "nah": "Nahum",
    "habakkuk": "Habakkuk", "hab": "Habakkuk",
    "zephaniah": "Zephaniah", "zeph": "Zephaniah", "zep": "Zephaniah",
    "haggai": "Haggai", "hag": "Haggai",
    "zechariah": "Zechariah", "zech": "Zechariah", "zec": "Zechariah",
    "malachi": "Malachi", "mal": "Malachi",
    "matthew": "Matthew", "matt": "Matthew", "mat": "Matthew", "mt": "Matthew",
    "mark": "Mark", "mrk": "Mark", "mk": "Mark",
    "luke": "Luke", "luk": "Luke", "lk": "Luke",
    "john": "John", "jhn": "John", "jn": "John",
    "acts": "Acts", "act": "Acts",
    "romans": "Romans", "rom": "Romans", "ro": "Romans",
    "1 corinthians": "1 Corinthians", "1corinthians": "1 Corinthians", "1cor": "1 Corinthians", "1co": "1 Corinthians",
    "2 corinthians": "2 Corinthians", "2corinthians": "2 Corinthians", "2cor": "2 Corinthians", "2co": "2 Corinthians",
    "galatians": "Galatians", "gal": "Galatians",
    "ephesians": "Ephesians", "eph": "Ephesians",
    "philippians": "Philippians", "phil": "Philippians", "php": "Philippians",
    "colossians": "Colossians", "col": "Colossians",
    "1 thessalonians": "1 Thessalonians", "1thessalonians": "1 Thessalonians", "1thess": "1 Thessalonians", "1th": "1 Thessalonians",
    "2 thessalonians": "2 Thessalonians", "2thessalonians": "2 Thessalonians", "2thess": "2 Thessalonians", "2th": "2 Thessalonians",
    "1 timothy": "1 Timothy", "1timothy": "1 Timothy", "1tim": "1 Timothy", "1ti": "1 Timothy",
    "2 timothy": "2 Timothy", "2timothy": "2 Timothy", "2tim": "2 Timothy", "2ti": "2 Timothy",
    "titus": "Titus", "tit": "Titus",
    "philemon": "Philemon", "phlm": "Philemon", "phm": "Philemon",
    "hebrews": "Hebrews", "heb": "Hebrews",
    "james": "James", "jas": "James", "jm": "James",
    "1 peter": "1 Peter", "1peter": "1 Peter", "1pet": "1 Peter", "1pe": "1 Peter",
    "2 peter": "2 Peter", "2peter": "2 Peter", "2pet": "2 Peter", "2pe": "2 Peter",
    "1 john": "1 John", "1john": "1 John", "1jn": "1 John",
    "2 john": "2 John", "2john": "2 John", "2jn": "2 John",
    "3 john": "3 John", "3john": "3 John", "3jn": "3 John",
    "jude": "Jude",
    "revelation": "Revelation", "rev": "Revelation",
}

OT_BOOKS: set[str] = {
    "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy",
    "Joshua", "Judges", "Ruth", "1 Samuel", "2 Samuel", "1 Kings", "2 Kings",
    "1 Chronicles", "2 Chronicles", "Ezra", "Nehemiah", "Esther", "Job",
    "Psalms", "Proverbs", "Ecclesiastes", "Song of Solomon", "Isaiah",
    "Jeremiah", "Lamentations", "Ezekiel", "Daniel", "Hosea", "Joel", "Amos",
    "Obadiah", "Jonah", "Micah", "Nahum", "Habakkuk", "Zephaniah", "Haggai",
    "Zechariah", "Malachi",
}


class BibleCore:
    """Unified offline-first Bible, commentary, apologetics, and church fathers data store."""

    def __init__(self) -> None:
        self.book_order: list[str] = []
        self.bible_data: dict[str, dict[str, Any]] = {}
        self.flat_verses: list[dict[str, Any]] = []
        self.commentary: dict[str, dict[str, Any]] = {}
        self.apologetics: list[dict[str, Any]] = []
        self.church_fathers: list[dict[str, Any]] = []
        self.load_errors: list[str] = []

        self.load_bible()
        self.load_study_library()
        self.bookmarks: dict[str, dict[str, Any]] = self.load_bookmarks()
        self.settings: dict[str, Any] = self.load_settings()
        self.online_cache: dict[str, list[dict[str, Any]]] = self._load_online_cache()

    # ------------------------------------------------------------------ #
    # Data Loading
    # ------------------------------------------------------------------ #
    def _resolve_book_file(self, book_name: str) -> str | None:
        """Handles both spaced ('1 Samuel.json') and unspaced ('1Samuel.json') filenames."""
        candidates = [
            f"{book_name}.json",
            f"{book_name.replace(' ', '')}.json",
        ]
        for filename in candidates:
            full_path = os.path.join(BIBLE_DATA_DIR, filename)
            if os.path.exists(full_path):
                return full_path
        return None

    def load_bible(self) -> None:
        books_path = os.path.join(BIBLE_DATA_DIR, "Books.json")
        if not os.path.exists(books_path):
            self.load_errors.append(f"Books.json not found at {books_path}")
            return

        try:
            with open(books_path, "r", encoding="utf-8") as f:
                book_names = json.load(f)
        except Exception as exc:
            self.load_errors.append(f"Failed to read Books.json: {exc}")
            return

        self.book_order = []
        self.bible_data = {}
        self.flat_verses = []

        for book_name in book_names:
            path = self._resolve_book_file(book_name)
            if not path:
                self.load_errors.append(f"Missing book file for '{book_name}'")
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict) or "chapters" not in data:
                    self.load_errors.append(f"Invalid JSON structure in '{path}'")
                    continue
            except Exception as exc:
                self.load_errors.append(f"Error loading '{path}': {exc}")
                continue

            self.book_order.append(book_name)
            self.bible_data[book_name] = data
            for ch in data["chapters"]:
                ch_num = int(ch["chapter"])
                for v in ch["verses"]:
                    v_num = int(v["verse"])
                    self.flat_verses.append({
                        "book": book_name,
                        "chapter": ch_num,
                        "verse": v_num,
                        "reference": f"{book_name} {ch_num}:{v_num}",
                        "text": v["text"],
                    })

    def load_study_library(self) -> None:
        # 1. Load main study_library.json
        if os.path.exists(STUDY_LIBRARY_FILE):
            try:
                with open(STUDY_LIBRARY_FILE, "r", encoding="utf-8") as f:
                    lib = json.load(f)
                self.commentary = dict(lib.get("commentary", {}))
                self.apologetics = list(lib.get("apologetics", []))
                self.church_fathers = list(lib.get("church_fathers", []))
            except Exception as exc:
                self.load_errors.append(f"Error loading study_library.json: {exc}")

        # 2. Merge existing Mark_Chapter1_Commentary.json so none of the user's prior work is lost
        if os.path.exists(MARK_COMMENTARY_FILE):
            try:
                with open(MARK_COMMENTARY_FILE, "r", encoding="utf-8") as f:
                    mark = json.load(f)
                all_refs = [r.get("reference", "") for r in mark.get("references", [])]
                for section in mark.get("sections", []):
                    for sub in section.get("subsections", []):
                        for item in sub.get("verses", []):
                            v_label = item.get("verse", "")
                            comm_text = item.get("commentary", "")
                            if not v_label or not comm_text:
                                continue
                            # Expand range like "1:2-3" to each verse inside
                            m = re.match(r"(\d+):(\d+)(?:-(\d+))?", v_label)
                            if not m:
                                continue
                            ch = int(m.group(1))
                            v_start = int(m.group(2))
                            v_end = int(m.group(3)) if m.group(3) else v_start
                            matched_refs = [r for r in all_refs if r and r in comm_text]
                            for v_num in range(v_start, v_end + 1):
                                key = f"Mark {ch}:{v_num}"
                                self.commentary.setdefault(key, {
                                    "text": comm_text,
                                    "cross_refs": matched_refs,
                                })
            except Exception as exc:
                self.load_errors.append(f"Error loading Mark_Chapter1_Commentary.json: {exc}")

    # ------------------------------------------------------------------ #
    # Reference Parsing & Lookup
    # ------------------------------------------------------------------ #
    def normalize_book(self, raw_book: str) -> str | None:
        cleaned = raw_book.strip().lower().replace(".", "")
        cleaned = re.sub(r"\s+", " ", cleaned)
        if cleaned in BOOK_NAME_MAP:
            return BOOK_NAME_MAP[cleaned]
        collapsed = cleaned.replace(" ", "")
        if collapsed in BOOK_NAME_MAP:
            return BOOK_NAME_MAP[collapsed]
        # Exact case-insensitive match against loaded books
        for book in self.book_order:
            if book.lower() == cleaned:
                return book
        return None

    def parse_reference(self, ref_str: str) -> tuple[str | None, int | None, int | None, int | None]:
        """Parses 'John 3:16', '1 John 4:7-8', 'Mark 1', 'Mal. 3:1', 'II Kings 1:8'."""
        cleaned = re.sub(r"\s+", " ", ref_str.strip())
        # Normalize Roman numeral prefixes for books like "II Kings"
        cleaned = re.sub(r"^III\s+", "3 ", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"^II\s+", "2 ", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"^I\s+", "1 ", cleaned, flags=re.IGNORECASE)

        match = re.match(r"^([1-3]?\s*[a-zA-Z.\s]+?)\s*(\d+)(?::(\d+)(?:\s*-\s*(\d+))?)?$", cleaned)
        if not match:
            return None, None, None, None

        book_raw, ch_str, v_start_str, v_end_str = match.groups()
        book = self.normalize_book(book_raw)
        if not book:
            return None, None, None, None

        ch_num = int(ch_str)
        v_start = int(v_start_str) if v_start_str else None
        v_end = int(v_end_str) if v_end_str else v_start
        if v_start is not None and v_end is not None and v_start > v_end:
            return None, None, None, None
        return book, ch_num, v_start, v_end

    def get_chapter_count(self, book: str) -> int:
        data = self.bible_data.get(book)
        return len(data["chapters"]) if data else 0

    def get_chapter_verses(self, book: str, chapter: int) -> list[dict[str, Any]]:
        data = self.bible_data.get(book)
        if not data:
            return []
        ch_data = next((c for c in data["chapters"] if int(c["chapter"]) == chapter), None)
        if not ch_data:
            return []
        return [
            {"verse": int(v["verse"]), "text": v["text"], "reference": f"{book} {chapter}:{int(v['verse'])}"}
            for v in ch_data["verses"]
        ]

    def get_verse(self, ref_str: str) -> tuple[str | None, str]:
        """Returns (text, formatted_ref_or_error)."""
        book, ch_num, v_start, v_end = self.parse_reference(ref_str)
        if not book or ch_num is None:
            return None, f"Could not parse reference '{ref_str}'."
        verses = self.get_chapter_verses(book, ch_num)
        if not verses:
            max_ch = self.get_chapter_count(book)
            return None, f"Chapter {ch_num} not found in {book} (max: {max_ch})."
        if v_start is None:
            formatted = f"{book} {ch_num}"
            text = "\n".join(f"{v['verse']} {v['text']}" for v in verses)
            return text, formatted
        if not (1 <= v_start <= len(verses)):
            return None, f"Verse {v_start} not found in {book} {ch_num} (max: {len(verses)})."
        actual_end = min(v_end or v_start, len(verses))
        selected = verses[v_start - 1 : actual_end]
        if v_start == actual_end:
            formatted = f"{book} {ch_num}:{v_start}"
            return selected[0]["text"], formatted
        formatted = f"{book} {ch_num}:{v_start}-{actual_end}"
        return "\n".join(f"{v['verse']} {v['text']}" for v in selected), formatted

    def _load_online_cache(self) -> dict[str, list[dict[str, Any]]]:
        if not os.path.exists(ONLINE_CACHE_FILE):
            return {}
        try:
            with open(ONLINE_CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_online_cache(self) -> None:
        try:
            with open(ONLINE_CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(self.online_cache, f, ensure_ascii=False)
        except Exception:
            pass

    def get_chapter_online(
        self, book: str, chapter: int, version: str = "web"
    ) -> tuple[list[dict[str, Any]] | None, str]:
        """Fetches a structured chapter (with verse numbers) via bible-api.com and caches it locally."""
        ver = version.lower()
        cache_key = f"{ver}:{book}:{chapter}"
        if cache_key in self.online_cache:
            return self.online_cache[cache_key], f"{book} {chapter}"

        if requests is None:
            return None, "The 'requests' package is not available."

        encoded_ref = quote(f"{book} {chapter}")
        url = f"https://bible-api.com/{encoded_ref}?translation={ver}"
        try:
            resp = requests.get(url, timeout=10)
            if resp.status_code != 200:
                return None, f"Online lookup failed (HTTP {resp.status_code})."
            data = resp.json()
            raw_verses = data.get("verses") or []
            parsed: list[dict[str, Any]] = []
            for idx, item in enumerate(raw_verses, start=1):
                v_num = int(item.get("verse") or idx)
                v_text = re.sub(r"\s+", " ", (item.get("text") or "").strip())
                if v_text:
                    parsed.append({
                        "verse": v_num,
                        "text": v_text,
                        "reference": f"{book} {chapter}:{v_num}",
                    })
            if not parsed:
                # Fallback if API returned plain text without verses array
                plain = (data.get("text") or "").strip()
                if not plain:
                    return None, "No verse text returned."
                for idx, line in enumerate([ln.strip() for ln in plain.splitlines() if ln.strip()], start=1):
                    parsed.append({
                        "verse": idx,
                        "text": line,
                        "reference": f"{book} {chapter}:{idx}",
                    })

            self.online_cache[cache_key] = parsed
            self._save_online_cache()
            return parsed, data.get("reference") or f"{book} {chapter}"
        except Exception as exc:
            return None, f"Network error: {exc}"

    def get_verse_online(self, ref_str: str, version: str = "web") -> tuple[str | None, str]:
        """Optional online fetch via bible-api.com for single/range verse references."""
        if requests is None:
            return None, "The 'requests' package is not available."
        url = f"https://bible-api.com/{quote(ref_str)}?translation={version.lower()}"
        try:
            resp = requests.get(url, timeout=10)
            if resp.status_code != 200:
                return None, f"Online lookup failed (HTTP {resp.status_code})."
            data = resp.json()
            raw_verses = data.get("verses") or []
            if raw_verses:
                if len(raw_verses) == 1:
                    text = re.sub(r"\s+", " ", (raw_verses[0].get("text") or "").strip())
                else:
                    text = "\n".join(
                        f"{int(v.get('verse', i))} {re.sub(r'\\s+', ' ', (v.get('text') or '').strip())}"
                        for i, v in enumerate(raw_verses, start=1)
                    )
                return text, data.get("reference") or ref_str
            text = (data.get("text") or "").strip()
            ref = data.get("reference") or ref_str
            return (text, ref) if text else (None, "No verse text returned.")
        except Exception as exc:
            return None, f"Network error: {exc}"

    def get_commentary(self, reference: str) -> dict[str, Any] | None:
        return self.commentary.get(reference)

    def get_chapter_commentary_refs(self, book: str, chapter: int) -> set[int]:
        prefix = f"{book} {chapter}:"
        result: set[int] = set()
        for key in self.commentary:
            if key.startswith(prefix):
                try:
                    result.add(int(key.split(":")[1]))
                except (IndexError, ValueError):
                    pass
        return result

    def search_bible(
        self,
        query: str,
        scope: str = "All",
        book_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Case-insensitive substring search across all loaded verses."""
        q = query.strip()
        if not q:
            return []
        pattern = re.compile(re.escape(q), re.IGNORECASE)
        results: list[dict[str, Any]] = []
        for entry in self.flat_verses:
            b = entry["book"]
            if scope == "Old Testament" and b not in OT_BOOKS:
                continue
            if scope == "New Testament" and b in OT_BOOKS:
                continue
            if scope == "Book" and book_filter and b != book_filter:
                continue
            if pattern.search(entry["text"]):
                results.append(entry)
        return results

    def get_daily_verse(self, seed_offset: int = 0) -> dict[str, Any]:
        """Consistent Verse of the Day seeded by today's date (or offset to shuffle)."""
        curated = [
            "John 3:16", "Psalm 23:1", "Psalm 46:10", "Proverbs 3:5", "Isaiah 41:10",
            "Jeremiah 29:11", "Matthew 6:33", "Matthew 11:28", "Mark 10:45", "John 14:6",
            "Romans 5:8", "Romans 8:1", "Romans 8:28", "Romans 12:2", "1 Corinthians 13:4",
            "2 Corinthians 5:21", "2 Corinthians 12:9", "Galatians 5:22", "Ephesians 2:8",
            "Philippians 4:6", "Philippians 4:13", "Hebrews 11:1", "1 Peter 3:15", "1 John 1:9",
            "Revelation 21:4",
        ]
        if seed_offset == 0:
            rng = random.Random(datetime.date.today().toordinal())
            ref = rng.choice(curated)
            text, formatted = self.get_verse(ref)
            if text:
                return {"reference": formatted, "text": text, "commentary": self.get_commentary(formatted)}
        if self.flat_verses:
            rng = random.Random(datetime.date.today().toordinal() + seed_offset * 9973)
            entry = rng.choice(self.flat_verses)
            return {
                "reference": entry["reference"],
                "text": entry["text"],
                "commentary": self.get_commentary(entry["reference"]),
            }
        return {"reference": "John 3:16", "text": "", "commentary": None}

    def get_daily_father_gem(self, seed_offset: int = 0) -> dict[str, Any] | None:
        if not self.church_fathers:
            return None
        rng = random.Random(datetime.date.today().toordinal() + 42 + seed_offset * 1013)
        return rng.choice(self.church_fathers)

    # ------------------------------------------------------------------ #
    # Bookmarks & Settings
    # ------------------------------------------------------------------ #
    def load_bookmarks(self) -> dict[str, dict[str, Any]]:
        if not os.path.exists(BOOKMARKS_FILE):
            return {}
        try:
            with open(BOOKMARKS_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            normalized: dict[str, dict[str, Any]] = {}
            for ref, val in raw.items():
                if isinstance(val, str):
                    normalized[ref] = {"text": val, "version": "KJV", "note": "", "saved_at": ""}
                elif isinstance(val, dict):
                    normalized[ref] = {
                        "text": val.get("text", ""),
                        "version": val.get("version", "KJV"),
                        "note": val.get("note", ""),
                        "saved_at": val.get("saved_at", ""),
                    }
            return normalized
        except Exception:
            return {}

    def save_bookmarks(self) -> None:
        with open(BOOKMARKS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.bookmarks, f, indent=2, ensure_ascii=False)

    def add_bookmark(self, ref: str, text: str, version: str = "KJV", note: str = "") -> None:
        self.bookmarks[ref] = {
            "text": text,
            "version": version.upper(),
            "note": note,
            "saved_at": datetime.date.today().isoformat(),
        }
        self.save_bookmarks()

    def update_bookmark_note(self, ref: str, note: str) -> None:
        if ref in self.bookmarks:
            self.bookmarks[ref]["note"] = note
            self.save_bookmarks()

    def delete_bookmark(self, ref: str) -> None:
        if ref in self.bookmarks:
            del self.bookmarks[ref]
            self.save_bookmarks()

    def load_settings(self) -> dict[str, Any]:
        defaults = {
            "theme": "Warm Parchment & Olive",
            "last_book": "Mark",
            "last_chapter": 1,
            "last_verse": 1,
            "last_version": "kjv",
            "font_size": 15,
            "highlight_keywords": True,
            "geometry": "1240x800",
        }
        if not os.path.exists(SETTINGS_FILE):
            return defaults
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            defaults.update(data)
        except Exception:
            pass
        return defaults

    def save_settings(self) -> None:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, indent=2, ensure_ascii=False)
