# Hunlight Chapter Downloader

A small Python app that downloads publicly accessible chapter images from [Hunlight Comics](https://hunlightcomics.com/) and packages each chapter as an ordered ZIP. It includes a desktop chapter picker and a command-line interface. It does **not** log in to Hunlight or upload anything to MangaDex.

![Hunlight Chapter Downloader desktop window](gui-screenshot.png)

*The desktop window on Windows; paste a series link and click **Load chapters** to fill the chapter list.*

## Requirements

- Python 3.9 or newer
- Tkinter for the desktop window (included with a standard Python installation on Windows)

The downloader uses only Python's standard library; there are no packages to install with `pip`.

## Run on Windows

1. Download this repository with **Code → Download ZIP**, then extract it.
2. Double-click **`hunlight_downloader_gui.pyw`** to open the desktop window without a command prompt.

The `.pyw` file contains readable Python source code, just like the `.py` file. If the window does not open, run `py -3 hunlight_downloader.py` in a terminal to see any Python error messages.

## Use the desktop window

1. Paste a Hunlight **series page URL** into the box and click **Load chapters**. You can also paste one or more direct chapter URLs, one per line.
2. Ctrl-click or Shift-click chapters to choose several, then click **Download selected**. Click **Download All** to get every chapter in the displayed list.
3. Choose a destination folder if you do not want to use the default `Downloads/Hunlight Chapters` folder.
4. Check **Omit the 999 end card** if you want to exclude that page. It is included by default.

The window opens with a sample series link already filled in. Replace it with the series you want.

## Command-line examples

Use `hunlight_downloader.py` for command-line use. Replace `<series-slug>` with the path from a real Hunlight series URL.

```shell
# Show every available chapter without downloading anything
python hunlight_downloader.py --list "https://hunlightcomics.com/m/<series-slug>/"

# Download selected chapters
python hunlight_downloader.py --chapters 57,58 "https://hunlightcomics.com/m/<series-slug>/"

# Download the entire series, omitting the end card
python hunlight_downloader.py --all --omit-end-card "https://hunlightcomics.com/m/<series-slug>/"

# Download a direct chapter URL
python hunlight_downloader.py "https://hunlightcomics.com/m/<series-slug>/chapter-57/"
```

On Windows, `py -3` can be used in place of `python`. Use `-o "path/to/folder"` to change the output folder. A series URL without `--all` or `--chapters` lists its chapters and does not start downloading them.

## Saved files

Each chapter gets an image folder and a ZIP file:

```text
Hunlight Chapters/
└── series name/
    ├── Chapter 57/
    │   ├── 000.jpg
    │   ├── 001.jpg
    │   └── 999.jpg
    └── Chapter 57.zip
```

The ZIP contains only the chapter's numbered images, in website order, without an extra parent folder. The program checks existing images before downloading them again and verifies each ZIP after creating it. Page names and extensions come from the site, so the example above may differ from a given chapter.

## Scope

The app reads publicly accessible series and chapter pages from `hunlightcomics.com`. It makes local archives for you to review; it does not automate posting to another site. If Hunlight changes its page structure, chapter discovery or downloads may need an update. Please respect the source site's rules and the rights of the original creators and translation groups when using or sharing downloaded pages. Do not commit downloaded chapter images or ZIPs to this repository.

## License

The downloader's **source code** is licensed under the [MIT License](LICENSE). This license does not apply to any manga pages downloaded with the tool.
