import threading
from dataclasses import dataclass
from typing import List, Optional, Tuple

import pyautogui
from PIL import Image
from PIL import ImageTk
from PIL import ImageOps, ImageFilter
from pynput import mouse, keyboard
import pytesseract
import tkinter as tk
import time
import re
import json
import os


@dataclass
class Region:
    name: str
    top_left: Tuple[int, int]
    size: Tuple[int, int]


class RegionSelector:
    def __init__(self, prompt_label: str):
        self.prompt_label = prompt_label
        self._start_pos: Optional[Tuple[int, int]] = None
        self._end_pos: Optional[Tuple[int, int]] = None
        self._done = threading.Event()

    def select(self) -> Region:
        print(f"\nSelect {self.prompt_label}: Click and drag with LEFT mouse button over the desired area.")
        print("Release the button to confirm the region.")

        rect_id = None

        def on_button_press(event):
            self._start_pos = (event.x_root, event.y_root)

        def on_motion(event):
            nonlocal rect_id
            if not self._start_pos:
                return
            x1, y1 = self._start_pos
            x2, y2 = event.x_root, event.y_root
            left = min(x1, x2)
            top = min(y1, y2)
            right = max(x1, x2)
            bottom = max(y1, y2)
            if rect_id is not None:
                canvas.delete(rect_id)
            rect_id = canvas.create_rectangle(
                left - x_offset,
                top - y_offset,
                right - x_offset,
                bottom - y_offset,
                outline="#00e0ff",
                width=2,
                fill="#00e0ff",
                stipple="gray50"
            )

        def on_button_release(event):
            self._end_pos = (event.x_root, event.y_root)
            root.after(10, root.destroy)

        # Create fullscreen, semi-transparent overlay using Tkinter
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            root.attributes("-fullscreen", True)
        except Exception:
            pass
        root.overrideredirect(True)
        # Measure screen and place at 0,0
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        root.geometry(f"{screen_w}x{screen_h}+0+0")
        # Avoid relying on global window alpha (often unsupported on some Linux WMs).

        # Canvas to draw selection rectangle
        canvas = tk.Canvas(root, bg="black", highlightthickness=0, bd=0)
        canvas.pack(fill=tk.BOTH, expand=True)

        # Draw a live screenshot as the background to simulate transparency
        screenshot_img = pyautogui.screenshot()
        bg_photo = ImageTk.PhotoImage(screenshot_img)
        # Keep a reference to prevent garbage collection
        self._bg_photo = bg_photo
        canvas.create_image(0, 0, anchor="nw", image=bg_photo)

        # In some window managers, window origin may not be 0,0. Track actual offsets.
        root.update_idletasks()
        x_offset = root.winfo_rootx()
        y_offset = root.winfo_rooty()

        # Instruction label (non-intrusive)
        label = canvas.create_text(
            20,
            20,
            anchor="nw",
            text=f"Selecting {self.prompt_label}: click-drag-release",
            fill="#ffffff"
        )

        # Bind mouse events to the overlay
        root.bind("<ButtonPress-1>", on_button_press)
        root.bind("<B1-Motion>", on_motion)
        root.bind("<ButtonRelease-1>", on_button_release)

        root.deiconify()
        root.mainloop()

        if not self._start_pos or not self._end_pos:
            raise RuntimeError("Region selection failed. Start or end position missing.")

        x1, y1 = self._start_pos
        x2, y2 = self._end_pos
        left = min(x1, x2)
        top = min(y1, y2)
        width = abs(x2 - x1)
        height = abs(y2 - y1)
        if width == 0 or height == 0:
            raise RuntimeError("Selected region has zero width or height. Please try again.")

        return Region(self.prompt_label, (left, top), (width, height))


def grab_region_image(region: Region) -> Image.Image:
    left, top = region.top_left
    width, height = region.size
    screenshot = pyautogui.screenshot(region=(left, top, width, height))
    # Basic preprocessing: convert to grayscale
    return screenshot.convert("L")


def preprocess_image(img: Image.Image) -> Image.Image:
    # Expect grayscale input. Enhance contrast, upscale, and sharpen slightly
    if img.mode != "L":
        img = img.convert("L")
    img = ImageOps.autocontrast(img)
    w, h = img.size
    # 2x upscale helps Tesseract on small UI text
    img = img.resize((max(1, w * 2), max(1, h * 2)), Image.BICUBIC)
    img = ImageOps.autocontrast(img)
    img = img.filter(ImageFilter.UnsharpMask(radius=1, percent=150, threshold=3))
    return img


def ocr_image(img: Image.Image, lang: str = "eng", *, oem: int = 3, psm: int = 6, tessdata_dir: Optional[str] = None) -> str:
    config_parts = [f"--oem {oem}", f"--psm {psm}"]
    if tessdata_dir:
        config_parts.append(f"--tessdata-dir {tessdata_dir}")
    config = " ".join(config_parts)
    return pytesseract.image_to_string(img, lang=lang, config=config)


def print_regions_ocr(regions: List[Region], lang: str = "eng") -> None:
    print("\n--- OCR OUTPUT ---")
    texts_by_region = {}
    for region in regions:
        img = grab_region_image(region)
        img = preprocess_image(img)
        # Tune OEM/PSM as needed; 3=Default LSTM, 6=Assume a uniform block of text
        text = ocr_image(img, lang=lang, oem=3, psm=6, tessdata_dir=None)
        cleaned = text.strip()
        texts_by_region[region.name] = cleaned
        print(f"[{region.name}]\n{cleaned}\n")
    print("------------------\n")

    # After raw OCR, attempt to parse and print actual values
    parsed = parse_game_info(texts_by_region)
    if parsed:
        print("Parsed Values:")
        for key, value in parsed.items():
            print(f"- {key}: {value}")
        print("")


def parse_game_info(texts_by_region: dict) -> dict:
    """Extract structured values from OCR text per region.

    Returns a dict with keys like Time, Period, Clock, Score, Down, Distance,
    Yardline, Favorite, FavoriteProb, Underdog, UnderdogProb if found.
    """
    result: dict = {}

    # Time region (e.g., "@ LIVE - 1Q - 9:53")
    time_text = texts_by_region.get("Time", "")
    if time_text:
        # Remove stray symbols
        t = time_text.replace("@", " ").strip()
        # Extract period like 1Q/2Q/HALF and clock like 9:53
        m = re.search(r"(\b[1-4]\s*[Qq]|HALF|OT)\b.*?(\d{1,2}:\d{2})", t)
        if m:
            result["Period"] = m.group(1).upper().replace(" ", "")
            result["Clock"] = m.group(2)
        else:
            # Fallback: just capture the first time-like string
            tm = re.search(r"\d{1,2}:\d{2}", t)
            if tm:
                result["Clock"] = tm.group(0)
        if "LIVE" in t.upper():
            result["Live"] = True

    # Score region (e.g., "3-0" or "LAC 3 - 0 LV")
    score_text = texts_by_region.get("Score", "")
    if score_text:
        m = re.search(r"(\d{1,2})\s*[-–]\s*(\d{1,2})", score_text)
        if m:
            result["Score"] = f"{m.group(1)}-{m.group(2)}"

    # Down and Distance (e.g., "3RD & 7 at LAC 26")
    dnd_text = texts_by_region.get("Down and Distance", "")
    if dnd_text:
        # Normalize
        t = dnd_text.replace("RD", "").replace("TH", "").replace("ND", "").replace("ST", "").upper()
        m = re.search(r"\b([1-4])\b\s*&\s*(\d{1,2})", t)
        if m:
            result["Down"] = int(m.group(1))
            result["Distance"] = int(m.group(2))
        # Handle missing spaces or trailing noise: e.g., "atLV 25v"
        y = re.search(r"AT\s*([A-Z]{2,4})\s*(\d{1,2})\b", t)
        if y:
            side = y.group(1)
            yard = int(y.group(2))
            # Keep legacy combined field and add disambiguated fields
            result["Yardline"] = f"{side} {yard}"
            result["FieldSide"] = side
            result["YardlineNum"] = yard

    # Betting Odds (two team lines with percentages)
    odds_text = texts_by_region.get("Betting Odds", "")
    if odds_text:
        # Try to capture like: Team A ... 67%  /  Team B ... 33%
        lines = [ln.strip() for ln in odds_text.splitlines() if ln.strip()]
        # Collapse percent-bearing lines with the preceding name if needed
        teams: list[Tuple[str, Optional[int]]] = []
        buffer_name: Optional[str] = None
        for ln in lines:
            pm = re.search(r"(\d{1,3})\s*%", ln)
            if pm:
                pct = int(pm.group(1))
                if buffer_name:
                    teams.append((buffer_name, pct))
                    buffer_name = None
                else:
                    # Name and percent on same line
                    name = re.sub(r"\d+\s*%", "", ln).strip()
                    if name:
                        teams.append((name, pct))
            else:
                # likely a team name line
                if buffer_name:
                    # push previous name without pct if a new name appears
                    teams.append((buffer_name, None))
                buffer_name = ln
        if buffer_name:
            teams.append((buffer_name, None))

        if len(teams) >= 2:
            # Choose the two with percents if available
            with_pct = [(n, p) for n, p in teams if p is not None]
            if len(with_pct) >= 2:
                (fav_name, fav_pct), (dog_name, dog_pct) = with_pct[:2]
            else:
                # Fallback: first two entries
                (fav_name, fav_pct), (dog_name, dog_pct) = teams[0], teams[1]
            # Decide favorite by higher pct if both present
            if fav_pct is not None and dog_pct is not None and dog_pct > fav_pct:
                fav_name, dog_name = dog_name, fav_name
                fav_pct, dog_pct = dog_pct, fav_pct

            result["Favorite"] = fav_name
            if fav_pct is not None:
                result["FavoriteProb"] = f"{fav_pct}%"
            result["Underdog"] = dog_name
            if dog_pct is not None:
                result["UnderdogProb"] = f"{dog_pct}%"

    return result


def regions_file_path() -> str:
    # Save JSON alongside this script
    return os.path.join(os.path.dirname(__file__), "regions.json")


def save_regions_to_json(path: str, regions: List[Region]) -> None:
    data = [
        {
            "name": r.name,
            "top_left": [r.top_left[0], r.top_left[1]],
            "size": [r.size[0], r.size[1]],
        }
        for r in regions
    ]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def load_regions_from_json(path: str) -> List[Region]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    regions: List[Region] = []
    for item in data:
        name = item.get("name", "Region")
        tl = item.get("top_left", [0, 0])
        sz = item.get("size", [0, 0])
        regions.append(Region(name=name, top_left=(int(tl[0]), int(tl[1])), size=(int(sz[0]), int(sz[1]))))
    return regions


def main():
    # Configure your region names here
    region_names = [
        "Time",
        "Score",
        "Down and Distance",
        "Betting Odds",
    ]

    print("This tool lets you define 3 screen regions and OCR them on SPACE. Press ESC to exit.")
    print("If you have multiple monitors, positions are in virtual screen coordinates.")
    time.sleep(1)
    regions_path = regions_file_path()
    regions: List[Region] = []

    if os.path.exists(regions_path):
        print(f"Found existing regions file: {regions_path}")
        choice = input("Use existing regions or overwrite? [U/o]: ").strip().lower()
        if choice == "o" or choice == "overwrite":
            pass  # fall through to selection
        else:
            try:
                regions = load_regions_from_json(regions_path)
                for r in regions:
                    left, top = r.top_left
                    width, height = r.size
                    print(f"Loaded {r.name}: left={left}, top={top}, width={width}, height={height}")
            except Exception as e:
                print(f"Failed to load regions; proceeding to selection. Error: {e}")
                regions = []

    if not regions:
        for name in region_names:
            time.sleep(0.1)
            selector = RegionSelector(name)
            try:
                region = selector.select()
            except Exception as e:
                print(f"Error selecting {name}: {e}")
                return
            regions.append(region)
            left, top = region.top_left
            width, height = region.size
            print(f"Selected {name}: left={left}, top={top}, width={width}, height={height}")
        try:
            save_regions_to_json(regions_path, regions)
            print(f"Saved regions to {regions_path}")
        except Exception as e:
            print(f"Warning: failed to save regions JSON: {e}")

    print("\nReady.")
    print("Press SPACE to OCR all regions, ESC to quit.")

    stop_event = threading.Event()

    def on_press(key):
        try:
            if key == keyboard.Key.esc:
                stop_event.set()
                return False  # stop listener
            if key == keyboard.Key.space:
                print_regions_ocr(regions, lang="eng")
        except Exception as e:
            print(f"Error during key handling: {e}")

    with keyboard.Listener(on_press=on_press) as listener:
        listener.join()

    print("Exiting.")


if __name__ == "__main__":
    try:
        from main import run
        run()
    except Exception:
        # Fallback to legacy behavior if new main fails
        main()


