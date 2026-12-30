"""Offline regression tests. Run with python -m unittest -v."""
import base64
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import hunlight_downloader as app


SERIES = "https://hunlightcomics.com/m/demo-series/"
BONUS = SERIES + "chapter-39-5/"
NORMAL = SERIES + "chapter-39/"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def response(data, mime="image/png", length=None):
    result = io.BytesIO(data)
    result.headers = {"Content-Type": mime, "Content-Length": str(len(data) if length is None else length)}
    return result


def page(*names):
    return response("".join(
        f'<img class="wp-manga-chapter-img" src="/images/{n}">' for n in names
    ).encode(), "text/html")


class Listings(unittest.TestCase):
    def test_standalone_gui_matches_cli(self):
        source = Path(app.__file__)
        self.assertEqual(source.read_bytes(), source.with_name("hunlight_downloader_gui.pyw").read_bytes())

    def test_chapter_numbers(self):
        for raw, label in [("39", "39"), ("39-5", "39.5"), ("39.5", "39.5"), ("11-10", "11.10")]:
            with self.subTest(raw=raw):
                url = SERIES + "chapter-" + raw + "/?host=local"
                self.assertEqual(app.chapter_parts(url), ("demo series", label))

    def test_invalid_links(self):
        for bad in ("chapter-1-2-3", "chapter--1", "chapter-3a", "chapter-3-", "chapter-3/other"):
            with self.assertRaises(ValueError):
                app.chapter_parts(SERIES + bad)
        for bad in (NORMAL.replace("https:", "http:"), NORMAL.replace(".com", ".com.invalid")):
            with self.assertRaises(ValueError):
                app.chapter_parts(bad)

    def test_listing_order_deduplication_and_original_urls(self):
        html = b"""
            <a href="chapter-39-5/">Chapter 39.5</a>
            <a href="/m/demo-series/chapter-39.5/">Duplicate</a>
            <a href="/m/irrelevant/chapter-1/">Other</a>
            <a href="https://other.invalid/m/demo-series/chapter-2/">External</a>
            <a href="/m/demo-series/chapter-39/">Chapter 39</a>
        """
        with patch.object(app, "fetch", return_value=io.BytesIO(html)) as req:
            self.assertEqual(app.series_chapters(SERIES.rstrip("/")), [("39.5", BONUS), ("39", NORMAL)])
        req.assert_called_once_with(SERIES + "ajax/chapters/", referer=SERIES.rstrip("/"), data=b"")

    def test_cli_decimal_selection(self):
        for spec in ("39.5", "39-5"):
            with patch.object(sys, "argv", ["downloader", "--chapters", spec, SERIES]), \
                    patch.object(app, "series_chapters", return_value=[("39.5", BONUS), ("39", NORMAL)]), \
                    patch.object(app, "download_batch") as batch:
                app.main()
                self.assertEqual(batch.call_args.args[0], [BONUS])

    def test_prefixed_merged_and_lazy_images(self):
        names = ["cover_000.jpg", "i-126.jpg", "p_161-imageonline.co-merged.jpg",
                 "014-015.jpg", "1---1.jpg", "p_999.jpg", "000.png"]
        reader = page(*names).getvalue() + (
            b'<img src="ads.jpg"><img class="other wp-manga-chapter-img" data-src=" " '
            b'data-lazy-src="/images/last.webp?version=1" src="placeholder">'
        )
        with patch.object(app, "fetch", return_value=io.BytesIO(reader)):
            self.assertEqual([n for n, _ in app.image_urls(BONUS)], names + ["last.webp"])

    def test_end_card_variants(self):
        for name in ("999.jpg", "p_999.png", "i-999.JPG"):
            self.assertTrue(app.is_end_card(name))
        for name in ("1999.jpg", "9999.jpg", "999-1.jpg", "p_0999.jpg"):
            self.assertFalse(app.is_end_card(name))

    def test_unsafe_or_ambiguous_pages(self):
        for bad in ("..%2F1.jpg", "%5c1.jpg", "A%3AB.jpg", "NUL.JPG", "COM1.foo.png",
                    "bad.exe", ".hidden.png", "%00.png", "bad..png", "x" * 252 + ".png"):
            with self.subTest(name=bad), self.assertRaises(ValueError):
                app.page_filename("/images/" + bad)
        for data in (page("a.jpg", "A.JPG"), io.BytesIO(b'<img class="wp-manga-chapter-img">'),
                     io.BytesIO(b'<img class="wp-manga-chapter-img" src="//other.invalid/1.png">')):
            with patch.object(app, "fetch", return_value=data), self.assertRaises(ValueError):
                app.image_urls(BONUS)

    def test_empty_reader(self):
        with patch.object(app, "fetch", return_value=io.BytesIO(b'<div class="reading-content"></div>')):
            with self.assertRaisesRegex(RuntimeError, "No reader images"):
                app.image_urls(BONUS)


class Transfers(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.target = self.root / "1.png"
        self.log = []
        sleep = patch.object(app.time, "sleep")
        self.sleep = sleep.start()
        self.addCleanup(sleep.stop)

    def download(self):
        return app.download_image("https://hunlightcomics.com/images/1.png", self.target, BONUS, self.log.append)

    def test_empty_then_short_then_success(self):
        responses = [response(b""), response(PNG, length=len(PNG) + 1), response(PNG)]
        with patch.object(app, "urlopen", side_effect=responses) as req:
            self.assertEqual(self.download(), "saved")
            self.assertEqual(req.call_count, 3)
            self.assertEqual(req.call_args.args[0].get_header("Referer"), BONUS)
        self.assertEqual(self.target.read_bytes(), PNG)
        self.assertEqual(self.sleep.call_count, 2)
        self.assertEqual(len(self.log), 2)

    def test_bad_cache_and_interrupted_transfer(self):
        self.target.write_bytes(PNG[:-8])
        with patch.object(app, "urlopen", side_effect=[TimeoutError(), response(PNG[:-1]), response(PNG)]) as req:
            self.assertEqual(self.download(), "saved")
            self.assertEqual(self.download(), "cached")
            self.assertEqual(req.call_count, 3)
        self.assertEqual(list(self.root.iterdir()), [self.target])

    def test_retry_limit_and_cleanup(self):
        for bad in (b"", b"<html>oops</html>", PNG[:-1]):
            replies = [response(bad, "text/html" if bad.startswith(b"<") else "image/png") for _ in range(3)]
            with patch.object(app, "urlopen", side_effect=replies) as req:
                with self.assertRaisesRegex(RuntimeError, "1.png failed after 3 attempts"):
                    self.download()
                self.assertEqual(req.call_count, 3)
                self.assertFalse(list(self.root.iterdir()))

    def test_no_nested_request_retries(self):
        with patch.object(app, "urlopen", side_effect=TimeoutError("timeout")) as req:
            with self.assertRaisesRegex(RuntimeError, "timeout"):
                self.download()
        self.assertEqual(req.call_count, 3)

    def test_archive_order_and_omission(self):
        names = ("10.png", "i-999.png", "2.png", "p_003.png")
        with patch.object(app, "urlopen", side_effect=[page(*names)] + [response(PNG) for _ in names]):
            archive = app.download_chapter(BONUS, self.root, progress=self.log.append)
        self.assertEqual(archive.name, "Chapter 39.5.zip")
        with zipfile.ZipFile(archive) as saved:
            self.assertEqual(saved.namelist(), list(names))
            self.assertIsNone(saved.testzip())
        with patch.object(app, "urlopen", side_effect=[page(*names)]) as req:
            app.download_chapter(BONUS, self.root, True, self.log.append)
            self.assertEqual(req.call_count, 1)
        with zipfile.ZipFile(archive) as saved:
            self.assertEqual(saved.namelist(), ["10.png", "2.png", "p_003.png"])
            self.assertTrue(all(saved.read(name) == PNG for name in saved.namelist()))

    def test_failed_chapter_does_not_overwrite_or_stop_next(self):
        series = self.root / "demo series"
        series.mkdir()
        old = series / "Chapter 39.zip"
        old.write_bytes(b"previous archive")
        replies = [page("000.png", "1.png"), response(PNG)] + [response(b"") for _ in range(3)]
        replies.extend([page("2.png"), response(PNG)])
        with patch.object(app, "urlopen", side_effect=replies):
            with self.assertRaisesRegex(RuntimeError, "1 of 2 chapters failed"):
                app.download_batch([NORMAL, BONUS], self.root, progress=self.log.append)
        self.assertEqual(old.read_bytes(), b"previous archive")
        self.assertEqual((series / "Chapter 39" / "000.png").read_bytes(), PNG)
        self.assertFalse((series / "Chapter 39" / "1.png").exists())
        self.assertTrue(zipfile.is_zipfile(series / "Chapter 39.5.zip"))
        self.assertTrue(any("0 bytes" in line and NORMAL in line for line in self.log))
        self.assertFalse(list(self.root.rglob(".page-*")))

    def test_no_empty_archives(self):
        with patch.object(app, "urlopen", side_effect=[page("p_999.jpg")]):
            with self.assertRaisesRegex(RuntimeError, "No pages remain"):
                app.download_chapter(BONUS, self.root, True, self.log.append)
        self.assertFalse(list(self.root.iterdir()))


if __name__ == "__main__":
    unittest.main()
