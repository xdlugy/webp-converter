"""Batch-convert PNG and JPEG images to WebP with ImageMagick, keeping transparency."""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import unicodedata
from pathlib import Path

MAX_WEBP_SIDE = 16383
SETTINGS_FILE = Path.home() / ".webp-converter.json"
DEFAULTS = {"max_px": "", "lossy": False, "quality": 85, "out_dir": ""}
SIGNATURES = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpeg"}
# Letters that Unicode normalisation does not split into a base letter plus an accent.
LETTERS = str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ð": "d", "þ": "th", "æ": "ae", "œ": "oe", "ı": "i"})
RESERVED = re.compile(r"(con|prn|aux|nul|com[1-9]|lpt[1-9])")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
INSTALL_HELP = (
    "ImageMagick with WebP support was not found.\n\n"
    "Windows:  winget install ImageMagick.ImageMagick\n"
    "Ubuntu/Debian:  sudo apt install imagemagick\n\n"
    "Then start this app again (on Windows, from a new terminal)."
)


def find_magick():
    """Return the path of an ImageMagick that can write WebP, or None."""
    # On Windows, "convert" is an unrelated system disk tool.
    for name in ("magick",) if os.name == "nt" else ("magick", "convert"):
        path = shutil.which(name)
        if not path:
            continue
        try:
            formats = subprocess.run([path, "-list", "format"], capture_output=True, creationflags=NO_WINDOW)
        except OSError:
            continue
        if re.search(rb"^\s*WEBP\*?\s.*\srw", formats.stdout, re.MULTILINE):
            return path
    return None


def safe_name(stem):
    """Reduce a file name (without extension) to a-z, 0-9 and single hyphens."""
    text = unicodedata.normalize("NFKD", stem.casefold().translate(LETTERS))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:100].strip("-")
    return f"image-{text}" if RESERVED.fullmatch(text) else text or "image"


def parse_max_px(text):
    """Return the longest side in pixels, or None for the original size."""
    text = text.strip()
    if not text:
        return None
    if not re.fullmatch(r"[0-9]{1,5}", text) or not 1 <= int(text) <= MAX_WEBP_SIDE:
        raise ValueError(f"Max resolution must be blank or a whole number from 1 to {MAX_WEBP_SIDE}.")
    return int(text)


def write_new(out_dir, name, data):
    """Write data to name.webp, or name-2.webp and so on, never replacing a file."""
    number = 1
    while True:
        target = Path(out_dir) / (f"{name}.webp" if number == 1 else f"{name}-{number}.webp")
        try:
            file = open(target, "xb")
            break
        except FileExistsError:
            number += 1
    try:
        with file:
            file.write(data)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target


def convert(magick, source, out_dir, max_px=None, quality=None):
    """Convert one image and return the new path. quality=None means lossless."""
    source = Path(source)
    # Unbuffered, so seek(0) also rewinds the handle that ImageMagick inherits.
    with open(source, "rb", buffering=0) as file:
        head = file.read(8)
        kind = next((k for signature, k in SIGNATURES.items() if head.startswith(signature)), None)
        if not kind:
            raise ValueError("not a PNG or JPEG image")
        file.seek(0)
        command = [magick, f"{kind}:-", "-auto-orient"]
        if max_px:
            command += ["-resize", f"{max_px}x{max_px}>"]
        # "exact" keeps the colours stored under fully transparent pixels.
        command += ["-define", "webp:exact=true"]
        if quality is None:
            command += ["-quality", "100", "-define", "webp:lossless=true"]
        else:
            command += ["-quality", str(quality), "-define", "webp:alpha-quality=100"]
        # Piping keeps characters such as % and [ in file names away from ImageMagick's own syntax.
        result = subprocess.run(command + ["webp:-"], stdin=file, capture_output=True, creationflags=NO_WINDOW)
    # ImageMagick only warns about a cut-off JPEG and fills the missing part with grey.
    if result.returncode or not result.stdout or b"Premature end of JPEG" in result.stderr:
        message = result.stderr.decode(errors="replace").strip().split(" `")[0]
        raise RuntimeError(message or "ImageMagick failed")
    return write_new(out_dir, safe_name(source.stem), result.stdout)


def load_settings(path=SETTINGS_FILE):
    settings = dict(DEFAULTS)
    try:
        saved = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return settings
    if not isinstance(saved, dict):
        return settings
    try:
        settings["max_px"] = str(parse_max_px(saved["max_px"]) or "")
    except (KeyError, AttributeError, ValueError):
        pass
    if isinstance(saved.get("lossy"), bool):
        settings["lossy"] = saved["lossy"]
    if type(saved.get("quality")) is int and 1 <= saved["quality"] <= 100:
        settings["quality"] = saved["quality"]
    if isinstance(saved.get("out_dir"), str) and os.path.isdir(saved["out_dir"]):
        settings["out_dir"] = saved["out_dir"]
    return settings


def save_settings(settings, path=SETTINGS_FILE):
    try:
        Path(path).write_text(json.dumps(settings, indent=2), encoding="utf-8")
    except OSError as error:
        print(f"Could not save settings: {error}", file=sys.stderr)


def main():
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        sys.exit("tkinter is missing. On Ubuntu/Debian run: sudo apt install python3-tk")

    root = tk.Tk()
    root.title("WebP Converter")
    root.minsize(620, 560)
    magick = find_magick()
    if not magick:
        root.withdraw()
        messagebox.showerror("WebP Converter", INSTALL_HELP)
        return

    settings = load_settings()
    max_px = tk.StringVar(value=settings["max_px"])
    lossy = tk.BooleanVar(value=settings["lossy"])
    quality = tk.IntVar(value=settings["quality"])
    out_dir = tk.StringVar(value=settings["out_dir"])
    auto_dir = tk.StringVar()  # last folder filled in automatically, so a chosen one is never replaced
    status = tk.StringVar(value="Add images to start.")
    events = queue.Queue()
    cancelled = threading.Event()
    sources = []

    frame = ttk.Frame(root, padding=12)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)
    frame.rowconfigure(1, weight=1)
    frame.rowconfigure(7, weight=1)

    def scrolled(widget_class, row, **options):
        box = ttk.Frame(frame)
        box.grid(row=row, column=0, columnspan=3, sticky="nsew", pady=6)
        widget = widget_class(box, **options)
        bar = ttk.Scrollbar(box, command=widget.yview)
        widget.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        widget.pack(side="left", fill="both", expand=True)
        return widget

    def add_images():
        chosen = filedialog.askopenfilenames(
            title="Add images",
            filetypes=[("PNG and JPEG images", "*.png *.jpg *.jpeg *.PNG *.JPG *.JPEG"), ("All files", "*")],
        )
        add_paths(chosen)

    def add_paths(paths):
        skipped = 0
        for path in map(str, map(Path, paths)):
            if not os.path.isfile(path):
                skipped += 1
                continue
            if out_dir.get() in ("", auto_dir.get()):
                auto_dir.set(os.path.dirname(path))
                out_dir.set(auto_dir.get())
            if path not in sources:
                sources.append(path)
                listbox.insert("end", path)
        note = f" Skipped {skipped} item(s) that are not files." if skipped else ""
        status.set(f"{len(sources)} image(s) in the list.{note}")

    def drop_images(event):
        if str(convert_button.cget("state")) != "disabled":  # ignore drops during a run
            add_paths(root.tk.splitlist(event.data))
        return event.action

    def remove_selected():
        for index in reversed(listbox.curselection()):
            listbox.delete(index)
            del sources[index]
        status.set(f"{len(sources)} image(s) in the list.")

    def clear():
        listbox.delete(0, "end")
        sources.clear()
        status.set("Add images to start.")

    def choose_folder():
        folder = filedialog.askdirectory(title="Output folder", initialdir=out_dir.get() or None)
        if folder:
            out_dir.set(folder)

    def update_quality(*_):
        slider.configure(state="normal" if lossy.get() else "disabled")
        quality_label.configure(text=str(quality.get()) if lossy.get() else "Lossless")

    def store_settings():
        chosen_dir = "" if out_dir.get() == auto_dir.get() else out_dir.get()
        save_settings({"max_px": max_px.get(), "lossy": lossy.get(), "quality": quality.get(), "out_dir": chosen_dir})

    def write_log(line):
        log.configure(state="normal")
        log.insert("end", line + "\n")
        log.configure(state="disabled")
        log.see("end")

    def set_enabled(enabled):
        for widget in controls:
            widget.configure(state="normal" if enabled else "disabled")
        cancel_button.configure(state="disabled" if enabled else "normal")
        if enabled:
            update_quality()

    def work(batch, folder, limit, chosen_quality):
        for path in batch:
            # shortcut: the current image finishes first, kill the ImageMagick process if that gets too slow
            if cancelled.is_set():
                break
            try:
                target = convert(magick, path, folder, limit, chosen_quality)
                events.put((True, f"OK  {Path(path).name}  ->  {target.name}"))
            except Exception as error:  # one bad file must not stop the batch
                events.put((False, f"FAILED  {Path(path).name}: {error}"))
        events.put(None)

    def cancel():
        cancelled.set()
        cancel_button.configure(state="disabled")
        status.set("Cancelling after the current image...")

    def start():
        try:
            limit = parse_max_px(max_px.get())
        except ValueError as error:
            messagebox.showerror("Max resolution", str(error))
            return
        if not sources:
            messagebox.showerror("No images", "Add at least one image.")
            return
        if not os.path.isdir(out_dir.get()):
            messagebox.showerror("Output folder", "Choose an existing output folder.")
            return
        store_settings()
        cancelled.clear()
        set_enabled(False)
        progress.configure(maximum=len(sources), value=0)
        status.set(f"Converting 0 of {len(sources)}...")
        arguments = (list(sources), out_dir.get(), limit, quality.get() if lossy.get() else None)
        threading.Thread(target=work, args=arguments, daemon=True).start()
        poll(len(sources), 0, 0)

    def poll(total, done, failed):
        while not events.empty():
            event = events.get()
            if event is None:
                left = total - done
                summary = f"{done - failed} converted, {failed} failed"
                status.set(f"Cancelled: {summary}, {left} not converted." if left else f"Done: {summary}.")
                set_enabled(True)
                return
            succeeded, line = event
            done += 1
            failed += not succeeded
            write_log(line)
            progress.configure(value=done)
            if not cancelled.is_set():
                status.set(f"Converting {done} of {total}...")
        root.after(100, poll, total, done, failed)

    def close():
        store_settings()
        root.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(row=0, column=0, columnspan=3, sticky="w")
    add_button = ttk.Button(buttons, text="Add images...", command=add_images)
    remove_button = ttk.Button(buttons, text="Remove selected", command=remove_selected)
    clear_button = ttk.Button(buttons, text="Clear", command=clear)
    for button in (add_button, remove_button, clear_button):
        button.pack(side="left", padx=(0, 6))
    listbox = scrolled(tk.Listbox, 1, selectmode="extended", height=8)
    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD
        TkinterDnD.require(root)
        listbox.drop_target_register(DND_FILES)
        listbox.dnd_bind("<<Drop>>", drop_images)
        status.set("Add images or drop them on the list.")
    except (ImportError, RuntimeError, tk.TclError):
        pass  # optional: everything else works without drag and drop

    ttk.Label(frame, text="Max resolution (px)").grid(row=2, column=0, sticky="w", pady=4)
    size_entry = ttk.Entry(frame, textvariable=max_px, width=10)
    size_entry.grid(row=2, column=1, sticky="w", padx=8)
    ttk.Label(frame, text="Longest side. Blank keeps the original size.").grid(row=2, column=1, sticky="w", padx=(96, 0))

    lossy_box = ttk.Checkbutton(frame, text="Smaller files (lossy)", variable=lossy, command=update_quality)
    lossy_box.grid(row=3, column=0, sticky="w", pady=4)
    slider = ttk.Scale(frame, from_=1, to=100, command=lambda value: (quality.set(round(float(value))), update_quality()))
    slider.grid(row=3, column=1, sticky="ew", padx=8)
    quality_label = ttk.Label(frame, width=9)
    quality_label.grid(row=3, column=2, sticky="w")

    ttk.Label(frame, text="Output folder").grid(row=4, column=0, sticky="w", pady=4)
    folder_entry = ttk.Entry(frame, textvariable=out_dir)
    folder_entry.grid(row=4, column=1, sticky="ew", padx=8)
    folder_button = ttk.Button(frame, text="Browse...", command=choose_folder)
    folder_button.grid(row=4, column=2)

    actions = ttk.Frame(frame)
    actions.grid(row=5, column=0, sticky="w", pady=(8, 4))
    convert_button = ttk.Button(actions, text="Convert", command=start)
    convert_button.pack(side="left", padx=(0, 6))
    cancel_button = ttk.Button(actions, text="Cancel", command=cancel, state="disabled")
    cancel_button.pack(side="left")
    progress = ttk.Progressbar(frame)
    progress.grid(row=5, column=1, columnspan=2, sticky="ew", padx=(8, 0))
    ttk.Label(frame, textvariable=status).grid(row=6, column=0, columnspan=3, sticky="w")
    log = scrolled(tk.Text, 7, height=8, state="disabled", wrap="word")

    controls = (add_button, remove_button, clear_button, listbox, size_entry, lossy_box, slider,
                folder_entry, folder_button, convert_button)
    slider.set(quality.get())
    update_quality()
    root.protocol("WM_DELETE_WINDOW", close)
    root.mainloop()


if __name__ == "__main__":
    main()
