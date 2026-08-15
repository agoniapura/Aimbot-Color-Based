import ctypes
from collections import deque
from ctypes import wintypes
import sys
import time

import numpy as np

# ===== TARGET SETTINGS =====
# Defines the HSV color range that will be searched (target)
LOWER_HSV = np.array([58, 210, 80], dtype=np.uint8)
UPPER_HSV = np.array([63, 255, 255], dtype=np.uint8)

# ===== CAPTURE AND AIMING SETTINGS =====
CAPTURE_SIZE = (256, 256)          # Size of the captured area in the center of the screen
TARGET_HEIGHT = 0.5                 # Relative height of the aiming point in the target's bounding box (0.5 = half)
SPEED = 1.0                         # Mouse movement speed (multiplier)
Y_SPEED_MULTIPLIER = 1.0            # Additional multiplier for the Y axis
SMOOTHING = 1.0                     # Motion smoothing (0 = no smoothing, 1 = maximum)
DILATION_ITERATIONS = 5              # Mask dilation iterations to join nearby pixels
MAX_FPS = 60                         # Maximum frames per second limit

# ===== SHORTCUT KEYS =====
VK_LMENU = 0xA4   # Left ALT: activate/deactivate crosshair (while pressed)
VK_HOME = 0x24    # Home key: closes the script completely

# ===== WINDOWS CONSTANTS =====
BI_RGB = 0
DIB_RGB_COLORS = 0
MOUSEEVENTF_MOVE = 0x0001
SRCCOPY = 0x00CC0020

# ===== STRUCTURES FOR SCREEN CAPTURE (WIN32) =====
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]

class RGBQUAD(ctypes.Structure):
    _fields_ = [
        ("rgbBlue", wintypes.BYTE),
        ("rgbGreen", wintypes.BYTE),
        ("rgbRed", wintypes.BYTE),
        ("rgbReserved", wintypes.BYTE),
    ]

class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", RGBQUAD * 1),
    ]

class ScreenCapture:
    """
    Class responsible for capturing a region of the screen using GDI (Windows).
    """
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.user32 = ctypes.windll.user32
        self.gdi32 = ctypes.windll.gdi32

        # Configure the types of arguments and return functions (good practice)
        self.user32.GetDesktopWindow.restype = wintypes.HWND
        self.user32.GetDC.argtypes = [wintypes.HWND]
        self.user32.GetDC.restype = wintypes.HDC
        self.user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        self.user32.ReleaseDC.restype = ctypes.c_int
        self.gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
        self.gdi32.CreateCompatibleDC.restype = wintypes.HDC
        self.gdi32.DeleteDC.argtypes = [wintypes.HDC]
        self.gdi32.DeleteDC.restype = wintypes.BOOL
        self.gdi32.CreateDIBSection.argtypes = [
            wintypes.HDC,
            ctypes.POINTER(BITMAPINFO),
            wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p),
            wintypes.HANDLE,
            wintypes.DWORD,
        ]
        self.gdi32.CreateDIBSection.restype = wintypes.HBITMAP
        self.gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        self.gdi32.SelectObject.restype = wintypes.HGDIOBJ
        self.gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        self.gdi32.DeleteObject.restype = wintypes.BOOL
        self.gdi32.BitBlt.argtypes = [
            wintypes.HDC,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HDC,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.DWORD,
        ]
        self.gdi32.BitBlt.restype = wintypes.BOOL

        # Get the desktop context
        self.desktop_window = self.user32.GetDesktopWindow()
        self.screen_dc = self.user32.GetDC(self.desktop_window)
        if not self.screen_dc:
            raise OSError("Unable to get screen context (GetDC)")

        # Cria um contexto de dispositivo compatível em memória
        self.memory_dc = self.gdi32.CreateCompatibleDC(self.screen_dc)
        if not self.memory_dc:
            self.user32.ReleaseDC(self.desktop_window, self.screen_dc)
            raise OSError("Failed to create compatible memory context")

        # Prepare the bitmap information structure
        bitmap_info = BITMAPINFO()
        bitmap_info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bitmap_info.bmiHeader.biWidth = self.width
        bitmap_info.bmiHeader.biHeight = -self.height  # negative value = top-down image
        bitmap_info.bmiHeader.biPlanes = 1
        bitmap_info.bmiHeader.biBitCount = 32
        bitmap_info.bmiHeader.biCompression = BI_RGB

        # Create a DIB (Device Independent Bitmap) and get the pointer to the pixels
        pixel_pointer = ctypes.c_void_p()
        self.bitmap = self.gdi32.CreateDIBSection(
            self.memory_dc,
            ctypes.byref(bitmap_info),
            DIB_RGB_COLORS,
            ctypes.byref(pixel_pointer),
            None,
            0,
        )
        if not self.bitmap or not pixel_pointer.value:
            self.gdi32.DeleteDC(self.memory_dc)
            self.user32.ReleaseDC(self.desktop_window, self.screen_dc)
            raise OSError("Failed to create DIB section")

        # Select the bitmap in memory context and save the previous bitmap for restoration
        self.previous_bitmap = self.gdi32.SelectObject(self.memory_dc, self.bitmap)

        # Creates a NumPy array that points to the bitmap pixels
        buffer_type = ctypes.c_ubyte * (self.width * self.height * 4)
        self.buffer = np.ctypeslib.as_array(buffer_type.from_address(pixel_pointer.value))
        self.frame = self.buffer.reshape((self.height, self.width, 4))

    def grab(self, left, top):
        """
        Captures the region of the screen at coordinates (left, top) with the defined size.
        Returns a numpy array (height, width, 3) with the BGR channels.
        """
        success = self.gdi32.BitBlt(
            self.memory_dc,
            0,
            0,
            self.width,
            self.height,
            self.screen_dc,
            left,
            top,
            SRCCOPY,
        )
        if not success:
            raise OSError("BitBlt failed to copy the screen")
        # Returns only the first 3 channels (BGR) without the alpha channel
        return self.frame[:, :, :3].copy()

    def close(self):
        """Frees all allocated GDI resources."""
        if getattr(self, "memory_dc", None) and getattr(self, "previous_bitmap", None):
            self.gdi32.SelectObject(self.memory_dc, self.previous_bitmap)
        if getattr(self, "bitmap", None):
            self.gdi32.DeleteObject(self.bitmap)
            self.bitmap = None
        if getattr(self, "memory_dc", None):
            self.gdi32.DeleteDC(self.memory_dc)
            self.memory_dc = None
        if getattr(self, "screen_dc", None):
            self.user32.ReleaseDC(self.desktop_window, self.screen_dc)
            self.screen_dc = None

# ===== FUNCTIONS FOR IMAGE PROCESSING =====
def bgr_to_hsv(frame):
    """
    Converts a BGR frame (numpy array) to the HSV components.
    Returns three arrays: hue (hue), saturation (saturation), value (value).
    The implementation is manual to avoid dependency on OpenCV.
    """
    # Normalize to [0, 1]
    b = frame[:, :, 0].astype(np.float32) / 255.0
    g = frame[:, :, 1].astype(np.float32) / 255.0
    r = frame[:, :, 2].astype(np.float32) / 255.0

    cmax = np.maximum(r, np.maximum(g, b))
    cmin = np.minimum(r, np.minimum(g, b))
    delta = cmax - cmin

    hue = np.zeros_like(cmax)
    non_zero_delta = delta > 0

    # Calculation of the hue according to the HSV formula
    red_is_max = non_zero_delta & (cmax == r)
    green_is_max = non_zero_delta & (cmax == g)
    blue_is_max = non_zero_delta & (cmax == b)

    hue[red_is_max] = ((g[red_is_max] - b[red_is_max]) / delta[red_is_max]) % 6
    hue[green_is_max] = ((b[green_is_max] - r[green_is_max]) / delta[green_is_max]) + 2
    hue[blue_is_max] = ((r[blue_is_max] - g[blue_is_max]) / delta[blue_is_max]) + 4
    hue = (hue * 30).astype(np.uint8)  # Convert to 0-180 (OpenCV standard)

    # Saturation
    saturation = np.zeros_like(cmax)
    non_zero_value = cmax > 0
    saturation[non_zero_value] = delta[non_zero_value] / cmax[non_zero_value]
    saturation = (saturation * 255).astype(np.uint8)

    # Value (brightness)
    value = (cmax * 255).astype(np.uint8)

    return hue, saturation, value

def build_mask(frame):
    """
    Creates a boolean mask with the pixels that are within the defined HSV range.
    """
    hue, saturation, value = bgr_to_hsv(frame)
    return (
        (hue >= LOWER_HSV[0]) & (hue <= UPPER_HSV[0]) &
        (saturation >= LOWER_HSV[1]) & (saturation <= UPPER_HSV[1]) &
        (value >= LOWER_HSV[2]) & (value <= UPPER_HSV[2])
    )

def dilate(mask, iterations):
    """
    Applies dilation to a boolean mask (growth of the true pixels).
    It is a simple implementation without using external libraries.
    """
    dilated = mask
    height, width = dilated.shape

    for _ in range(iterations):
        expanded = dilated.copy()
        for offset_y in (-1, 0, 1):
            source_y_start = max(0, -offset_y)
            source_y_end = height - max(0, offset_y)
            dest_y_start = max(0, offset_y)
            dest_y_end = height - max(0, -offset_y)

            for offset_x in (-1, 0, 1):
                if offset_x == 0 and offset_y == 0:
                    continue
                source_x_start = max(0, -offset_x)
                source_x_end = width - max(0, offset_x)
                dest_x_start = max(0, offset_x)
                dest_x_end = width - max(0, -offset_x)

                # Propagate the true pixels to the neighbors
                expanded[dest_y_start:dest_y_end, dest_x_start:dest_x_end] |= dilated[
                    source_y_start:source_y_end,
                    source_x_start:source_x_end,
                ]
        dilated = expanded
    return dilated

def get_component_bounds(mask, seed_x, seed_y):
    """
    Finds the bounds (min_x, min_y, max_x, max_y) of the connected component
    containing the seed (seed_x, seed_y). The mask is modified during the search.
    Uses breadth-first search (BFS) with a deque.
    """
    height, width = mask.shape
    queue = deque([(seed_x, seed_y)])
    mask[seed_y, seed_x] = False  # Mark as visited

    min_x = max_x = seed_x
    min_y = max_y = seed_y

    while queue:
        x, y = queue.pop()
        # Update the bounds
        if x < min_x:
            min_x = x
        if x > max_x:
            max_x = x
        if y < min_y:
            min_y = y
        if y > max_y:
            max_y = y

        # Verify the 8 neighbors (including diagonals)
        start_y = max(0, y - 1)
        end_y = min(height, y + 2)
        start_x = max(0, x - 1)
        end_x = min(width, x + 2)

        for next_y in range(start_y, end_y):
            for next_x in range(start_x, end_x):
                if mask[next_y, next_x]:
                    mask[next_y, next_x] = False
                    queue.append((next_x, next_y))

    return min_x, min_y, max_x, max_y

# ===== MAIN AIMBOT CLASS =====
class SimpleAimbot:
    def __init__(self):
        self.user32 = ctypes.windll.user32
        self.capture_width, self.capture_height = CAPTURE_SIZE

        # Calculate the position of the capture (center of the screen)
        screen_width = self.user32.GetSystemMetrics(0)
        screen_height = self.user32.GetSystemMetrics(1)
        self.capture_left = screen_width // 2 - self.capture_width // 2
        self.capture_top = screen_height // 2 - self.capture_height // 2
        self.capture_center_x = self.capture_width // 2
        self.capture_center_y = self.capture_height // 2

        # Initialize the screen capture
        self.capture = ScreenCapture(self.capture_width, self.capture_height)

        # Variables for smoothing and movement accumulation
        self.previous_x = 0.0
        self.previous_y = 0.0
        self.remainder_x = 0.0
        self.remainder_y = 0.0

    def is_key_down(self, virtual_key):
        """Checks if a virtual key is pressed at the moment."""
        return bool(self.user32.GetAsyncKeyState(virtual_key) & 0x8000)

    def find_target(self, frame):
        """
        Process the frame and return the coordinates (x, y) of the center of the target
        relative to the center of the capture area, or None if not found.
        """
        mask = build_mask(frame)
        if not mask.any():
            return None

        # Dilate the mask to connect nearby pixels
        mask = dilate(mask, DILATION_ITERATIONS)
        ys, xs = np.nonzero(mask)
        if len(xs) == 0:
            return None

        # Find the pixel closest to the center of the capture
        distances = (xs - self.capture_center_x) ** 2 + (ys - self.capture_center_y) ** 2
        closest_index = int(np.argmin(distances))
        seed_x = int(xs[closest_index])
        seed_y = int(ys[closest_index])

        # Extract the connected component from the seed
        working_mask = mask.copy()
        min_x, min_y, max_x, max_y = get_component_bounds(working_mask, seed_x, seed_y)

        # Calculate the aim point (horizontal center, and proportional height)
        width = max_x - min_x + 1
        height = max_y - min_y + 1
        target_x = min_x + width // 2 - self.capture_center_x
        target_y = int(min_y + height * (1 - TARGET_HEIGHT)) - self.capture_center_y
        return target_x, target_y

    def get_move_amount(self, target):
        """
        Apply speed, smoothing, and accumulate fractional movements.
        Return the integer displacements to move the mouse.
        """
        target_x, target_y = target
        target_x *= SPEED
        target_y *= SPEED * Y_SPEED_MULTIPLIER

        # Exponential smoothing (low-pass filter)
        smoothed_x = self.previous_x * (1 - SMOOTHING) + target_x * SMOOTHING
        smoothed_y = self.previous_y * (1 - SMOOTHING) + target_y * SMOOTHING
        self.previous_x = smoothed_x
        self.previous_y = smoothed_y

        # Adds the remainder of previous movements
        smoothed_x += self.remainder_x
        smoothed_y += self.remainder_y

        move_x = int(smoothed_x)
        move_y = int(smoothed_y)
        self.remainder_x = smoothed_x - move_x
        self.remainder_y = smoothed_y - move_y
        return move_x, move_y

    def move_mouse(self, move_x, move_y):
        """Move the mouse relative to the current position."""
        if move_x == 0 and move_y == 0:
            return
        self.user32.mouse_event(MOUSEEVENTF_MOVE, move_x, move_y, 0, 0)

    def reset(self):
        """Reset the smoothing variables and remainder."""
        self.previous_x = 0.0
        self.previous_y = 0.0
        self.remainder_x = 0.0
        self.remainder_y = 0.0

    def run(self):
        """
        Main loop of the aimbot.
        Displays a single initial message with the hotkeys.
        """
        min_loop_time = 1 / MAX_FPS

        # Single message with status and hotkeys
        print(f"Aimbot running. Hotkeys: [ALT] activate aim, [HOME] exit.")

        try:
            while True:
                loop_start = time.perf_counter()

                # The HOME key terminates the script
                if self.is_key_down(VK_HOME):
                    print("The HOME key was pressed. Terminating...")
                    break

                # If ALT is pressed, find the target and move the mouse
                if self.is_key_down(VK_LMENU):
                    frame = self.capture.grab(self.capture_left, self.capture_top)
                    target = self.find_target(frame)
                    if target is not None:
                        move_x, move_y = self.get_move_amount(target)
                        self.move_mouse(move_x, move_y)
                    else:
                        self.reset()
                else:
                    self.reset()

                # FPS control
                elapsed = time.perf_counter() - loop_start
                if elapsed < min_loop_time:
                    time.sleep(min_loop_time - elapsed)

        finally:
            self.capture.close()

def main():
    # Verifies if it's running on Windows
    if sys.platform != "win32":
        raise SystemExit("This script only works on Windows.")

    aimbot = SimpleAimbot()
    aimbot.run()

if __name__ == "__main__":
    main()