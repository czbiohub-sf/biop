import json
import logging
import traceback

import numpy as np

from typing import List
from pathlib import Path

from biop.hardware.zaber_controller import ZaberCon
from biop.hardware.plates.plate import Plate, PlateContent
from biop.gui.messenger import Popup

from PyQt5.QtCore import QObject, pyqtSignal


class PrintNav(QObject):
    """Navigation tools for interacting with Zaber X-MCC3-LX15B 3-axis controller.

    Saves coordinates such as ink/print height and calibrates well plates, etc.

    This class also owns, initializes, and closes the Zaber controller so ZaberCon
    doesn't need to be instantiated separately.
    """

    # PyQt signals mirror hardware activity in GUI
    ink_height = pyqtSignal(float)
    print_height = pyqtSignal(float)

    def __init__(
        self,
        zc: ZaberCon,
        inkplate_config: str,
        printplate_config: str,
        config_name: str = "navigator.json",
    ):
        """Setup hardware and configs."""
        super().__init__()

        # Load .json config
        self.config_name = config_name
        self.reload_config()

        self.zc = zc
        # Disable manual control by default when print navigator is in use
        self.zc.set_manual_drive(False)

        self.inkplate = Plate(inkplate_config, PlateContent.INK)
        self.printplate = Plate(printplate_config, PlateContent.PRINT)

    def _get_config_path(self, config_name: str) -> Path:
        """Get path to local config file."""
        file = Path(__file__).parent.parent / "configs" / "local" / config_name
        if file.exists():
            return file

        raise (
            FileNotFoundError(
                f"Missing local (untracked in Git) {config_name} config file in {file.parent}. "
                "Copy default version (tracked in Git) from configs\\default\\"
            )
        )

    def to_home_height(
        self,
        speed: float | None = None,
        wait: bool = False,
    ):
        """Move Z-axis ('h') only to home height.

        Home height is set in local config file.

        Args:
            speed:       Stage speed in microns/sec
                         If None, defaults to max speed defined in config file
            wait:        If True, return only when motion is complete
        """
        self.zc.move_arm("h", speed=speed, wait=wait)

    def to_print_height(
        self,
        offset: float = 0.0,
        speed: float | None = None,
        wait: bool = False,
    ):
        """Move Z-axis ('h') only to print height.

        Print height is set in GUI (calls set_print_height()) and persists across runs.

        Args:
            offset:      Offset distance from print height in microns
            speed:       Stage speed in microns/sec
                         If None, defaults to max speed defined in config file
            wait:        If True, return only when motion is complete
        """
        self.zc.move_arm(
            "h",
            self.config["heights"]["printplate"] + offset,
            speed=speed,
            wait=wait,
        )

    def to_ink_height(
        self,
        offset: float = 0.0,
        speed: float | None = None,
        wait: bool = False,
    ):
        """Move Z-axis ('h') only to ink height.

        Ink height is set in GUI (calls set_ink_height()) and persists across runs.

        Args:
            offset:      Offset distance from ink height in microns
            speed:       Stage speed in microns/sec
                         If None, defaults to max speed defined in config file
            wait:        If True, return only when motion is complete
        """
        self.zc.move_arm(
            "h",
            self.config["heights"]["inkplate"] + offset,
            speed=speed,
            wait=wait,
        )

    def set_print_height(self):
        """Set print height at current Z-axis ('h') position.

        Overwrites previously saved print height."""
        box = Popup(
            "Set print height",
            "Are you sure you want to overwrite the previously saved print height?",
            yn=True,
        )
        res = box.exec()

        if res == Popup.Yes:
            pos = self.zc.get_pos("h")
            self.config["heights"]["printplate"] = pos
            logging.debug("Updated printplate height")

            self.print_height.emit(pos)

            self.save_config()
            box = Popup(
                "Set print height",
                f"Saved print height as {pos:.2f} um.",
            )
            _ = box.exec()

    def set_ink_height(self):
        """Set ink height at current Z-axis ('h') position.

        Overwrites previously saved ink height."""
        box = Popup(
            "Set ink height",
            "Are you sure you want to overwrite the previously saved ink height?",
            yn=True,
        )
        res = box.exec()
        if res == Popup.Yes:
            pos = self.zc.get_pos("h")
            self.config["heights"]["inkplate"] = pos
            logging.debug("Updated inkplate height")
            self.save_config()

            self.ink_height.emit(pos)

            box = Popup(
                "Set ink height",
                f"Saved ink height as {pos:.2f} um.",
            )
            _ = box.exec()

    def to_home(self):
        """Move all available axes (typically 'x', 'y', 'h') to home."""
        self.zc.home_all()

    def to_print_well(
        self,
        well_id: str,
        speed: float | None = None,
        wait: bool = False,
    ):
        """Move to given well in print plate.

        Args:
            well_id:     Name of well to navigate to
                         TEMP: Requires zero padding, eg.
                            'A1':   Invalid
                            'A01':  Valid
            speed:       Stage speed in microns/sec
                         If None, defaults to max speed defined in config file
            wait:        If True, return only when motion is complete
        """
        pos = self.printplate.get_well_pos(well_id)
        self.zc.move_arm("x", pos[0], speed=speed, wait=wait)
        self.zc.move_arm("y", pos[1], speed=speed, wait=wait)

    def to_ink_well(
        self,
        well_id: str,
        speed: float | None = None,
        wait: bool = False,
    ):
        """Move to given well in ink plate.

        Args:
            well_id:     Name of well to navigate to
                         TEMP: Requires zero padding, eg.
                            'A1':   Invalid
                            'A01':  Valid
            speed:       Stage speed in microns/sec
                         If None, defaults to max speed defined in config file
            wait:        If True, return only when motion is complete
        """
        pos = self.inkplate.get_well_pos(well_id)
        self.zc.move_arm("x", pos[0], speed=speed, wait=wait)
        self.zc.move_arm("y", pos[1], speed=speed, wait=wait)

    def calibrate_plate(self, plate: str):
        """Run plate calibration.

        Args:
            plate: Name of plate to calibrate
                   Valid names: 'inkplate'
                                'printplate'
        """

        def reset_hw(self, manual_drive_cache: bool, abort: bool = False):
            """Restore cached settings and home stages after calibration.

            Args:
                manual_drive_cache: True if manual drive was enabled at calibration start
                                    False if manual drive was disabled at calibration start
                abort:              True if calibration was not completed, in which case pop up a warning
            """
            self.zc.set_manual_drive(manual_drive_cache)
            self.to_home_height()

            if abort:
                box = Popup(
                    "Calibration aborted",
                    f"{plate.capitalize()} calibration aborted.",
                    err=False,
                )
                _ = box.exec()

        valid_plates = ["inkplate", "printplate"]
        if plate not in valid_plates:
            raise ValueError(f"Please provide a plate name in {valid_plates}")

        # Prepare for calibration
        self.to_home_height(wait=True)
        manual_drive_cache = self.zc.check_manual_drive()
        self.zc.set_manual_drive(True)

        # Get TL corner
        box = Popup(
            f"Calibrate {plate}",
            "Center FOV over top left well or click 'No' to exit calibration now. \n\nNOTE: Manual stage control is temporarily enabled. Drive carefully!",
            yn=True,
        )
        res = box.exec()
        if res == Popup.No:
            # Exit calibration early
            reset_hw(self, manual_drive_cache, abort=True)
            return

        TL = np.array([self.zc.get_pos("x"), self.zc.get_pos("y")])

        # Move to estimated BR corner
        BR_est = getattr(self, plate).get_furthest_pos()

        self.to_home_height(wait=True)
        self.zc.move_arm("x", BR_est[0], is_relative=True, wait=False)
        self.zc.move_arm("y", BR_est[1], is_relative=True, wait=False)

        # Get BR corner
        box = Popup(
            f"Calibrate {plate}",
            "Center over over bottom right well or click 'No' to exit calibration now.\n\nNOTE: Manual stage control is temporarily enabled. Drive carefully!",
            yn=True,
        )
        res = box.exec()
        if res == Popup.No:
            # Exit calibration early
            reset_hw(self, manual_drive_cache, abort=True)
            return

        BR = np.array([self.zc.get_pos("x"), self.zc.get_pos("y")])

        # Compute calibration
        reset_hw(self, manual_drive_cache)
        logging.info(f"Calibrating using positions TL={TL}, BR={BR}")

        try:
            getattr(self, plate).calibrate(TL=TL, BR=BR)
            box = Popup(
                "Calibration complete",
                f"{plate.capitalize()} calibration complete.",
                err=False,
            )
            _ = box.exec()
        except Exception as e:
            box = Popup(
                "Calibration failed",
                traceback.format_exc(),
                err=True,
            )
            _ = box.exec()

    def save_config(self):
        """Save height settings to config file so it persists between runs."""
        with open(self._get_config_path(self.config_name), "w") as f:
            json.dump(self.config, f, indent=4)
        logging.info(f"Updated {self.config_name} config file")

    def reload_config(self):
        """Load height settings from config file."""
        with open(self._get_config_path(self.config_name), "r") as f:
            self.config = json.load(f)
        logging.info(f"Reloaded {self.config_name} config file")

        self.ink_height.emit(self.config["heights"]["inkplate"])
        self.print_height.emit(self.config["heights"]["printplate"])

    def reload_inkplate(self, inkplate_config: str):
        """Load inkplate settings from config file.

        Args:
            inkplate_config: Name of plate config to use, as defined by 'name' entry
                             in .json under biop/plates/templates/
                             Eg. '24-well' as defined in 24well.json
        """
        self.inkplate = Plate(inkplate_config, PlateContent.INK)

    def reload_printplate(self, printplate_config: str):
        """Load printplate settings from config file.

        Args:
            printplate_config: Name of plate config to use, as defined by 'name' entry
                               in .json under biop/plates/templates/
                               Eg. '24-well' as defined in 24well.json
        """
        self.printplate = Plate(printplate_config, PlateContent.PRINT)

    def close(self):
        """Close connection to Zaber controller.

        Note manual control is automatically re-enabled on Zaber connection close.
        """
        self.zc.home_all()
        # Disconnect from Zaber controller and re-enable manual control
        self.zc.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG, format="%(levelname)s - %(message)s")

    zc = ZaberCon()
    nav = PrintNav(zc)
    nav.to_ink_well("A01")
