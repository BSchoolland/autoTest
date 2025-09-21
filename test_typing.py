import pyautogui
import time

print("Testing pyautogui typing of angle brackets...")
print("About to type '<>' in 3 seconds. Make sure you're in a text field.")

time.sleep(3)

# Type the angle brackets
pyautogui.write('<>')
print("Typed '<>'")

# Give some time to see the result
time.sleep(2)

print("Test complete. Check what was actually typed in your text field.")
