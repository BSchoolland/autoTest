import os
import shutil
from typing import Literal, Optional, Tuple
import base64
import pytesseract
import threading

from dotenv import load_dotenv
load_dotenv()

import pyautogui
from PIL import Image, ImageTk
import time
import tkinter as tk
import numpy as np
from pynput import keyboard
from rapidfuzz import fuzz

# Import visual CLI functions
from commandLineVisuals import CLI, ProgressSpinner, print_colored_text

pyautogui.FAILSAFE = True
upscaled = False
last_failure_reason: Optional[str] = None

"""
On-Demand Button Image Capture System

This script captures button images only when they're actually needed, not at startup.

Usage:
- Button images are captured automatically when first used (e.g., when clicking check button)
- The system will prompt you to click on the button when it's needed and doesn't exist yet
- Subsequent uses will use the saved button images from the buttons/ directory
- Reset images: Run with --reset-images flag to clear existing images and re-capture them when needed

The system uses a highlighting overlay similar to the region selector to help you click on the correct buttons.

OCR Improvements:
- All OCR operations now use only the right half of the screen by default
- This prevents interference from sidebars, menus, and other edge UI elements
- For AI analysis, screenshots also use only the right half to focus on main content
"""

# EasyOCR fallback (optional)
try:
    import easyocr
    EASYOCR_AVAILABLE = True
    easyocr_reader = easyocr.Reader(['en'])
except ImportError:
    EASYOCR_AVAILABLE = False
    easyocr_reader = None


def _normalize_text(s: str, case_sensitive: bool) -> str:
    text = " ".join(s.split())
    return text if case_sensitive else text.lower()


def _token_matches(word: str, token: str) -> bool:
    """Return True if OCR word matches search token using fuzzy match for tokens > 3 chars.
    For tokens with length <= 3, require exact match to avoid over-matching symbols/short words.
    """
    if len(token) <= 3:
        return word == token
    return fuzz.ratio(word, token) >= 85


def safe_write(text: str) -> None:
    """Type text, manually emitting '<' with Shift+',' to avoid layout issues.

    Falls back to normal write for all other characters to keep behavior simple.
    """
    for ch in text:
        if ch == '<':
            try:
                pyautogui.keyDown('shift')
                pyautogui.press(',')
            finally:
                try:
                    pyautogui.keyUp('shift')
                except Exception:
                    pass
        else:
            pyautogui.write(ch)


class ButtonCapture:
    def __init__(self, button_name: str):
        self.button_name = button_name
        self._start_pos: Optional[Tuple[int, int]] = None
        self._end_pos: Optional[Tuple[int, int]] = None
        self._done = threading.Event()
        self._skipped = False

    def capture(self) -> Image.Image:
        print(f"\nCapture {self.button_name}: Click and drag with LEFT mouse button over the desired area.")
        print("Release the button to confirm the region.")
        print("Press SPACE to skip (assume button not found) or ESC for emergency exit.")

        rect_id = None
        self._skipped = False

        # Keyboard handler
        def on_press(key):
            try:
                if key == keyboard.Key.space:
                    print(f"\nSPACE pressed - skipping {self.button_name} capture")
                    self._skipped = True
                    try:
                        root.destroy()
                    except:
                        pass
                    return False  # Stop listener
                elif key == keyboard.Key.esc:
                    print("\nESC pressed - emergency exit")
                    try:
                        root.destroy()
                    except:
                        pass
                    import os
                    os._exit(1)
            except Exception as e:
                print(f"Keyboard error: {e}")

        # Start keyboard listener
        listener = keyboard.Listener(on_press=on_press)
        listener.start()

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
        try:
            bg_photo = ImageTk.PhotoImage(screenshot_img)
            # Keep a reference to prevent garbage collection
            self._bg_photo = bg_photo
            canvas.create_image(0, 0, anchor="nw", image=bg_photo)
        except tk.TclError as e:
            if "application has been destroyed" in str(e):
                print(f"\nTkinter destroyed during setup - exiting capture for {self.button_name}")
                return None
            else:
                raise

        # In some window managers, window origin may not be 0,0. Track actual offsets.
        try:
            root.update_idletasks()
            x_offset = root.winfo_rootx()
            y_offset = root.winfo_rooty()
        except tk.TclError as e:
            if "application has been destroyed" in str(e):
                print(f"\nTkinter destroyed during setup - exiting capture for {self.button_name}")
                return None
            else:
                raise

        # Emergency exit handler
        def emergency_exit(event=None):
            print("\nEMERGENCY EXIT: Escape key pressed - terminating program")
            try:
                root.destroy()
            except:
                pass
            import sys
            import os
            os._exit(1)  # Force exit even if threads are stuck

        # Instruction label (non-intrusive)
        try:
            label = canvas.create_text(
                20,
                20,
                anchor="nw",
                text=f"Capturing {self.button_name}: click-drag-release\nPress SPACE to skip or ESC for EMERGENCY EXIT",
                fill="#ffffff"
            )
        except tk.TclError as e:
            if "application has been destroyed" in str(e):
                print(f"\nTkinter destroyed during setup - exiting capture for {self.button_name}")
                return None
            else:
                raise

        # Bind mouse events to the overlay
        try:
            root.bind("<ButtonPress-1>", on_button_press)
            root.bind("<B1-Motion>", on_motion)
            root.bind("<ButtonRelease-1>", on_button_release)
            
            # Emergency escape binding - works even if window is stuck
            root.bind("<Escape>", emergency_exit)
            root.bind("<KeyPress-Escape>", emergency_exit)
            root.focus_set()  # Ensure window can receive keyboard events

            root.deiconify()
            root.mainloop()
        except tk.TclError as e:
            if "application has been destroyed" in str(e):
                print(f"\nTkinter destroyed during event setup - exiting capture for {self.button_name}")
                return None
            else:
                raise

        # Check if capture was skipped via space bar
        if self._skipped:
            raise RuntimeError(f"Button capture skipped for {self.button_name} (SPACE pressed)")

        if not self._start_pos or not self._end_pos:
            raise RuntimeError("Button capture failed. Start or end position missing.")

        x1, y1 = self._start_pos
        x2, y2 = self._end_pos
        left = min(x1, x2)
        top = min(y1, y2)
        width = abs(x2 - x1)
        height = abs(y2 - y1)
        if width == 0 or height == 0:
            raise RuntimeError("Selected region has zero width or height. Please try again.")
        time.sleep(1)
        # Take screenshot of the selected region
        screenshot = pyautogui.screenshot(region=(left, top, width, height))
        return screenshot


def get_button_image_path(button_name: str, reset_images: bool = False) -> Optional[str]:
    """
    Get the path to a button image, capturing it if it doesn't exist or if reset is requested.

    Args:
        button_name: Name of the button (e.g., 'check', 'continue_green')
        reset_images: If True, force re-capture of the image

    Returns:
        Path to the button image file, or None if button not found
    """
    buttons_dir = os.path.join(os.path.dirname(__file__), "buttons")
    image_path = os.path.join(buttons_dir, f"{button_name}.png")

    if reset_images or not os.path.exists(image_path):
        print(f"\n{'='*50}")
        print(f"{'Re-capturing' if reset_images else 'Capturing'} button image for: {button_name}")
        print(f"{'='*50}")

        # Wait for user to be ready
        if not reset_images:
            print("Please ensure the button is visible on screen.")
            print("You will see a semi-transparent overlay showing your screen.")
            print("Click and drag to capture the button area.")
            print("Press SPACE to skip (if button not found) or ESC for emergency exit.")
            time.sleep(2)

        try:
            capturer = ButtonCapture(button_name)
            button_image = capturer.capture()

            # Check if capture was cancelled due to Tkinter destruction
            if button_image is None:
                print(f"✗ Capture cancelled for {button_name} due to window destruction")
                if not os.path.exists(image_path):
                    print(f"Button {button_name} not found on screen - returning None")
                    return None
                else:
                    print(f"Using existing image for {button_name}")
                    return image_path

            # Ensure buttons directory exists
            os.makedirs(buttons_dir, exist_ok=True)
            # Save the captured image
            button_image.save(image_path)
            print(f"✓ Successfully saved button image to: {image_path}")

        except Exception as e:
            error_msg = str(e)
            # Check if this was a skip (space bar pressed)
            if "capture skipped" in error_msg and "SPACE pressed" in error_msg:
                print(f"✓ Skipped capturing {button_name} (button assumed not found)")
                # If no existing image, return None to indicate button not found
                if not os.path.exists(image_path):
                    print(f"Button {button_name} not found on screen - returning None")
                    return None
                else:
                    print(f"Using existing image for {button_name}")
            else:
                print(f"✗ Failed to capture {button_name}: {e}")
                # If capture fails and no existing image, return None instead of raising
                if not os.path.exists(image_path):
                    print(f"Button {button_name} not found on screen - returning None")
                    return None
                else:
                    print(f"Using existing image for {button_name}")

    return image_path


def ensure_button_image(button_name: str) -> Optional[str]:
    """
    Ensure a button image exists, capturing it if necessary.
    This should be called when a button is actually needed.

    Args:
        button_name: Name of the button to ensure exists

    Returns:
        Path to the button image file, or None if button not found
    """
    return get_button_image_path(button_name, get_reset_flag())


def get_reset_flag() -> bool:
    """
    Check if the --reset-images command line argument is provided.
    """
    import sys
    return "--reset-images" in sys.argv


def clickText(
    text: str,
    region: Optional[Tuple[int, int, int, int]] = None,
    case_sensitive: bool = False,
    bottom_fraction: float = 1,
) -> bool:
    """
    OCR the screen to find the lowest occurrence of `text` in the bottom region and click it.
    Uses Tesseract for longer text and EasyOCR as a fallback for short/symbol text.

    By default, uses only the right half of the screen.
    """
    # If no region specified, use right half of screen (50% to 100%)
    if region is None:
        screen_width, screen_height = pyautogui.size()
        left_margin = int(screen_width * 0.5)
        right_half_width = screen_width - left_margin
        region = (left_margin, 0, right_half_width, screen_height)

    screenshot = pyautogui.screenshot(region=region)
    gray = screenshot.convert("L")

    # Upscale to improve OCR accuracy
    cw, ch = gray.size
    gray = gray.resize((cw * 2, ch * 2), resample=Image.LANCZOS)

    # ---------- Pass 1: Normal Tesseract (for longer words) ----------
    config_normal = r'--oem 3 --psm 6'
    data = pytesseract.image_to_data(gray, config=config_normal, output_type=pytesseract.Output.DICT)

    entries = []
    for i, w in enumerate(data.get("text", [])):
        if not w or str(w).strip() == "":
            continue
        entries.append(
            {
                "text": str(w),
                "left": data["left"][i],
                "top": data["top"][i],
                "width": data["width"][i],
                "height": data["height"][i],
            }
        )

    # ---------- Pass 2: Symbol-focused OCR (for single chars) ----------
    if not entries or len(text.strip()) <= 2:
        config_symbols = r'--oem 3 --psm 13 -c tessedit_char_whitelist=<>/{}[]()'
        data_sym = pytesseract.image_to_data(gray, config=config_symbols, output_type=pytesseract.Output.DICT)
        for i, w in enumerate(data_sym.get("text", [])):
            if not w or str(w).strip() == "":
                continue
            entries.append(
                {
                    "text": str(w),
                    "left": data_sym["left"][i],
                    "top": data_sym["top"][i],
                    "width": data_sym["width"][i],
                    "height": data_sym["height"][i],
                }
            )

    # ---------- Pass 3: EasyOCR fallback ----------
    if not entries and EASYOCR_AVAILABLE:
        result = easyocr_reader.readtext(np.array(gray))
        for (bbox, word, prob) in result:
            (x0, y0), (_, _), (x1, y1), (_, _) = bbox
            entries.append(
                {
                    "text": word,
                    "left": int(x0),
                    "top": int(y0),
                    "width": int(x1 - x0),
                    "height": int(y1 - y0),
                }
            )

    if not entries:
        return False

    # ---------- Match search tokens ----------
    search_tokens = [t for t in _normalize_text(text, case_sensitive).split(" ") if t]
    if not search_tokens:
        return False

    norm_words = [_normalize_text(e["text"], case_sensitive) for e in entries]

    n = len(entries)
    m = len(search_tokens)
    candidates = []

    img_height = gray.height
    if region is not None:
        _, region_top, _, region_height = region
        img_height = region_height if region_height else gray.height
    bottom_start = int(img_height * (1 - bottom_fraction))

    # First pass: strict token equality
    for start in range(n):
        if norm_words[start] != search_tokens[0]:
            continue
        end = start
        matched = True
        for t_idx in range(1, m):
            idx = start + t_idx
            if idx >= n or norm_words[idx] != search_tokens[t_idx]:
                matched = False
                break
            end = idx
        if not matched:
            continue

        left = min(entries[i]["left"] for i in range(start, end + 1))
        top = min(entries[i]["top"] for i in range(start, end + 1))
        right = max(entries[i]["left"] + entries[i]["width"] for i in range(start, end + 1))
        bottom = max(entries[i]["top"] + entries[i]["height"] for i in range(start, end + 1))

        rel_bottom = bottom
        if region is not None:
            rel_bottom = bottom
        if rel_bottom >= bottom_start:
            candidates.append((bottom, left, top, right, bottom))

    # Second pass: fuzzy token match (only if strict failed)
    if not candidates:
        for start in range(n):
            if not _token_matches(norm_words[start], search_tokens[0]):
                continue
            end = start
            matched = True
            for t_idx in range(1, m):
                idx = start + t_idx
                if idx >= n or not _token_matches(norm_words[idx], search_tokens[t_idx]):
                    matched = False
                    break
                end = idx
            if not matched:
                continue

            left = min(entries[i]["left"] for i in range(start, end + 1))
            top = min(entries[i]["top"] for i in range(start, end + 1))
            right = max(entries[i]["left"] + entries[i]["width"] for i in range(start, end + 1))
            bottom = max(entries[i]["top"] + entries[i]["height"] for i in range(start, end + 1))

            rel_bottom = bottom
            if region is not None:
                rel_bottom = bottom
            if rel_bottom >= bottom_start:
                candidates.append((bottom, left, top, right, bottom))

    if not candidates:
        return False

    # Pick the lowest candidate
    _, left, top, right, bottom = max(candidates, key=lambda x: x[0])

    cx = (left + right) // 2
    cy = (top + bottom) // 2

    # Adjust for upscaling
    cx //= 2
    cy //= 2

    if region is not None:
        r_left, r_top, _, _ = region
        cx += r_left
        cy += r_top

    pyautogui.click(cx, cy)
    return True


def clickImage(
    image_path: str,
    region: Optional[Tuple[int, int, int, int]] = None,
    confidence: Optional[float] = None,
    tries: int = 0,
) -> bool:
    """
    Locate the given image on screen and click its center.

    - image_path: path to the template image
    - region: optional (left, top, width, height)
    - confidence: optional float in [0,1]; requires OpenCV if provided
    """
    # if upscaled, scale down the page
    global upscaled
    
    time.sleep(0.3)
    try:
        if confidence is None:
            pt = pyautogui.locateCenterOnScreen(image_path, region=region)
        else:
            pt = pyautogui.locateCenterOnScreen(image_path, region=region, confidence=confidence)
    except Exception:
        pt = None

    if not pt:
        if tries > 3:
            return False
        else:
            time.sleep(0.1)
            return clickImage(image_path, region, confidence, tries + 1)

    pyautogui.click(pt)
    return True
def get_check_path() -> Optional[str]:
    """Get the path to the check button image, capturing it if needed."""
    return ensure_button_image("check")

def get_continue_green_path() -> Optional[str]:
    """Get the path to the continue green button image, capturing it if needed."""
    return ensure_button_image("continue_green")

def get_blankA_path() -> Optional[str]:
    """Get the path to the blankA button image, capturing it if needed."""
    return ensure_button_image("blankA_normal")

def get_blankB_path() -> Optional[str]:
    """Get the path to the blankB button image, capturing it if needed."""
    return ensure_button_image("blankB_normal")

def get_check_greyed_out_path() -> Optional[str]:
    """Get the path to the greyed-out check button image, capturing it if needed."""
    return ensure_button_image("check_greyed_out")

def get_back_path() -> Optional[str]:
    """Get the path to the back button image, capturing it if needed."""
    return ensure_button_image("back")

def get_forward_path() -> Optional[str]:
    """Get the path to the forward button image, capturing it if needed."""
    return ensure_button_image("forward")

def reset_question_with_back_forward() -> bool:
    """
    Reset the question by clicking back then forward buttons.
    Returns True if successful, False if buttons not found.
    """
    back_path = get_back_path()
    forward_path = get_forward_path()

    if not back_path or not forward_path:
        CLI.print_error("Back or forward button not available - cannot reset question")
        return False

    # Click back button
    back_clicked = clickImage(back_path)
    if not back_clicked:
        CLI.print_error("Failed to click back button")
        return False

    time.sleep(0.5)

    # Click forward button
    forward_clicked = clickImage(forward_path)
    if not forward_clicked:
        CLI.print_error("Failed to click forward button")
        return False

    CLI.print_success("Successfully reset question with back/forward buttons")
    time.sleep(1)
    return True

def click_continue_while_exists(path: Optional[str]) -> bool:
    """
    Click the continue button once every 0.75s until the greyed-out Check appears.
    If path is None, assume no continue button is available.
    """

    if path is None:
        CLI.print_warning("No continue button available (button not found)")
        return False
    start_mouse_position = pyautogui.position()
    # move mouse to center of right half of screen
    screen_width, screen_height = pyautogui.size()
    right_half_center_x = int(screen_width * 0.75)  # Center of right half (50%-100%)
    pyautogui.moveTo(right_half_center_x, screen_height / 2)

    check_grey_path = get_check_greyed_out_path()
    is_at_least_one_continue_found = False
    # record current mouse position

    while True:
        try:
            # Search only in right half of screen
            screen_width, screen_height = pyautogui.size()
            right_half_region = (int(screen_width * 0.5), 0, int(screen_width * 0.5), screen_height)
            if check_grey_path and pyautogui.locateOnScreen(check_grey_path, region=right_half_region) is not None:
                CLI.print_success("Detected greyed-out Check; stopping continue clicks")
                break
        except Exception:
            pass

        clicked = clickImage(path)
        if clicked:
            is_at_least_one_continue_found = True
            CLI.print_info("Continue button clicked")
        else:
            # move mouse to start mouse position
            pyautogui.moveTo(start_mouse_position)
            # click
            CLI.print_info("Clicking mouse where blue continue button should be")
            pyautogui.click()


        # move mouse to center of right half of screen
        screen_width, screen_height = pyautogui.size()
        right_half_center_x = int(screen_width * 0.75)  # Center of right half (50%-100%)
        pyautogui.moveTo(right_half_center_x, screen_height / 2)
        time.sleep(0.75)

    return is_at_least_one_continue_found

def answer_text_question_and_continue(answer: str, howAnsweredQuestionShouldLook: str, tries: int = 0) -> bool:
    """
    Answer the given text question and click the continue button.
    """
    ok = clickText(answer, bottom_fraction=0.25)
    if ok:
        CLI.print_success("Answer found and clicked")
    else:
        CLI.print_warning("Answer not found - will type it instead")
    if not ok:
        try:
            safe_write(answer)
            time.sleep(0.1)
            ok = True
        except Exception:
            pass
    time.sleep(0.1)
    # Verify with mini model before clicking check
    verify_image = get_page_screenshot(True)
    looks_right = verify_answer_with_ai(verify_image, howAnsweredQuestionShouldLook)
    if not looks_right:
        CLI.print_warning("Answer verification failed")
        return False

    check_path = get_check_path()
    if check_path:
        ok = clickImage(check_path)
        if ok:
            CLI.print_success("Check button clicked successfully")
        else:
            CLI.print_error("Check button not found")
    else:
        CLI.print_warning("Check button not available (skipped)")
        ok = False

    continue_green_path = get_continue_green_path()
    if continue_green_path:
        ok = clickImage(continue_green_path)
        if ok:
            CLI.print_success("Continue green button clicked successfully")
        else:
            CLI.print_error("Continue green button not found")
    else:
        CLI.print_warning("Continue green button not available (skipped)")
        ok = False

    # continue via green button until check is greyed
    ok2 = click_continue_while_exists(get_continue_green_path())
    if ok2:
        CLI.print_success("Continue button clicked successfully")
    else:
        CLI.print_info("Continue button not found, no problem though!")
    return ok


import instructor
from pydantic import BaseModel


# Define what you want
class Answer(BaseModel):
    answerType: Literal['singleAnswer', 'putInOrder', "cannotAnswer"]
    howAnsweredQuestionShouldLook: str
    orderedAnswers: list[str] | None
    singleAnswer: str | None
    cannotAnswerReason: str | None

examples = [
    {
        "question": """Complete the HTML code

‘a Click to know more</p>

<button>Click me

<p>Now you know more</p>

 

<p> </button>""",
        "answer": ["<p>", "</button>"]
    },
    {
        "question": """You can combine multiple elements in your code.

What's the content of this web page?

<p>This product is awesome</p>

<button>Buy</button>

 

An image and a button

A paragraph text and a button
""",
        "answer": "A paragraph text and a button"
    }
]

# Extract it from natural language

# client = instructor.from_provider("gemini/gemini-2.5-flash")
client = instructor.from_provider("openai/gpt-4.1")
# Secondary lightweight verifier client and schema
# client_mini = instructor.from_provider("gemini/gemini-2.5-flash-lite")
client_mini = instructor.from_provider("openai/gpt-4.1-mini")

class Verification(BaseModel):
    reason: str | None
    enteredAsExpected: bool

def get_answer_with_ai(image_bytes: bytes, should_scale_up: bool = False, prior_failure_note: str | None = None) -> Answer:
    """
    Get the answer to the question shown in the image with AI.
    """
    # Convert image bytes to base64
    image_base64 = base64.b64encode(image_bytes).decode('utf-8')

    # Build examples string from the examples list
    examples_str = "\n\n".join([
        f"Question:\n{ex['question']}\nAnswer: {ex['answer']}" for ex in examples
    ])
    system_prompt = (
        "You are able to analyze images of questions and determine the correct answers. You need to look at the image provided and answer questions that either require clicking the correct answer. If providing a single answer, include the exact text for the answer as it appears on the screen, using the singleAnswer field with no added punctuation or text formatting. If an answer is INCORRECT, do NOT include it in orderedAnswers. If only a single answer is correct, use singleAnswer, not orderedAnswers. If the task is to put several correct answers in the right order, use the orderedAnswers type and include the exact text for each answer as it appears on the screen, with no added punctuation or text formatting. After providing the answer, say how you expect the page to look after the system has entered the answer.  This will help with verification that the system actually selected your answers properly.\n\nExamples:\n" + examples_str
    )
    user_content = [
        {"type": "text", "text": "Analyze this image and answer the question shown:"},
        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_base64}"}},
    ]
    if prior_failure_note:
        user_content.insert(0, {"type": "text", "text": f"Last time we failed because: {prior_failure_note}"})

    return client.chat.completions.create(
        response_model=Answer,
        messages=[
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": user_content
            }
        ],
    )

def verify_answer_with_ai(image_bytes: bytes, howAnsweredQuestionShouldLook: str) -> bool:
    """
    Ask a smaller model if the chosen answer looks right.
    Returns True if it looks right; False otherwise.
    """
    global upscaled
    if upscaled:
        CLI.print_info("Scaling down the page for verification")
        pyautogui.keyDown('ctrl')
        pyautogui.press('-')
        try:
            pyautogui.keyUp('ctrl')
        except Exception:
            pass
        time.sleep(0.1)
        upscaled = False
    # First check if the check button is visible - if not, answers weren't entered properly
    global last_failure_reason
    check_path = get_check_path()
    if not check_path:
        CLI.print_error("Check button not available - cannot verify answer")
        last_failure_reason = "not enough answers were provided in the answer array to fully complete the question"
        return False

    # Check if check button is visible on screen
    try:
        screen_width, screen_height = pyautogui.size()
        right_half_region = (int(screen_width * 0.5), 0, int(screen_width * 0.5), screen_height)
        pt = pyautogui.locateCenterOnScreen(check_path, region=right_half_region)
        if not pt:
            CLI.print_error("Check button not visible on screen - not all answers entered")
            last_failure_reason = "not enough answers were provided in the answer array to fully complete the question"
            return False
    except Exception:
        CLI.print_error("Check button not visible on screen - not all answers entered")
        last_failure_reason = "not enough answers were provided in the answer array to fully complete the question"
        return False

    try:
        image_base64 = base64.b64encode(image_bytes).decode('utf-8')
        system_prompt = (
            "Your job is simply to verify that input worked correctly.  Given what the user was trying to enter into the form, say whether it was entered correctly or not. "
        )
        res = client_mini.chat.completions.create(
            response_model=Verification,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"Here's how the screenshot should look: {howAnsweredQuestionShouldLook} Does it appear exactly as I expected?"},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_base64}"}},
                    ],
                },
            ],
        )
        if not getattr(res, "enteredAsExpected", False):
            reason = getattr(res, "reason", "unknown reason")
            CLI.print_error(f"Answer verification failed: {reason}")
            last_failure_reason = reason
            return False
        reason = getattr(res, "reason", "unknown reason")
        CLI.print_success(f"Answer verification passed: {reason}")
        last_failure_reason = None
        return True
    except Exception:
        last_failure_reason = "unknown error verifying answer"
        return False

    

def click_answers_in_order(answers: list[str], howAnsweredQuestionShouldLook: str, tries: int = 0) -> bool:
    """
    Click the answers in the order they are given.
    """
    if not answers:
        return False
    # Try to click the first; if not found, fall back to typing all with Tabs
    first_clicked = clickText(answers[0], bottom_fraction=0.25)
    if first_clicked:
        CLI.print_success(f"First answer found and clicked: {answers[0]}")
    else:
        CLI.print_warning(f"First answer not found - will type all answers with Tabs: {answers[0]}")

    if not first_clicked:
        try:
            safe_write(answers[0])
            time.sleep(0.1)
            for answer in answers[1:]:
                pyautogui.press('tab')
                time.sleep(0.05)
                safe_write(answer)
                time.sleep(0.1)
            ok = True
        except Exception:
            ok = False
    else:
        ok = True
        for answer in answers[1:]:
            clicked = clickText(answer, bottom_fraction=0.25)
            if clicked:
                CLI.print_success(f"Answer clicked: {answer}")
            else:
                CLI.print_warning(f"Answer not found: {answer}")
            ok = ok and clicked
    time.sleep(0.25)
    # Verify with mini model before clicking check
    verify_image = get_page_screenshot(True)
    looks_right = verify_answer_with_ai(verify_image, howAnsweredQuestionShouldLook)
    if not looks_right:
        CLI.print_warning("Ordered answers verification failed")
        return False

    check_path = get_check_path()
    if check_path:
        ok = clickImage(check_path)
        if ok:
            CLI.print_success("Check button clicked successfully")
        else:
            CLI.print_error("Check button not found")
    else:
        CLI.print_warning("Check button not available (skipped)")
        ok = False

    continue_green_path = get_continue_green_path()
    if continue_green_path:
        ok = clickImage(continue_green_path)
        if ok:
            CLI.print_success("Continue green button clicked successfully")
        else:
            CLI.print_error("Continue green button not found")
    else:
        CLI.print_warning("Continue green button not available (skipped)")
        ok = False

    # continue via green button until check is greyed
    ok2 = click_continue_while_exists(get_continue_green_path())
    if ok2:
        CLI.print_success("Continue button clicked successfully")
    else:
        CLI.print_info("Continue button not found, no problem though!")
    return ok
    

def get_page_screenshot(for_verifier: bool = False) -> bytes:
    """
    Get a screenshot of the current page as bytes.
    Uses only the right half of the screen.
    """
    screenshot = pyautogui.screenshot()
    width, height = screenshot.size

    # Use right half of screen (50% to 100%)
    left_margin = int(width * 0.5)
    right_half_width = width - left_margin

    top_cut = int(height * 0.17)
    if for_verifier:
        bottom_cut = int(height * 0.80)
    else:
        bottom_cut = int(height * 0.90)
    cropped = screenshot.crop((left_margin, top_cut, left_margin + right_half_width, bottom_cut))

    # Convert to bytes
    from io import BytesIO
    img_buffer = BytesIO()
    cropped.save(img_buffer, format='PNG')
    return img_buffer.getvalue()

def spinMouse() -> None:
    """
    Spin the mouse.
    """
    for _ in range(3):
        pyautogui.move(10, 0)
        time.sleep(0.1)
        pyautogui.move(-10, 0)
        time.sleep(0.1)
        pyautogui.move(0, 10)
        time.sleep(0.1)
        pyautogui.move(0, -10)
        time.sleep(0.1)

if __name__ == "__main__":
    # Check for reset flag
    reset_flag = get_reset_flag()
    if reset_flag:
        CLI.print_warning("Reset flag detected: Button images will be re-captured when needed")
        # Clear existing button images for reset
        buttons_dir = os.path.join(os.path.dirname(__file__), "buttons")
        if os.path.exists(buttons_dir):
            shutil.rmtree(buttons_dir)
            CLI.print_info("Cleared existing button images for reset")

    # Main processing loop
    CLI.print_startup_banner()

    while True:
        time.sleep(0.1)

        success = False
        max_retries = 1  # number of retries after the first attempt
        for attempt in range(max_retries + 1):
            # On retries, zoom in slightly to help OCR/AI
            if attempt > 0:
                try:
                    if not upscaled: # upscale is not default because it might cut off the bottom of the question
                        CLI.print_info("Zooming in to help OCR/AI.")
                        pyautogui.keyDown('ctrl')
                        pyautogui.press('+')
                        try:
                            pyautogui.keyUp('ctrl')
                        except Exception:
                            pass
                        time.sleep(0.1)
                        upscaled = True
                except Exception:
                    pass

            image_bytes = get_page_screenshot()

            # Show AI processing with spinner per attempt
            with ProgressSpinner("Analyzing question with AI"):
                ans = get_answer_with_ai(image_bytes, should_scale_up=False, prior_failure_note=last_failure_reason)

            # Display AI results with visual flair
            CLI.print_separator()
            CLI.print_ai_result(ans.answerType, str(ans))
            CLI.print_separator()

            if ans.answerType == "singleAnswer" and ans.singleAnswer:
                CLI.print_action(f"Processing single answer: {ans.singleAnswer}")
                success = answer_text_question_and_continue(ans.singleAnswer, ans.howAnsweredQuestionShouldLook)
            elif ans.answerType == "putInOrder" and ans.orderedAnswers:
                CLI.print_action(f"Processing {len(ans.orderedAnswers)} ordered answers")
                success = click_answers_in_order(ans.orderedAnswers, ans.howAnsweredQuestionShouldLook)
            else:
                CLI.print_warning(f"Cannot answer question: {ans.cannotAnswerReason}")
                success = False

            if success:
                break

            # If failed and retries remain, try to reset and then re-attempt with a fresh AI call
            if attempt < max_retries:
                CLI.print_warning(f"Attempt {attempt + 1} failed - resetting question and retrying...")
                if not reset_question_with_back_forward():
                    CLI.print_error("Could not reset question - aborting retries")
                    break

        if not success:
            CLI.print_warning("Failed to process after retries - manual intervention required")
            spinMouse()
            input("press enter to continue...")
            time.sleep(1)