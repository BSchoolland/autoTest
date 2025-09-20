import os
from typing import Literal, Optional, Tuple

from dotenv import load_dotenv
load_dotenv()

import pyautogui
from PIL import Image
import pytesseract
import time

# Optional: let users set a custom tesseract path via env var
_tess_cmd = os.environ.get("TESSERACT_CMD")
if _tess_cmd:
    pytesseract.pytesseract.tesseract_cmd = _tess_cmd

pyautogui.FAILSAFE = True


def _normalize_text(s: str, case_sensitive: bool) -> str:
    text = " ".join(s.split())
    return text if case_sensitive else text.lower()


def clickText(
    text: str,
    region: Optional[Tuple[int, int, int, int]] = None,
    case_sensitive: bool = False,
    bottom_fraction: float = 0.25,
) -> bool:
    """
    OCR the screen to find the lowest occurrence of `text` in the bottom region and click it.

    - text: phrase to search (e.g., "Hello world")
    - region: optional (left, top, width, height) to restrict the screenshot
    - case_sensitive: match case if True; default False
    - bottom_fraction: fraction of the screen height to consider as the bottom region (default 0.25)

    Returns True if clicked, else False.
    """
    screenshot = pyautogui.screenshot(region=region)
    gray = screenshot.convert("L")
    # Upscale to improve OCR accuracy (same as get_page_content)
    cw, ch = gray.size
    gray = gray.resize((cw * 2, ch * 2), resample=Image.LANCZOS)

    data = pytesseract.image_to_data(gray, output_type=pytesseract.Output.DICT)

    words = data.get("text", [])
    xs = data.get("left", [])
    ys = data.get("top", [])
    ws = data.get("width", [])
    hs = data.get("height", [])

    entries = []
    for i, w in enumerate(words):
        if not w or str(w).strip() == "":
            continue
        entries.append(
            {
                "text": str(w),
                "left": xs[i],
                "top": ys[i],
                "width": ws[i],
                "height": hs[i],
            }
        )

    if not entries:
        return False

    search_tokens = [t for t in _normalize_text(text, case_sensitive).split(" ") if t]
    if not search_tokens:
        return False

    norm_words = [_normalize_text(e["text"], case_sensitive) for e in entries]

    n = len(entries)
    m = len(search_tokens)
    candidates = []

    # Determine the bottom region threshold
    img_height = gray.height
    region_top = 0
    if region is not None:
        _, region_top, _, region_height = region
        img_height = region_height if region_height else gray.height
    bottom_start = int(img_height * (1 - bottom_fraction))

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

        # Only consider answers in the bottom region
        # If region is set, top/bottom are relative to region; otherwise, to full screen
        rel_bottom = bottom
        if region is not None:
            rel_bottom = bottom
        if rel_bottom >= bottom_start:
            candidates.append((bottom, left, top, right, bottom))

    if not candidates:
        return False

    # Pick the lowest candidate (greatest bottom value)
    best = max(candidates, key=lambda x: x[0])

    _, left, top, right, bottom = best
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
check_path = os.path.join(os.path.dirname(__file__), "buttons", "check.png")
continue_green_path = os.path.join(os.path.dirname(__file__), "buttons", "continue_green.png")
continue_path = os.path.join(os.path.dirname(__file__), "buttons", "continue.png")
blankA_path = os.path.join(os.path.dirname(__file__), "buttons", "blankA_normal.png")
blankB_path = os.path.join(os.path.dirname(__file__), "buttons", "blankB_normal.png")

def click_continue_while_exists(path: str) -> bool:
    """
    Click the continue button while it exists.
    """
    found = True
    is_at_least_one_continue_found = False
    while found:
        found = clickImage(path)
        if found:
            is_at_least_one_continue_found = True
        print("Clicked continue" if found else "No continue found")
    return is_at_least_one_continue_found

def answer_text_question_and_continue(answer: str) -> bool:
    """
    Answer the given text question and click the continue button.
    """
    ok = clickText(answer, bottom_fraction=0.25)
    print("Clicked answer" if ok else "Answer not found")
    ok = clickImage(check_path)
    print("Clicked check" if ok else "Check not found")
    ok = clickImage(continue_green_path)
    print("Clicked continue green" if ok else "Continue green not found")
    # regular continue may now appear
    ok2 = click_continue_while_exists(continue_path)
    print("Clicked continue" if ok2 else "Continue not found, no problem though!")
    return ok


import instructor
from pydantic import BaseModel


# Define what you want
class Answer(BaseModel):
    answerType: Literal['clickAnswerText', 'putInOrder', "cannotAnswer"]
    orderedAnswers: list[str] | None
    clickAnswerText: str | None
    cannotAnswerReason: str | None
    whyAnswerWasSelected: str | None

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
client = instructor.from_provider("ollama/devstral:latest")

def get_answer_with_ai(page_content: str) -> Answer:
    """
    Get the answer to the given question with AI.
    """
    print(f"Getting answer with AI for:")
    print(page_content)
    # Build examples string from the examples list
    examples_str = "\n\n".join([
        f"Question:\n{ex['question']}\nAnswer: {ex['answer']}" for ex in examples
    ])
    system_prompt = (
        "You are able to answer questions that either require clicking the correct answer.  If providing a single answer, include the exact text for the answer as it appears on the screen, using the clickAnswerText tupe with no added punctuation or text formatting.  If an answer is INCORRECT, do NOT include it in orderedAnswers.  If only a single answer is correct, use clickAnswerText, not putInOrder.  If the task is to put several correct answers in the right order, use the putInOrder type and include the exact text for each answer as it appears on the screen, with no added punctuation or text formatting.  Include a short explanation of why you selected the answer you did.\n\nExamples:\n" + examples_str
    )
    return client.chat.completions.create(
        response_model=Answer,
        messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": f"/nothink Answer the following question: ```{page_content}```"}],
    )

def click_answers_in_order(answers: list[str]) -> bool:
    """
    Click the answers in the order they are given.
    """
    for answer in answers:
        ok = clickText(answer, bottom_fraction=0.25)
        print("Clicked answer" if ok else "Answer not found")
    ok = clickImage(check_path)
    print("Clicked check" if ok else "Check not found")
    ok = clickImage(continue_green_path)
    print("Clicked continue green" if ok else "Continue green not found")
    # regular continue may now appear
    ok2 = click_continue_while_exists(continue_path)
    print("Clicked continue" if ok2 else "Continue not found, no problem though!")
    return ok
    

def get_page_content() -> str:
    """
    Get the content of the current page.
    """
    screenshot = pyautogui.screenshot()
    width, height = screenshot.size
    top_cut = int(height * 0.17)
    bottom_cut = int(height * 0.90)
    cropped = screenshot.crop((0, top_cut, width, bottom_cut))
    gray = cropped.convert("L")
    # Upscale to improve OCR accuracy (factor 2)
    cw, ch = gray.size
    gray = gray.resize((cw * 2, ch * 2), resample=Image.LANCZOS)

    # OCR with positions (in upscaled-cropped coordinates)
    data = pytesseract.image_to_data(gray, output_type=pytesseract.Output.DICT)

    words = data.get("text", [])
    lefts = data.get("left", [])
    tops = data.get("top", [])
    widths = data.get("width", [])
    heights = data.get("height", [])
    block_nums = data.get("block_num", [])
    par_nums = data.get("par_num", [])
    line_nums = data.get("line_num", [])

    # Group words by (block, paragraph, line)
    lines: dict[tuple[int, int, int], list[dict]] = {}
    for i, w in enumerate(words):
        if not w or str(w).strip() == "":
            continue
        key = (int(block_nums[i]), int(par_nums[i]), int(line_nums[i]))
        lines.setdefault(key, []).append(
            {
                "text": str(w),
                "left": int(lefts[i]),
                "top": int(tops[i]),
                "width": int(widths[i]),
                "height": int(heights[i]),
            }
        )

    # Sort words within each line by x position
    for key in lines:
        lines[key].sort(key=lambda e: e["left"]) 

    # Detect blanks within the same cropped screen region, then map to upscaled-cropped coords
    region = (0, top_cut, width, bottom_cut - top_cut)
    blank_rects_screen = []
    try:
        for box in pyautogui.locateAllOnScreen(blankA_path, region=region):
            blank_rects_screen.append(box)
    except Exception:
        pass
    try:
        for box in pyautogui.locateAllOnScreen(blankB_path, region=region):
            blank_rects_screen.append(box)
    except Exception:
        pass

    # Map screen -> cropped -> upscaled coords
    blank_rects_upscaled = []
    for box in blank_rects_screen:
        # PyAutoGUI Box has left, top, width, height
        b_left = int(box.left)
        b_top = int(box.top)
        b_w = int(box.width)
        b_h = int(box.height)
        # relative to cropped
        rel_left = b_left  # since cropped x starts at 0
        rel_top = b_top - top_cut
        if rel_top < 0 or rel_top > (bottom_cut - top_cut):
            continue
        # upscale by factor 2
        up_left = rel_left * 2
        up_top = rel_top * 2
        up_w = b_w * 2
        up_h = b_h * 2
        blank_rects_upscaled.append((up_left, up_top, up_w, up_h))

    # For each blank, insert a __blank__ token before the nearest word on the same line (by y proximity; to the right of the blank)
    insertions: dict[tuple[int, int, int], list[tuple[int, str]]] = {}
    # Precompute line vertical spans
    line_spans: dict[tuple[int, int, int], tuple[int, int]] = {}
    for key, wlist in lines.items():
        if not wlist:
            continue
        top_min = min(w["top"] for w in wlist)
        bottom_max = max(w["top"] + w["height"] for w in wlist)
        line_spans[key] = (top_min, bottom_max)

    for (bx, by, bw, bh) in blank_rects_upscaled:
        b_center_y = by + bh // 2
        b_right = bx + bw
        # pick best line by vertical proximity where it intersects
        best_key = None
        best_dist = None
        for key, (ltop, lbot) in line_spans.items():
            if b_center_y < ltop - bh // 2 or b_center_y > lbot + bh // 2:
                # outside a reasonable band; still compute distance
                dist = 0
                if b_center_y < ltop:
                    dist = ltop - b_center_y
                elif b_center_y > lbot:
                    dist = b_center_y - lbot
            else:
                dist = 0
            if best_dist is None or dist < best_dist:
                best_dist = dist
                best_key = key
        if best_key is None:
            continue
        wlist = lines.get(best_key, [])
        if not wlist:
            continue
        # find first word whose center is to the right of the blank's right edge; else append at end
        insert_idx = len(wlist)
        best_dx = None
        for idx, w in enumerate(wlist):
            w_center_x = w["left"] + w["width"] // 2
            if w_center_x >= b_right:
                dx = w_center_x - b_right
                if best_dx is None or dx < best_dx:
                    best_dx = dx
                    insert_idx = idx
        insertions.setdefault(best_key, []).append((insert_idx, "__blank__"))

    # Build final text with insertions
    lines_text: list[str] = []
    # maintain original ordering of lines by their top position
    ordered_line_keys = sorted(lines.keys(), key=lambda k: (line_spans.get(k, (0, 0))[0], k))
    for key in ordered_line_keys:
        wlist = lines[key]
        ins = sorted(insertions.get(key, []), key=lambda t: t[0])
        out_tokens: list[str] = []
        wi = 0
        ii = 0
        while wi <= len(wlist):
            while ii < len(ins) and ins[ii][0] == wi:
                out_tokens.append(ins[ii][1])
                ii += 1
            if wi == len(wlist):
                break
            out_tokens.append(wlist[wi]["text"])
            wi += 1
        lines_text.append(" ".join(out_tokens))

    return "\n".join(lines_text).strip()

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
    # POC: read page, ask AI for answer, and act on it
    time.sleep(3)
    while True:
        time.sleep(0.1)
        page = get_page_content()
        # replace any ‘a with __blank__
        page = page.replace("‘a", "")
        ans = get_answer_with_ai(page)
        print(ans.whyAnswerWasSelected)
        print(ans.answerType)
        if ans.answerType == "clickAnswerText" and ans.clickAnswerText:
            print(f"Clicking answer: {ans.clickAnswerText}")
            if not answer_text_question_and_continue(ans.clickAnswerText):
                spinMouse()
                input("press enter to continue...")
                time.sleep(1)
        elif ans.answerType == "putInOrder" and ans.orderedAnswers:
            # click the answers in the order they are given
            print(f"Clicking answers in order: {ans.orderedAnswers}")
            if not click_answers_in_order(ans.orderedAnswers):
                spinMouse()
                input("press enter to continue...")
                time.sleep(1)
        else:
            print("cannotAnswer:", ans.cannotAnswerReason)