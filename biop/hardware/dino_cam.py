"""
Portions of this file are adapted from Dino-Lite's example code,
licensed under the MIT License.

The original license text is included in THIRD_PARTY_LICENSES/DinoLite_MIT.txt.
"""

import logging
import time
import cv2

import numpy as np

from pathlib import Path
from DNX64 import DNX64

from biop.configs.local.general import DNX64_DLL


# Image size
CAMERA_WIDTH, CAMERA_HEIGHT, CAMERA_FPS = 1280, 960, 30

DEVICE_INDEX = 0
# Camera index, please change it if you have more than one camera,
# i.e. webcam, connected to your PC until CAM_INDEX is been set to first Dino-Lite product.
CAM_INDEX = 0
# Buffer time for Dino-Lite to return value
QUERY_TIME = 0.05
# Buffer time to allow Dino-Lite to process command
COMMAND_TIME = 0.25


class DinoError(IOError):
    """Dino-Lite camera access error."""

    pass


class DinoCam:
    """Run and access Dino-Lite AF4935ZTE camera.

    Implementation informed by Dino-Lite's API example:
    https://github.com/dino-lite/DNX64-Python-API/blob/main/examples/usb_streamer.py
    """

    def __init__(self):
        """Open connection and configure camera."""
        # Initialize microscope
        self.microscope = DNX64(DNX64_DLL)
        self.microscope.SetVideoDeviceIndex(DEVICE_INDEX)

        # Initialize camera
        self.cam = self.open()
        if not self.cam.isOpened():
            raise DinoError("Error opening the Dino-Lite camera.")

        # Use autoexposure and LED off by default
        self.microscope.SetAutoExposure(DEVICE_INDEX, 1)
        self.set_leds(False)

    def close(self):
        """Release hardware."""
        self.cam.release()

    def open(self) -> cv2.VideoCapture:
        """Setup OpenCV camera parameters and return the camera object.

        Change CAM_INDEX to Dino-Lite camera index, which is based on the order of the camera connected to your PC.
        Read the full doc of `cv2.VideoCapture()` at
        https://docs.opencv.org/4.5.2/d8/dfe/classcv_1_1VideoCapture.html#aabce0d83aa0da9af802455e8cf5fd181 &
        https://docs.opencv.org/3.4/dd/d43/tutorial_py_video_display.html
        """
        cam = cv2.VideoCapture(CAM_INDEX, cv2.CAP_DSHOW)
        cam.set(cv2.CAP_PROP_FPS, CAMERA_FPS)
        cam.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter.fourcc("m", "j", "p", "g"))
        cam.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter.fourcc("M", "J", "P", "G"))
        cam.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
        cam.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
        cam.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # If buffer is too large, image is delayed

        return cam

    def resize_frame(
        self,
        frame: np.ndarray[tuple[int, int, int], np.dtype[np.uint8]],
        window_width: int,
        window_height: int,
    ) -> np.ndarray[tuple[int, int, int], np.dtype[np.uint8]]:
        """Resize frame to fit window.

        Args:
            frame:         Unresized image
            window_width,
            window_height: Dimensions to resize image to
        """
        return cv2.resize(frame, (window_width, window_height))

    def set_leds(self, state: bool):
        """Set LEDs on/off.

        Args:
            state: If True, turn on all LEDs
                   If False, turn off all LEDs
        """
        self.microscope.SetLEDState(DEVICE_INDEX, int(state))

    def snap(self, pth: Path | str, suffix: str = "", preview: bool = False):
        """Capture an image and save it in the current working directory.

        Args:
            pth:     Folder to save image to
            suffix:  String to append to image filename
            preview: If True, pops up a preview window after capturing image
        """
        for i in range(3):
            ret, frame = self.cam.read()
        if ret:
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = f"{timestamp}_{suffix}.png"
            filepath = Path(pth) / filename
            cv2.imwrite(filepath, frame)
            logging.info(f"Saved Dino-Lite image to {filepath}")

            if preview:
                cv2.imshow(f"Snap!", frame)
        else:
            raise DinoError("Dino-Lite frame read failed")


if __name__ == "__main__":

    class KEYS:
        LED_ON = ord("1")
        LED_OFF = ord("2")
        QUIT = ord("q")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")

    dino = DinoCam()

    while True:
        ret, frame = dino.cam.read()
        if ret:
            resized_frame = dino.resize_frame(frame, 600, 500)
            cv2.imshow("Dino-Lite Camera", resized_frame)

        match cv2.waitKey(1):
            case KEYS.LED_ON:
                dino.set_leds(True)
            case KEYS.LED_OFF:
                dino.set_leds(False)
            case KEYS.QUIT:
                break

    dino.snap("plates", suffix="DEMO")

    dino.close()
    cv2.destroyAllWindows()
