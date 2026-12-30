# WebP Converter

A small desktop app that converts batches of PNG and JPEG images to WebP. PNG transparency is kept, including partial transparency. Runs on Windows 10/11 and Linux.

## Windows app (.exe)

1. Install ImageMagick once: `winget install ImageMagick.ImageMagick`
2. Download `WebP-Converter.exe` from this repository's Releases page and open it. Python is not needed.

The file is not code-signed, so Windows SmartScreen may show a warning the first time.

## Install from source

You need Python 3.9 or newer and ImageMagick.

**Windows**

```
winget install Python.Python.3.13
winget install ImageMagick.ImageMagick
```

Open a new terminal afterwards so both are found.

**Ubuntu / Debian**

```
sudo apt install python3 python3-tk imagemagick
```

On other Linux distributions, install Python 3, its tkinter package and ImageMagick with WebP support.

**Drag and drop** needs one extra package. Everything else works without it.

```
python -m pip install -r requirements.txt
```

Some Linux distributions only allow this inside a virtual environment. Create it with `python3 -m venv --system-site-packages .venv`, then use `.venv/bin/python` in place of `python`.

## Run

From this folder:

```
python webp_converter.py
```

On Linux, use `python3`.

1. Add images with **Add images...** or drop files on the list.
2. Optionally set a max resolution.
3. Check the output folder and press **Convert**. **Cancel** stops the batch after the current image; finished files are kept.

## Settings

- **Max resolution:** the longest side in pixels. At 1000, a 2000x1000 image becomes 1000x500 and a 2000x4000 image becomes 500x1000. Images are never enlarged or stretched. Leave it blank to keep the original size.
- **Smaller files (lossy):** off by default, so pixels are not degraded. Turn it on to choose a quality from 1 to 100. Transparency stays lossless either way.
- **Output folder:** follows the folder of the last added image. If you choose a folder yourself, it is kept and remembered; clear the field to go back to following. Existing files are never overwritten. A duplicate name becomes `name-2.webp`.

Settings are remembered in `.webp-converter.json` in your home folder.

File names are made web-safe: `Zdjęcie Łódź (1).PNG` becomes `zdjecie-lodz-1.webp`.

## Limits

- WebP stores 8 bits per channel, so 16-bit PNGs are reduced to 8.
- A lossless WebP made from a JPEG photo can be larger than the JPEG.
- WebP allows at most 16383 px per side. Set a max resolution for larger images.
- Animated PNGs are not converted as animations.
- Metadata is kept. Phone photos can contain their GPS location.

## Tests

```
python -m unittest
```

## Build the .exe

On Windows:

```
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --onefile --windowed --name WebP-Converter webp_converter.py
```

The result is `dist/WebP-Converter.exe`. GitHub also builds it and attaches it to a release whenever a version tag is pushed:

```
git tag v1.0.0
git push origin v1.0.0
```
