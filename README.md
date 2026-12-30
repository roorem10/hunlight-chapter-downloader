# Hunlight Chapter Downloader

A small Python app that downloads publicly accessible chapter images from [Hunlight Comics](https://hunlightcomics.com/) and packages each chapter as an ordered ZIP. It includes a desktop chapter picker and a command-line interface. It does **not** log in to Hunlight or upload anything to MangaDex.

![Hunlight Chapter Downloader desktop window](gui-screenshot.png)

*The desktop window on Windows; paste a series link and click **Load chapters** to fill the chapter list.*

## Requirements

- Python 3.9 or newer
- Tkinter for the desktop window (included with a standard Python installation on Windows)

The downloader uses only Python's standard library. No extra packages are required.

## Run on Windows

1. Download this repository with **Code → Download ZIP**, then extract it.
2. Double-click **`hunlight_downloader_gui.pyw`** to open the desktop window without a command prompt.

The `.pyw` file contains readable Python source code, just like the `.py` file. If the window does not open, run `py -3 hunlight_downloader.py` in a terminal to see any Python error messages.

## Use the desktop window

1. Paste a Hunlight **series page URL** into the box and click **Load chapters**. You can also paste one or more direct chapter URLs, one per line.
2. Ctrl-click or Shift-click chapters to choose several, then click **Download selected**. Click **Download All** to get every chapter in the displayed list.
3. Choose a destination folder if you do not want to use the default `Downloads/Hunlight Chapters` folder.
4. Check **Omit the 999 end card** if you want to exclude that page. It is included by default.

The window opens with a sample series link already filled in. Replace it with the series you want. A link ending in `chapter-39-5/` appears as **Chapter 39.5**. Paste Hunlight's original link when using a direct URL.

## Command-line examples

Use `hunlight_downloader.py` for command-line use. Replace `<series-slug>` with the path from a real Hunlight series URL.

```shell
# Show every available chapter without downloading anything
python hunlight_downloader.py --list "https://hunlightcomics.com/m/<series-slug>/"

# Download selected chapters
python hunlight_downloader.py --chapters 57,58 "https://hunlightcomics.com/m/<series-slug>/"

# Include a decimal chapter (39-5 also works in the selection)
python hunlight_downloader.py --chapters 39,39.5 "https://hunlightcomics.com/m/<series-slug>/"

# Download the entire series, omitting the end card
python hunlight_downloader.py --all --omit-end-card "https://hunlightcomics.com/m/<series-slug>/"

# Download a direct chapter URL
python hunlight_downloader.py "https://hunlightcomics.com/m/<series-slug>/chapter-57/"
```

On Windows, `py -3` can be used in place of `python`. Use `-o "path/to/folder"` to change the output folder. A series URL without `--all` or `--chapters` lists its chapters and does not start downloading them.

## Saved files

Each completed chapter gets an image folder and a ZIP file.

```text
Hunlight Chapters/
└── series name/
    ├── Chapter 57/
    │   ├── 000.jpg
    │   ├── 001.jpg
    │   └── 999.jpg
    └── Chapter 57.zip
```

The ZIP contains the page images in reader order, with no parent folder. The downloader keeps the site's filenames, including prefixes and merged page names such as `i-126.jpg` and `014-015.jpg`. The end-card option filters `999.jpg`, `i-999.jpg`, `p_999.png` and similar names wherever they appear. It leaves previously saved files in the image folder.

## Incomplete downloads and retries

The app checks file signatures, common end markers and the response length when provided. It tries a failed image up to three times. If a page still fails or the reader supplies no images, the log shows the chapter URL and error. The next selected chapter can still download. The command line returns a nonzero status if any selected chapter fails.

Retry the failed links with the same destination to reuse valid pages. The app checks ZIP contents and order before replacing an archive. A failed attempt keeps the previous ZIP, if any. If the source itself has missing images, check the reader and retry later.

## Testing

Run `python -m unittest -v` from the project folder. The tests run offline. For a live check that lists pages without saving them, run the following command.

```shell
python hunlight_downloader.py --list "https://hunlightcomics.com/m/the-strongest-earthbound-spirit-and-the-guy-with-no-spiritual-sense/chapter-39-5/"
```

The two Python entry points are standalone copies. Keep them identical when editing. The test suite checks this.

## Scope

The app reads publicly accessible series and chapter pages from `hunlightcomics.com`. It saves local archives for you to review. If Hunlight changes its page structure, chapter discovery or downloads may need an update. Please respect the source site's rules and the rights of the original creators and translation groups when using or sharing downloaded pages. Do not commit downloaded chapter images or ZIPs to this repository.

## License

The downloader's **source code** is licensed under the [MIT License](LICENSE). This license does not apply to any manga pages downloaded with the tool.
