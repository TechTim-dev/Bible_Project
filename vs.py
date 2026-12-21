import requests
import random
import json
import os
import re
import time
import sys
from threading import Thread
from itertools import cycle

# --- Style & Color Constants ---
C_END = '\033[0m'
C_BOLD = '\033[1m'
C_RED = '\033[91m'
C_GREEN = '\033[92m'
C_YELLOW = '\033[93m'
C_BLUE = '\033[94m'
C_MAGENTA = '\033[95m'
C_CYAN = '\033[96m'

BOOKMARKS_FILE = "bookmarks.json"
TRANSLATIONS = ['kjv', 'esv', 'web', 'bbe']

# Path to your local Bible JSON data (assuming Bible-kjv-master is in the same directory as app.py)
BIBLE_DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Bible-kjv-master")

# Global variable to store the loaded local Bible data
FULL_BIBLE_DATA = {}
SEARCHABLE_BIBLE_FLAT = []  # Flattened list for efficient searching

# Define a mapping for common book name variations and abbreviations
BOOK_NAME_MAP = {
    "genesis": "Genesis", "gen": "Genesis",
    "exodus": "Exodus", "ex": "Exodus",
    "leviticus": "Leviticus", "lev": "Leviticus",
    "numbers": "Numbers", "num": "Numbers",
    "deuteronomy": "Deuteronomy", "deut": "Deuteronomy",
    "joshua": "Joshua", "jos": "Joshua",
    "judges": "Judges", "jdg": "Judges",
    "ruth": "Ruth", "rth": "Ruth",
    "1 samuel": "1 Samuel", "1sa": "1 Samuel",
    "2 samuel": "2 Samuel", "2sa": "2 Samuel",
    "1 kings": "1 Kings", "1ki": "1 Kings",
    "2 kings": "2 Kings", "2ki": "2 Kings",
    "1 chronicles": "1 Chronicles", "1ch": "1 Chronicles",
    "2 chronicles": "2 Chronicles", "2ch": "2 Chronicles",
    "ezra": "Ezra",
    "nehemiah": "Nehemiah", "neh": "Nehemiah",
    "esther": "Esther", "est": "Esther",
    "job": "Job",
    "psalm": "Psalm", "ps": "Psalm", "psalms": "Psalm", 
    "proverbs": "Proverbs", "prv": "Proverbs",
    "ecclesiastes": "Ecclesiastes", "ecc": "Ecclesiastes",
    "song of solomon": "Song of Solomon", "sol": "Song of Solomon", "sos": "Song of Solomon",
    "isaiah": "Isaiah", "isa": "Isaiah",
    "jeremiah": "Jeremiah", "jer": "Jeremiah",
    "lamentations": "Lamentations", "lam": "Lamentations",
    "ezekiel": "Ezekiel", "eze": "Ezekiel",
    "daniel": "Daniel", "dan": "Daniel",
    "hosea": "Hosea", "hos": "Hosea",
    "joel": "Joel",
    "amos": "Amos",
    "obadiah": "Obadiah", "ob": "Obadiah",
    "jonah": "Jonah",
    "micah": "Micah", "mic": "Micah",
    "nahum": "Nahum", "nah": "Nahum",
    "habakkuk": "Habakkuk", "hab": "Habakkuk",
    "zephaniah": "Zephaniah", "zep": "Zephaniah",
    "haggai": "Haggai", "hag": "Haggai",
    "zechariah": "Zechariah", "zec": "Zechariah",
    "malachi": "Malachi", "mal": "Malachi",
    "matthew": "Matthew", "mat": "Matthew",
    "mark": "Mark", "mrk": "Mark",
    "luke": "Luke", "luk": "Luke",
    "john": "John", "jhn": "John",
    "acts": "Acts", "act": "Acts",
    "romans": "Romans", "rom": "Romans",
    "1 corinthians": "1 Corinthians", "1co": "1 Corinthians",
    "2 corinthians": "2 Corinthians", "2co": "2 Corinthians",
    "galatians": "Galatians", "gal": "Galatians",
    "ephesians": "Ephesians", "eph": "Ephesians",
    "philippians": "Philippians", "php": "Philippians",
    "colossians": "Colossians", "col": "Colossians",
    "1 thessalonians": "1 Thessalonians", "1th": "1 Thessalonians",
    "2 thessalonians": "2 Thessalonians", "2th": "2 Thessalonians",
    "1 timothy": "1 Timothy", "1ti": "1 Timothy",
    "2 timothy": "2 Timothy", "2ti": "2 Timothy",
    "titus": "Titus", "tit": "Titus",
    "philemon": "Philemon", "phm": "Philemon",
    "hebrews": "Hebrews", "heb": "Hebrews",
    "james": "James", "jas": "James",
    "1 peter": "1 Peter", "1pe": "1 Peter",
    "2 peter": "2 Peter", "2pe": "2 Peter",
    "1 john": "1 John", "1jn": "1 John",
    "2 john": "2 John", "2jn": "2 John",
    "3 john": "3 John", "3jn": "3 John",
    "jude": "Jude",
    "revelation": "Revelation", "rev": "Revelation"
}

# --- Helper Functions for UI ---
_spinner_running = False
def _spinner_task(message="Fetching data..."):
    """The task that runs in a separate thread to show a spinner."""
    spinner_chars = cycle(['/', '—', '\\', '|'])
    while _spinner_running:
        sys.stdout.write(f"\r{C_CYAN}⏳ {message} {next(spinner_chars)}{C_END}")
        sys.stdout.flush()
        time.sleep(0.1)
    try:
        terminal_width = os.get_terminal_size().columns
        sys.stdout.write('\r' + ' ' * terminal_width + '\r') 
    except OSError: 
        sys.stdout.write('\r' + ' ' * 40 + '\r') 
    sys.stdout.flush()

def with_spinner(message="Fetching data..."):
    """A decorator to show a spinner while a function executes."""
    def decorator(func):
        def wrapper(*args, **kwargs):
            global _spinner_running
            _spinner_running = True
            spinner_thread = Thread(target=_spinner_task, args=(message,)) 
            spinner_thread.start()
            
            result = func(*args, **kwargs)
            
            _spinner_running = False
            spinner_thread.join()
            return result
        return wrapper
    return decorator

def clear_screen():
    """Clears the terminal screen."""
    os.system('cls' if os.name == 'nt' else 'clear')

def print_boxed(title, content, color=C_MAGENTA):
    """Prints content inside a nicely formatted box."""
    lines = content.strip().split('\n')
    max_len = max(len(line) for line in lines) if lines else 0
    max_len = max(max_len, len(title))
    
    print(f"{color}╭{'─' * (max_len + 2)}╮{C_END}")
    print(f"{color}│ {C_BOLD}{title.center(max_len)}{C_END}{color} │{C_END}")
    print(f"{color}├{'─' * (max_len + 2)}┤{C_END}")
    for line in lines:
        print(f"{color}│ {line.ljust(max_len)} │{C_END}")
    print(f"{color}╰{'─' * (max_len + 2)}╯{C_END}")

# --- Local Data Loading and Parsing ---
@with_spinner(message="Loading local Bible data...")
def load_all_local_bible_data():
    """
    Loads all KJV Bible data from local JSON files into a global dictionary.
    Also creates a flattened list for efficient full-text searching.
    """
    global FULL_BIBLE_DATA
    global SEARCHABLE_BIBLE_FLAT
    
    local_bible_data = {}
    searchable_flat_list = []

    # Check if the Bible data directory exists
    if not os.path.exists(BIBLE_DATA_DIR):
        print(f"\n{C_RED}❌ Error: Bible data directory not found at '{os.path.abspath(BIBLE_DATA_DIR)}'.{C_END}")
        return None

    books_list_path = os.path.join(BIBLE_DATA_DIR, "Books.json")
    if not os.path.exists(books_list_path):
        print(f"\n{C_RED}❌ Error: Books.json not found at '{os.path.abspath(books_list_path)}'. Check 'Bible-kjv-master' folder contents.{C_END}")
        return None

    try:
        with open(books_list_path, 'r', encoding='utf-8') as f:
            books_meta = json.load(f)

        for book_meta in books_meta:
            book_name_full = book_meta['book']
            book_file_path = os.path.join(BIBLE_DATA_DIR, f"{book_name_full}.json")
            
            if not os.path.exists(book_file_path):
                print(f"\n{C_YELLOW}⚠️ Warning: Book file '{book_file_path}' not found. Skipping '{book_name_full}'.{C_END}")
                continue
            
            try:
                with open(book_file_path, 'r', encoding='utf-8') as f:
                    book_data = json.load(f)
                    if isinstance(book_data, list) and len(book_data) > 0:
                        book_data = book_data[0]  # The JSON often contains a list with one dict
            except (json.JSONDecodeError, IndexError) as e:
                print(f"\n{C_YELLOW}⚠️ Warning: Error loading book '{book_name_full}': {str(e)}. Skipping.{C_END}")
                continue

            if 'chapters' not in book_data:
                print(f"\n{C_YELLOW}⚠️ Warning: Book '{book_name_full}' has no chapters data. Skipping.{C_END}")
                continue

            local_bible_data[book_name_full] = book_data

            # Flatten for search
            for chapter_idx, chapter_verses in enumerate(book_data['chapters']):
                for verse_idx, verse_text in enumerate(chapter_verses):
                    reference = f"{book_name_full} {chapter_idx + 1}:{verse_idx + 1}"
                    searchable_flat_list.append({'reference': reference, 'text': verse_text})
        
        FULL_BIBLE_DATA = local_bible_data
        SEARCHABLE_BIBLE_FLAT = searchable_flat_list
        return local_bible_data

    except Exception as e:
        print(f"\n{C_RED}❌ CRITICAL ERROR loading local Bible data from '{os.path.abspath(BIBLE_DATA_DIR)}': {type(e).__name__} - {str(e)}. Data might be corrupt or malformed.{C_END}")
        return None

def _parse_reference(reference_string):
    """
    Parses a Bible reference string into components.
    Returns (book_name_standardized, chapter_start, verse_start, verse_end)
    Handles 'John 3:16', 'John 3', 'John 3:16-18', 'Psalm 23'
    """
    if not reference_string:
        return None, None, None, None

    ref_lower = reference_string.lower().strip()

    # Try to match common patterns: Book Chapter:Verse, Book Chapter:Verse-Verse, Book Chapter
    match = re.match(r"([a-z0-9\s]+?)\s*(\d+)(?::(\d+)(?:-(\d+))?)?$", ref_lower)
    if not match:
        print(f"{C_YELLOW}DEBUG: _parse_reference: Failed to match '{reference_string}'.{C_END}")
        return None, None, None, None  # Invalid format

    book_part, chapter_str, verse_start_str, verse_end_str = match.groups()
    
    # Clean up book part (remove any extra spaces)
    book_part = book_part.strip()
    
    # Find the standardized book name
    book_name_standardized = BOOK_NAME_MAP.get(book_part, None)
    if not book_name_standardized:
        # Try to find a match with numbers (e.g., "1john" -> "1 john")
        book_part_with_space = re.sub(r"(\d)([a-z])", r"\1 \2", book_part)
        book_name_standardized = BOOK_NAME_MAP.get(book_part_with_space, book_part.title())
    
    try:
        chapter_num = int(chapter_str)
        verse_start = int(verse_start_str) if verse_start_str else 1
        verse_end = int(verse_end_str) if verse_end_str else verse_start
    except (ValueError, TypeError) as e:
        print(f"{C_RED}DEBUG: _parse_reference: Failed to convert chapter/verse to int: {e}. Ref: '{reference_string}'{C_END}")
        return None, None, None, None  # Parsing error

    return book_name_standardized, chapter_num, verse_start, verse_end

def get_verse_from_local(reference):
    """
    Fetches a verse or range of verses from the locally loaded KJV Bible data.
    """
    if not reference:
        return None, "No reference provided."

    book_name, chapter_num, verse_start, verse_end = _parse_reference(reference)
    
    if not book_name:
        return None, f"Could not identify book in reference: '{reference}'"
    if not chapter_num:
        return None, f"Could not identify chapter in reference: '{reference}'"
    if not verse_start:
        return None, f"Could not identify verse in reference: '{reference}'"

    book_data = FULL_BIBLE_DATA.get(book_name)
    if not book_data:
        return None, f"Book '{book_name}' not found in local data. Check book name or KJV version."

    # Validate chapter number
    if chapter_num < 1 or chapter_num > len(book_data['chapters']):
        return None, f"Chapter {chapter_num} not found in {book_name}. Max chapter is {len(book_data['chapters'])}."

    chapter_verses = book_data['chapters'][chapter_num - 1]
    
    # Validate verse numbers
    if verse_start < 1 or verse_start > len(chapter_verses):
        return None, f"Verse {verse_start} not found in {book_name} {chapter_num}. Max verse is {len(chapter_verses)}."
    
    verse_end = min(verse_end, len(chapter_verses))

    verse_texts = []
    for i in range(verse_start - 1, verse_end):
        verse_texts.append(f"{i+1} {chapter_verses[i]}")

    if verse_start == verse_end:
        formatted_reference = f"{book_name} {chapter_num}:{verse_start}"
    else:
        formatted_reference = f"{book_name} {chapter_num}:{verse_start}-{verse_end}"

    return "\n".join(verse_texts), formatted_reference

# --- Core App Logic ---
@with_spinner(message="Fetching verse...")
def get_verse(reference, version='kjv'):
    """
    Fetches a verse from the bible-api.com API.
    Falls back to local KJV data if API fails and version is KJV.
    """
    if not reference:
        return "error", "No reference provided."

    # First try the API
    try:
        url = f"https://bible-api.com/{reference}?translation={version}"
        response = requests.get(url, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            return data.get('text'), data.get('reference', reference)
        
        # If API returns non-200 but no exception, try local if KJV
        if version.lower() == 'kjv' and FULL_BIBLE_DATA:
            text, ref_out = get_verse_from_local(reference)
            if text:
                return text, ref_out
            return "error", ref_out if ref_out else "Verse not found in local data."
            
        return "error", f"API returned status {response.status_code} and no local fallback available."

    except requests.exceptions.RequestException as e:
        # Network error - try local fallback if KJV
        if version.lower() == 'kjv' and FULL_BIBLE_DATA:
            text, ref_out = get_verse_from_local(reference)
            if text:
                return text, ref_out
            return "error", ref_out if ref_out else "Verse not found in local data."
            
        return "error", f"Network error: {str(e)}. Could not connect to API and no local KJV fallback available."

def load_bookmarks():
    """Loads bookmarks from a JSON file."""
    if not os.path.exists(BOOKMARKS_FILE):
        return {}

    try:
        with open(BOOKMARKS_FILE, 'r') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {}

def save_bookmarks(bookmarks):
    """Saves bookmarks to a JSON file."""
    try:
        with open(BOOKMARKS_FILE, 'w') as f:
            json.dump(bookmarks, f, indent=4)
    except IOError as e:
        print(f"{C_RED}❌ Error saving bookmarks: {str(e)}{C_END}")

def highlight_keywords(text, keywords):
    """Highlights a list of keywords in a string using ANSI escape codes."""
    if not keywords or not text:
        return text
    
    try:
        pattern = re.compile(r'\b(?:' + '|'.join(re.escape(kw) for kw in keywords) + r')\b', re.IGNORECASE)
        highlighted_text = pattern.sub(lambda m: f"{C_YELLOW}{C_BOLD}{m.group(0)}{C_END}", text)
        return highlighted_text
    except re.error:
        return text

# --- Main Application ---
def main():
    """Main function to run the CLI app."""
    global FULL_BIBLE_DATA
    global SEARCHABLE_BIBLE_FLAT

    bookmarks = load_bookmarks()
    keywords_to_highlight = ['God', 'love', 'Jesus', 'Lord', 'faith', 'hope', 'spirit', 'Christ', 'grace', 'peace']
    current_version = 'kjv'

    # Load local Bible data
    FULL_BIBLE_DATA = load_all_local_bible_data()
    
    clear_screen()
    print(f"{C_BOLD}{C_MAGENTA}📖 Welcome to the Bible CLI App! 📖{C_END}")
    print("Type 'help' for commands, or 'exit' to close.\n")

    if FULL_BIBLE_DATA:
        print(f"{C_GREEN}✅ Local KJV Bible data loaded! ({len(SEARCHABLE_BIBLE_FLAT)} verses) Offline mode & full search enabled for KJV.{C_END}")
    else:
        print(f"{C_RED}{C_BOLD}⚠️ Warning: Local KJV Bible data NOT loaded. 'search' command and KJV fallback will be unavailable.{C_END}")
    print("\n")

    while True:
        try:
            prompt = f"\n{C_CYAN}({current_version.upper()})>{C_END} Enter command: "
            command = input(prompt).strip().lower()

            if command == 'exit':
                print(f"\n{C_GREEN}Goodbye and God bless! 🙏{C_END}")
                break

            elif command == 'help':
                clear_screen()
                help_title = "COMMANDS 🆘"
                help_text = """
  get [ref]      - Fetch a verse (e.g., get John 3:16)
                   (Falls back to local KJV if online fails)
  search [key]   - Search for a keyword in the FULL KJV Bible!
  bookmark [ref] - Save a verse to your bookmarks
  show bookmarks - List all your saved bookmarks
  daily          - Show a random daily verse
  version [ver]  - Switch Bible version (kjv, esv, etc.)
  clear          - Clear the terminal screen
  help           - Show this help menu
  exit           - Quit the application
"""
                print_boxed(help_title, help_text, C_BLUE)

            elif command.startswith('get '):
                ref = command[4:].strip()
                if not ref:
                    print(f"{C_RED}❌ Please provide a verse reference. E.g., 'get John 3:16'{C_END}")
                    continue
                
                clear_screen()
                text, ref_out = get_verse(ref, current_version)

                if text != "error":
                    highlighted_text = highlight_keywords(text, keywords_to_highlight)
                    title = f"{ref_out} ({current_version.upper()}) 🙏"
                    print_boxed(title, highlighted_text, C_GREEN)
                else:
                    print(f"{C_RED}❌ Error: {ref_out}{C_END}")

            elif command.startswith('search '):
                if not FULL_BIBLE_DATA:
                    print(f"{C_RED}❌ Local Bible data not loaded. Search not available.{C_END}")
                    continue

                keyword = command[7:].strip()
                if not keyword:
                    print(f"{C_RED}❌ Please provide a keyword to search.{C_END}")
                    continue

                clear_screen()
                search_results = []
                try:
                    search_pattern = re.compile(re.escape(keyword), re.IGNORECASE)
                except re.error:
                    print(f"{C_RED}❌ Invalid search pattern.{C_END}")
                    continue

                for verse_data in SEARCHABLE_BIBLE_FLAT:
                    if search_pattern.search(verse_data['text']):
                        search_results.append(verse_data)
                
                if search_results:
                    content = ""
                    display_limit = 20 
                    for i, result in enumerate(search_results[:display_limit]):
                        highlighted_text = highlight_keywords(result['text'], [keyword])
                        content += f"{C_BOLD}{C_YELLOW}{result['reference']}:{C_END}\n{highlighted_text}\n"
                        if i < min(display_limit, len(search_results)) - 1:
                            content += "---" + "\n"
                    
                    if len(search_results) > display_limit:
                        content += f"\n... {len(search_results) - display_limit} more results not shown."
                    
                    print_boxed(f"SEARCH RESULTS for '{keyword}' ({len(search_results)} found) 🔍", content, C_CYAN)
                else:
                    print(f"{C_YELLOW}🤔 No results found for '{keyword}' in the KJV Bible.{C_END}")

            elif command.startswith('bookmark '):
                ref = command[9:].strip()
                if not ref:
                    print(f"{C_RED}❌ Please provide a verse to bookmark.{C_END}")
                    continue

                text, ref_out = get_verse(ref, current_version) 

                if text != "error":
                    bookmarks[ref_out] = text
                    save_bookmarks(bookmarks)
                    print(f"{C_GREEN}✅ Bookmarked {ref_out}!{C_END}")
                else:
                    print(f"{C_RED}❌ Error: {ref_out}{C_END}")

            elif command == 'show bookmarks':
                clear_screen()
                if bookmarks:
                    content = ""
                    for i, (ref, text) in enumerate(bookmarks.items()):
                        content += f"{C_BOLD}{C_YELLOW}{ref}:{C_END}\n{text}\n"
                        if i < len(bookmarks) - 1:
                            content += "---" + "\n"
                    print_boxed("MY BOOKMARKS 📌", content, C_BLUE)
                else:
                    print(f"{C_YELLOW}🤔 You have no bookmarks saved yet.{C_END}")

            elif command == 'daily':
                if not FULL_BIBLE_DATA:
                    print(f"{C_RED}❌ Local Bible data not loaded. Daily verse not available.{C_END}")
                    continue
                
                if not SEARCHABLE_BIBLE_FLAT:
                    print(f"{C_RED}❌ No verses available for daily selection.{C_END}")
                    continue
                
                random_verse_data = random.choice(SEARCHABLE_BIBLE_FLAT)
                ref = random_verse_data['reference']

                clear_screen()
                
                text, ref_out = get_verse(ref, current_version) 
                
                if text != "error":
                    highlighted_text = highlight_keywords(text, keywords_to_highlight)
                    title = f"Daily Verse: {ref_out} ({current_version.upper()}) ✨"
                    print_boxed(title, highlighted_text, C_MAGENTA)
                else:
                    print(f"{C_RED}❌ Error fetching daily verse: {ref_out}{C_END}")
            
            elif command == 'clear':
                clear_screen()

            elif command.startswith('version '):
                ver = command[8:].strip().lower()
                if ver in TRANSLATIONS:
                    current_version = ver
                    print(f"{C_GREEN}✅ Switched to {ver.upper()}{C_END}")
                    if current_version != 'kjv' and FULL_BIBLE_DATA:
                        print(f"{C_YELLOW}Note: Local fallback is only for KJV. Other versions require internet.{C_END}")
                else:
                    print(f"{C_RED}Unsupported version. Try: {', '.join(TRANSLATIONS)}{C_END}")

            else:
                print(f"{C_RED}🤨 Unknown command. Type 'help' to see the list.{C_END}")

        except KeyboardInterrupt:
            print(f"\n{C_YELLOW}Type 'exit' to quit the application.{C_END}")
        except Exception as e:
            print(f"\n{C_RED}❌ An unexpected error occurred: {str(e)}{C_END}")

if __name__ == "__main__":
    main()