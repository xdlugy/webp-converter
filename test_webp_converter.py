import subprocess
import tempfile
import unittest
from pathlib import Path

from webp_converter import DEFAULTS, convert, find_magick, load_settings, parse_max_px, safe_name, save_settings

MAGICK = find_magick()


def magick(*arguments):
    return subprocess.run([MAGICK, *map(str, arguments)], check=True, capture_output=True).stdout


def pixels(path, layout="rgba"):
    return magick(path, "-depth", "8", f"{layout}:-")


def size(path):
    return magick(path, "-format", "%wx%h", "info:-").decode()


class NameTests(unittest.TestCase):
    def test_safe_name(self):
        for stem, expected in {
            "Zdjęcie Łódź (1)": "zdjecie-lodz-1",
            "Straße_100% [final]": "strasse-100-final",
            "../a.b": "a-b",
            "日本": "image",
            "CON": "image-con",
            "x" * 300: "x" * 100,
        }.items():
            self.assertEqual(safe_name(stem), expected)


class SettingsTests(unittest.TestCase):
    def test_round_trip_and_damaged_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            self.assertEqual(load_settings(path), DEFAULTS)
            settings = {"max_px": "1000", "lossy": True, "quality": 70, "out_dir": folder}
            save_settings(settings, path)
            self.assertEqual(load_settings(path), settings)
            save_settings({"max_px": 5, "lossy": "x", "quality": 900, "out_dir": folder + "/gone"}, path)
            self.assertEqual(load_settings(path), DEFAULTS)
            for damaged in ("{", "[]"):
                path.write_text(damaged)
                self.assertEqual(load_settings(path), DEFAULTS)

    def test_max_px(self):
        self.assertIsNone(parse_max_px(" "))
        self.assertEqual(parse_max_px("1000"), 1000)
        for text in ("0", "-5", "1.5", "abc", "16384"):
            with self.assertRaises(ValueError):
                parse_max_px(text)


class ConvertTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(MAGICK, "ImageMagick with WebP support is required")
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.dir = Path(temporary.name)
        self.out = self.dir / "out"
        self.out.mkdir()

    def transparent_png(self):
        """64x64 PNG whose alpha runs from 0 to 255 over varied colours."""
        raw = bytes(v for y in range(64) for x in range(64) for v in (x * 4, y * 4, (x * y) % 256, x * 255 // 63))
        (self.dir / "raw.rgba").write_bytes(raw)
        path = self.dir / "alpha.png"
        magick("-size", "64x64", "-depth", "8", self.dir / "raw.rgba", path)
        self.assertEqual(pixels(path), raw)
        return path

    def test_lossless_png_is_identical(self):
        source = self.transparent_png()
        self.assertEqual(pixels(convert(MAGICK, source, self.out)), pixels(source))

    def test_lossy_keeps_alpha(self):
        source = self.transparent_png()
        result = convert(MAGICK, source, self.out, quality=50)
        self.assertEqual(pixels(result)[3::4], pixels(source)[3::4])
        self.assertNotEqual(pixels(result), pixels(source))

    def test_resize_keeps_partial_alpha(self):
        alpha = pixels(convert(MAGICK, self.transparent_png(), self.out, max_px=32))[3::4]
        self.assertEqual(len(alpha), 32 * 32)
        self.assertLess(min(alpha), 20)
        self.assertGreater(max(alpha), 235)
        self.assertGreater(len(set(alpha)), 10)

    def test_max_resolution(self):
        for original, expected in (("2000x1000", "1000x500"), ("2000x4000", "500x1000"), ("300x200", "300x200")):
            source = self.dir / f"{original}.png"
            magick("-size", original, "xc:red", source)
            self.assertEqual(size(convert(MAGICK, source, self.out, max_px=1000)), expected)

    def test_lossless_jpeg_is_identical(self):
        source = self.dir / "photo.jpg"
        magick("-size", "80x60", "plasma:red-blue", source)
        self.assertEqual(pixels(convert(MAGICK, source, self.out), "rgb"), pixels(source, "rgb"))

    def test_odd_names_and_collisions(self):
        data = self.transparent_png().read_bytes()
        for name, expected in (("a [1] %d.png", "a-1-d.webp"), ("A-1-D.png", "a-1-d-2.webp"), ("-ł.png", "l.webp")):
            source = self.dir / name
            source.write_bytes(data)
            self.assertEqual(convert(MAGICK, source, self.out).name, expected)

    def test_bad_files_leave_no_output(self):
        fake = self.dir / "fake.png"
        fake.write_text("not an image")
        damaged = self.dir / "damaged.png"
        damaged.write_bytes(self.transparent_png().read_bytes()[:200])
        photo = self.dir / "photo.jpg"
        magick("-size", "400x400", "plasma:", photo)
        cut_off = self.dir / "cut-off.jpg"
        cut_off.write_bytes(photo.read_bytes()[: photo.stat().st_size // 2])
        for source in (fake, damaged, cut_off):
            with self.assertRaises((ValueError, RuntimeError)):
                convert(MAGICK, source, self.out)
        self.assertEqual(list(self.out.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
