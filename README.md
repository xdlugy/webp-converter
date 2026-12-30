# WebP Converter

A small desktop app that converts batches of PNG and JPEG images to WebP. PNG transparency is kept, including partial transparency. Runs on Windows 10/11 and Linux.

## Install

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

## Run

From this folder:

```
python webp_converter.py
```

On Linux, use `python3`.

1. Add images.
2. Optionally set a max resolution.
3. Choose an output folder and press **Convert**.

## Settings

- **Max resolution:** the longest side in pixels. At 1000, a 2000x1000 image becomes 1000x500 and a 2000x4000 image becomes 500x1000. Images are never enlarged or stretched. Leave it blank to keep the original size.
- **Smaller files (lossy):** off by default, so pixels are not degraded. Turn it on to choose a quality from 1 to 100. Transparency stays lossless either way.
- **Output folder:** existing files are never overwritten. A duplicate name becomes `name-2.webp`.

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
