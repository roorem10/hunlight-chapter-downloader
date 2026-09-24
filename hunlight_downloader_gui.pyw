#!/usr/bin/env python3
"""Download public Hunlight chapter images and make one MangaDex-ready ZIP per chapter.

Python 3.9+; standard library only. Run without arguments for the desktop window,
or pass a series URL (with --all or --chapters) or chapter URLs for command-line use.
"""

import argparse
from html.parser import HTMLParser
from pathlib import Path
import queue
import re
import tempfile
import threading
import time
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import Request, urlopen
import zipfile


EXAMPLES = (
    "https://hunlightcomics.com/m/the-exiled-alchemist-saves-the-world-with-adult-toys/chapter-57/",
    "https://hunlightcomics.com/m/the-exiled-alchemist-saves-the-world-with-adult-toys/chapter-58/",
)
EXAMPLE_SERIES = "https://hunlightcomics.com/m/the-exiled-alchemist-saves-the-world-with-adult-toys/"
USER_AGENT = "Mozilla/5.0 (compatible; HunlightChapterDownloader/1.0)"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


class ChapterImages(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag != "img":
            return
        attr = dict(attrs)
        if "wp-manga-chapter-img" not in attr.get("class", "").split():
            return
        # Madara/WP-manga sometimes moves the image URL into a lazy-load field.
        value = attr.get("data-src") or attr.get("data-lazy-src") or attr.get("src")
        if value:
            self.urls.append(value.strip())


class ChapterLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.urls.append(href.strip())


def fetch(url, referer=None, data=None):
    headers = {"User-Agent": USER_AGENT}
    if referer:
        headers["Referer"] = referer
    last_error = None
    for attempt in range(3):
        try:
            return urlopen(Request(url, data=data, headers=headers), timeout=35)
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(attempt + 1)
    raise RuntimeError(f"Could not fetch {url}: {last_error}")


def url_parts(url):
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or parsed.hostname not in {"hunlightcomics.com", "www.hunlightcomics.com"}:
        raise ValueError("Enter a public https://hunlightcomics.com series or chapter URL.")
    path = unquote(parsed.path)
    match = re.fullmatch(r"/m/([a-zA-Z0-9][a-zA-Z0-9-]*)(?:/chapter-([0-9]+(?:\.[0-9]+)?))?/?", path)
    if not match:
        raise ValueError(f"Expected a Hunlight series or chapter URL: {url}")
    series = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "", match.group(1).replace("-", " ")).strip()
    return series, match.group(2), match.group(1)


def chapter_parts(url):
    series, chapter, _ = url_parts(url)
    if chapter is None:
        raise ValueError(f"Expected a chapter URL: {url}")
    return series, chapter


def series_chapters(series_url):
    _, chapter, slug = url_parts(series_url)
    if chapter is not None:
        raise ValueError(f"Expected a series URL: {series_url}")
    # Madara populates the chapter list after the title page loads. Its
    # /ajax/chapters/ endpoint expects a POST, even with an empty body.
    endpoint = f"https://hunlightcomics.com/m/{slug}/ajax/chapters/"
    with fetch(endpoint, referer=series_url, data=b"") as response:
        html = response.read().decode("utf-8", "replace")
    parser = ChapterLinks()
    parser.feed(html)
    result = []
    seen = set()
    for raw in parser.urls:
        url = urljoin(series_url, raw)
        try:
            _, number, found_slug = url_parts(url)
        except ValueError:
            continue
        if number is not None and found_slug == slug and number not in seen:
            result.append((number, url))
            seen.add(number)
    if not result:
        raise RuntimeError("No chapter links found. The website's chapter listing may have changed.")
    return result


def image_urls(chapter_url):
    chapter_parts(chapter_url)
    with fetch(chapter_url) as response:
        html = response.read().decode("utf-8", "replace")
    parser = ChapterImages()
    parser.feed(html)
    result = []
    seen = set()
    for raw in parser.urls:
        url = urljoin(chapter_url, raw)
        parsed = urlparse(url)
        filename = unquote(Path(parsed.path).name)
        if parsed.scheme != "https" or parsed.hostname not in {"hunlightcomics.com", "www.hunlightcomics.com"}:
            raise ValueError(f"Unexpected image host: {url}")
        if Path(filename).suffix.lower() not in IMAGE_EXTENSIONS or not re.fullmatch(r"[0-9]+\.(?:jpe?g|png|webp|gif)", filename, re.I):
            raise ValueError(f"Unexpected page filename: {filename}")
        if filename in seen:
            raise ValueError(f"Duplicate page filename: {filename}")
        seen.add(filename)
        result.append((filename, url))
    if not result:
        raise RuntimeError("No chapter images found. The website layout may have changed.")
    return result


def is_image(path):
    try:
        with open(path, "rb") as f:
            head = f.read(12)
        return (head.startswith(b"\xff\xd8\xff") or head.startswith(b"\x89PNG\r\n\x1a\n")
                or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
                or head.startswith((b"GIF87a", b"GIF89a")))
    except OSError:
        return False


def download_image(url, target, chapter_url):
    if is_image(target):
        return "cached"
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".page-", delete=False) as f:
            temp = Path(f.name)
            with fetch(url, referer=chapter_url) as response:
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
                if content_type and not content_type.startswith("image/"):
                    raise RuntimeError(f"Unexpected response ({content_type}) for {url}")
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
        if not is_image(temp):
            raise RuntimeError(f"Downloaded data is not a recognized image: {url}")
        temp.replace(target)
        return "saved"
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def download_chapter(url, destination, omit_end_card=False, progress=print):
    series, chapter = chapter_parts(url)
    pages = image_urls(url)
    if omit_end_card:
        pages = [(name, source) for name, source in pages if Path(name).stem != "999"]
    if not pages:
        raise RuntimeError("No pages remain after filtering the end card.")
    root = Path(destination).expanduser() / series
    folder = root / f"Chapter {chapter}"
    folder.mkdir(parents=True, exist_ok=True)
    for index, (name, source) in enumerate(pages, 1):
        status = download_image(source, folder / name, url)
        progress(f"Chapter {chapter}: {index}/{len(pages)} {name} ({status})")

    archive = root / f"Chapter {chapter}.zip"
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix=".chapter-", suffix=".zip", delete=False) as f:
            temp = Path(f.name)
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_STORED) as z:
            for name, _ in pages:
                z.write(folder / name, arcname=name)
        with zipfile.ZipFile(temp) as z:
            if z.namelist() != [name for name, _ in pages] or z.testzip() is not None:
                raise RuntimeError("Archive verification failed.")
        temp.replace(archive)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    progress(f"Ready: {archive} ({len(pages)} images)")
    return archive


def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext, ttk

    root = tk.Tk()
    root.title("Hunlight Chapter Downloader")
    root.geometry("820x700")
    frame = ttk.Frame(root, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Paste a series link, or chapter links (one per line):").pack(anchor="w")
    entries = scrolledtext.ScrolledText(frame, height=3, wrap="word")
    entries.pack(fill="x", pady=(4, 6))
    entries.insert("1.0", EXAMPLE_SERIES)
    events = queue.Queue()
    chapters = []
    loaded_input = [""]

    def input_text():
        return entries.get("1.0", "end").strip()

    controls = ttk.Frame(frame)
    controls.pack(fill="x", pady=(0, 12))
    ttk.Label(frame, text="Available chapters (Ctrl-click or Shift-click to select several):").pack(anchor="w")
    list_frame = ttk.Frame(frame)
    list_frame.pack(fill="both", expand=True)
    chapter_list = tk.Listbox(list_frame, selectmode="extended", exportselection=False, height=12)
    chapter_list.pack(side="left", fill="both", expand=True)
    scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=chapter_list.yview)
    scrollbar.pack(side="right", fill="y")
    chapter_list.configure(yscrollcommand=scrollbar.set)
    actions = ttk.Frame(frame)
    actions.pack(fill="x", pady=(8, 14))
    select_all = ttk.Button(actions, text="Select all", command=lambda: chapter_list.selection_set(0, "end"), state="disabled")
    select_all.pack(side="left")
    clear = ttk.Button(actions, text="Clear selection", command=lambda: chapter_list.selection_clear(0, "end"), state="disabled")
    clear.pack(side="left", padx=(8, 0))
    ttk.Label(frame, text="Save to:").pack(anchor="w")
    row = ttk.Frame(frame)
    row.pack(fill="x", pady=(4, 12))
    output = tk.StringVar(value=str(Path.home() / "Downloads" / "Hunlight Chapters"))
    ttk.Entry(row, textvariable=output).pack(side="left", fill="x", expand=True)
    ttk.Button(row, text="Browse…", command=lambda: output.set(filedialog.askdirectory() or output.get())).pack(side="left", padx=(8, 0))
    omit = tk.BooleanVar(value=False)
    ttk.Checkbutton(frame, text="Omit the 999 end card", variable=omit).pack(anchor="w")
    ttk.Label(frame, text="Images are also saved in a chapter folder. Each ZIP contains only the ordered page images.").pack(anchor="w", pady=(6, 12))
    log = scrolledtext.ScrolledText(frame, state="disabled", height=8)
    log.pack(fill="both", expand=True)

    def set_busy(busy):
        load_button.configure(state="disabled" if busy else "normal")
        enabled = "normal" if chapters and not busy else "disabled"
        for control in (select_all, clear, selected_button, all_button):
            control.configure(state=enabled)

    def write(message):
        log.configure(state="normal")
        log.insert("end", message + "\n")
        log.see("end")
        log.configure(state="disabled")

    def poll():
        try:
            while True:
                kind, value = events.get_nowait()
                if kind == "log":
                    write(value)
                elif kind == "loaded":
                    loaded_input[0], found = value
                    chapters[:] = found
                    chapter_list.delete(0, "end")
                    for number, _ in chapters:
                        chapter_list.insert("end", f"Chapter {number}")
                    write(f"Found {len(chapters)} chapters. Select some or choose Download All.")
                    set_busy(False)
                elif kind == "load_error":
                    set_busy(False)
                    messagebox.showerror("Could not load chapters", value)
                else:
                    set_busy(False)
                    if value:
                        messagebox.showerror("Download stopped", value)
                    else:
                        messagebox.showinfo("Finished", "All chapter ZIP files are ready.")
        except queue.Empty:
            pass
        root.after(100, poll)

    def load_chapters():
        raw = input_text()
        urls = [line.strip() for line in raw.splitlines() if line.strip()]
        if not urls:
            messagebox.showerror("Missing link", "Paste a series link or chapter links first.")
            return
        try:
            for url in urls:
                url_parts(url)
            if len(urls) > 1 and any(url_parts(url)[1] is None for url in urls):
                raise ValueError("Use one series link, or one or more chapter links.")
        except ValueError as exc:
            messagebox.showerror("Invalid URL", str(exc))
            return
        chapters.clear()
        loaded_input[0] = ""
        chapter_list.delete(0, "end")
        set_busy(True)
        def worker():
            try:
                if len(urls) == 1 and url_parts(urls[0])[1] is None:
                    found = series_chapters(urls[0])
                else:
                    found = [(chapter_parts(url)[1], url) for url in urls]
                events.put(("loaded", (raw, found)))
            except Exception as exc:
                events.put(("load_error", str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    def start(all_chapters=False):
        if input_text() != loaded_input[0]:
            messagebox.showerror("Links changed", "Load chapters again after changing the links.")
            return
        indexes = range(len(chapters)) if all_chapters else chapter_list.curselection()
        urls = [chapters[index][1] for index in indexes]
        if not urls:
            messagebox.showerror("No selection", "Select chapters from the list, or click Download All.")
            return
        if not output.get().strip():
            messagebox.showerror("Missing folder", "Choose an output folder.")
            return
        destination = output.get().strip()
        skip_end_card = omit.get()
        set_busy(True)
        def worker():
            try:
                for url in urls:
                    download_chapter(url, destination, skip_end_card, lambda s: events.put(("log", s)))
                events.put(("done", None))
            except Exception as exc:
                events.put(("done", str(exc)))
        threading.Thread(target=worker, daemon=True).start()

    load_button = ttk.Button(controls, text="Load chapters", command=load_chapters)
    load_button.pack(side="left")
    selected_button = ttk.Button(actions, text="Download selected", command=start, state="disabled")
    selected_button.pack(side="right")
    all_button = ttk.Button(actions, text="Download All", command=lambda: start(True), state="disabled")
    all_button.pack(side="right", padx=(0, 8))
    poll()
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="*", help="Public Hunlight series or chapter URLs; omit to open the desktop window")
    parser.add_argument("-o", "--output", default=str(Path.home() / "Downloads" / "Hunlight Chapters"))
    parser.add_argument("--omit-end-card", action="store_true", help="Exclude 999.jpg from output")
    parser.add_argument("--list", action="store_true", help="List available chapters or chapter images without downloading")
    parser.add_argument("--all", action="store_true", help="Download every chapter when a series URL is supplied")
    parser.add_argument("--chapters", help="Comma-separated chapter numbers to download from a series URL, e.g. 57,58")
    args = parser.parse_args()
    if not args.urls:
        run_gui()
        return
    for url in args.urls:
        _, chapter, _ = url_parts(url)
        if chapter is None:
            available = series_chapters(url)
            if args.list or (not args.all and not args.chapters):
                print(f"Available chapters ({len(available)}): " + ", ".join(n for n, _ in available))
                if not args.list:
                    print("Use --all or --chapters 57,58 to download, or run without URLs for the chapter picker.")
                continue
            if args.chapters:
                wanted = {n.strip() for n in args.chapters.split(",")}
                if "" in wanted or not wanted.issubset({n for n, _ in available}):
                    parser.error("--chapters contains a number that is not in this series")
                available = [(n, link) for n, link in available if n in wanted]
            for _, link in available:
                download_chapter(link, args.output, args.omit_end_card)
        elif args.list:
            series, chapter = chapter_parts(url)
            pages = image_urls(url)
            if args.omit_end_card:
                pages = [(n, u) for n, u in pages if Path(n).stem != "999"]
            print(f"{series} — Chapter {chapter}: {len(pages)} pages")
            print(" ".join(n for n, _ in pages))
        else:
            download_chapter(url, args.output, args.omit_end_card)


if __name__ == "__main__":
    main()
