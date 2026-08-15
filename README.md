
---

# SimpleAimbot — Color-Based Aimbot (HSV) in Python

Computer vision-based aimbot for educational purposes.

Implements screen capture via GDI, color segmentation (HSV), and smooth mouse movement.

---

## About the Project

SimpleAimbot demonstrates how to create a target detection system using only Python and direct calls to the Windows API, without external dependencies like OpenCV. The code is modular, thoroughly commented, and designed to be easily understood by anyone learning screen capture, image processing, and automation concepts.

> [!WARNING]
> **Legal Disclaimer**
> This project is strictly educational. Its goal is to teach screen capture, image processing, and automation techniques in Python.
> **Do not use this software in online games or any environment where doing so would violate terms of service.** The author is not responsible for any misuse, bans, or damage caused by this software.

---

## How It Works

The main loop runs with FPS control. In each iteration, it:

* Captures a central region of the screen using GDI (`BitBlt`).
* Converts the image from BGR to HSV through a manual implementation.
* Generates a binary mask based on a predefined color range.
* Applies dilation to connect neighboring pixels.
* Identifies the connected component closest to the center.
* Calculates the aiming point within the bounding box.
* Smooths out movement using an exponential filter and accumulates subpixels.
* Moves the mouse via `mouse_event`.

Aiming is only activated while holding down the `ALT` key. Releasing the key resets the smoothing variables.

---

## Settings

All adjustable constants are located at the beginning of the `tutorial_colorbot.py` file.

| Parameter | Description |
| --- | --- |
| `LOWER_HSV` / `UPPER_HSV` | Target color range (H, S, V). |
| `CAPTURE_SIZE` | Dimensions of the capture area (width, height). |
| `TARGET_HEIGHT` | Relative height of the aiming point (0.0 = top, 0.5 = middle, 1.0 = bottom). |
| `SPEED` | Mouse speed multiplier. |
| `Y_SPEED_MULTIPLIER` | Additional speed multiplier for the Y-axis. |
| `SMOOTHING` | Smoothing factor (0 = no smoothing, 1 = maximum damping). |
| `DILATION_ITERATIONS` | Mask dilation iterations. |
| `MAX_FPS` | Frames per second limit. |

To calibrate the target color, use an image editor (GIMP, Photoshop) to retrieve the HSV values of a pixel from the desired object. Account for lighting variations when defining the lower and upper bounds.

---

> [!IMPORTANT]
> **GNU General Public License v3.0**
> This is free software: you can modify and redistribute it under the terms of the GNU GPL v3. This means you cannot sell this app.
> **By using this code, you agree that:**
> * Any distribution must maintain the same license.
> * Source code must be made available.
> * No warranty: the software is provided "as is".
> 
> 
> See the [LICENSE](https://www.google.com/search?q=LICENSE) file for more details.