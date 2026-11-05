import json
import logging

from typing import Optional, List
from pathlib import Path

from zaber_motion import Units
from zaber_motion.ascii import Connection
from zaber_motion.exceptions.connection_failed_exception import (
    ConnectionFailedException,
)
from zaber_motion.exceptions.movement_failed_exception import MovementFailedException
from zaber_motion.exceptions.bad_data_exception import BadDataException

from PyQt5.QtCore import pyqtSignal, QObject


class ZaberCon(QObject):
    """Driver for Zaber X-MCC3-LX15B 3-axis controller.

    Compatible with Z-stage alone too, but some functionality may not work.

    Configure hardware metadata in biop/configs/local/zaber.json. If only a single-axis
    Z-stage is in use instead of the 3-axis controller, configure the stage as axis 'h'
    and delete all other axes in zaber.json.

    In this case the code will run with still run with the single-axis stage, but some
    functionality may be unavailable.
    """

    # PyQt signals mirror hardware activity in GUI
    error = pyqtSignal(str)
    manual = pyqtSignal(bool)

    update_h = pyqtSignal(float)
    update_x = pyqtSignal(float)
    update_y = pyqtSignal(float)

    # NOTE: X/Y pyqtSignal have no slot as there's no X/Y pos readout in current GUI
    # Keep all pyqtSignals anyways so X/Y readout can be easily added if desired
    update = {
        "h": update_h,
        "x": update_x,
        "y": update_y,
    }

    def __init__(self):
        """Open connection to and configure Zaber device."""
        super().__init__()

        # Load .json config
        with open(self.get_config_path(), "r") as f:
            zc_cfg = json.load(f)
        self.config = zc_cfg["zaber_config"]

        self.axes_ids = [
            key for key in self.config["axis"].keys() if key != "_description"
        ]
        # Order 'h' axis first so it always homes height first
        if "h" in self.axes_ids:
            self.axes_ids.remove("h")
            self.axes_ids.insert(0, "h")

        self.zaber = None
        self.manual_drive = None
        self.stage_alias = {}

        self._connect()
        self.set_manual_drive(False)

    def get_config_path(self):
        """Get path to local config file."""
        file = Path(__file__).parent.parent / "configs" / "local" / "zaber.json"
        if file.exists():
            return file

        raise (
            FileNotFoundError(
                f"Missing local (untracked in Git) zaber.json config file in {file.parent}. "
                "Copy default version (tracked in Git) from configs\\default\\"
            )
        )

    def _connect(self):
        try:
            logging.info("Establishing connection with Zaber device")
            self.zaber = Connection.open_serial_port(self.config["port"])
            logging.info("Zaber device successfully connected")

            self.controller = self.zaber.detect_devices()[0]
            # Set the names and velocities for each axis
            self._set_axis()

            self.home_all()

        except ConnectionFailedException:
            logging.critical("Could not make connection to zaber stage")
            raise

    def _set_axis(self):
        """Assign axes in config file (typically 'x', 'y', 'h') to dictionary alias."""
        for alias in self.axes_ids:
            try:
                stage = self.controller.get_axis(int(self.config["axis"][alias]))
            except ValueError:
                # Ignore _description entry in .json
                break
            name = stage.identity.peripheral_name

            self.stage_alias[alias] = stage
            self.stage_alias[alias].settings.set(
                "maxspeed",
                self.config["max_speed"][alias],
                Units.VELOCITY_MICROMETRES_PER_SECOND,
            )

            logging.info(f"Set stage {name} as {alias} axis")

        logging.info("Done setting all axes")

    def home_all(self, zero=False, wait=False):
        """Home all axes.

        Args:
            zero: If True, move to actual home at pos 0.0 (instead of defined home in config file)
            wait: If True, return only when motion is complete
        """
        dist = 0.0 if zero else None

        # Home tip before all else to prevent crashes
        if "h" in self.axes_ids:
            self.move_arm("h", wait=True)  # assumes 'h' axis always exists

        for axis in self.axes_ids:
            if axis != "h":
                # 'h' arm already homed
                self.move_arm(axis, dist=dist, wait=wait)

    def move_arm(
        self,
        arm: str,
        dist: Optional[float] = None,
        is_relative: bool = False,
        speed: Optional[int] = None,
        wait: bool = True,
    ):
        """Move an axis by a fixed amount.

        Args:
            arm:            Axis to move, can be any in config file (typically 'x', 'y', 'h')
            dist:           Absolute position or relative distance to move, depending on is_relative arg
                            If None, moves to home
            is_relative:    If True, relative motion
                            If False, moves to absolute position dist
            speed:          Stage speed in microns/sec
                            If None, defaults to max speed defined in config file
            wait:           If True, return only when motion is complete
        """
        device_arm = self.stage_alias[arm]
        name = device_arm.identity.peripheral_name

        if speed is None:
            speed = self.config["max_speed"][arm]
        if speed > self.config["max_speed"][arm]:
            logging.warning(
                f"Capping '{arm}' speed at {self.config['max_speed'][arm]:.2f} um/s (requested speed = {speed:.2f} um/s) "
            )
            speed = self.config["max_speed"][arm]

        try:
            if dist is None:
                logging.debug(f"Homing '{arm}' arm ({name})")
                pos = self.config["home"][arm]
                device_arm.move_absolute(
                    pos,
                    Units.LENGTH_MICROMETRES,
                    velocity=speed,
                    velocity_unit=Units.VELOCITY_MICROMETRES_PER_SECOND,
                    wait_until_idle=wait,
                )
                self.get_signal(arm).emit(pos)
            elif is_relative:
                logging.debug(f"Moving '{arm}' arm ({name}) by {dist} um (rel)")
                pos = self.get_pos(arm) + dist
                device_arm.move_relative(
                    dist,
                    Units.LENGTH_MICROMETRES,
                    velocity=speed,
                    velocity_unit=Units.VELOCITY_MICROMETRES_PER_SECOND,
                    wait_until_idle=wait,
                )
                self.get_signal(arm).emit(pos)
            else:
                logging.debug(f"Moving '{arm}' arm ({name}) to {dist} um (abs)")
                pos = dist
                device_arm.move_absolute(
                    dist,
                    Units.LENGTH_MICROMETRES,
                    velocity=speed,
                    velocity_unit=Units.VELOCITY_MICROMETRES_PER_SECOND,
                    wait_until_idle=wait,
                )
                self.get_signal(arm).emit(pos)

        except BadDataException:
            msg = f"Invalid '{arm}' arm position or speed requested ({pos:.2f} um at {speed:.2f} um/s)"
            logging.warning(msg)
            self.error.emit(msg)
        except MovementFailedException:
            msg = f"Failed to complete move '{arm}' arm ({pos:.2f} um at {speed:.2f} um/s)"
            logging.error(msg)
            self.error.emit(msg)
        except ConnectionFailedException:
            msg = "Zaber connection failed"
            logging.error(msg)
            self.error.emit(msg)

    def get_pos(self, arm: str) -> float:
        """Get axis current position.

        Args:
            arm: Axis to query, can be any in config file (typically 'x', 'y', 'h')
        """
        device_arm = self.stage_alias[arm]
        name = device_arm.identity.peripheral_name

        try:
            curr_pos = device_arm.get_position(unit=Units.LENGTH_MICROMETRES)
            self.get_signal(arm).emit(curr_pos)
            return curr_pos
        except ConnectionFailedException:
            logging.critical("Zaber connection failed")

    def set_manual_drive(self, enabled: bool):
        """Enable/disable manual drive via hardware knobs."""
        for ax in self.stage_alias.values():
            ax.settings.set("knob.enable", enabled)
        logging.info(
            ("Enabled" if enabled else "Disabled") + " manual drive on all axes"
        )

        self.manual_drive = enabled
        self.manual.emit(enabled)

    def check_manual_drive(self):
        """Check status of manual drive."""
        return self.manual_drive

    def get_signal(self, arm: str) -> pyqtSignal:
        """Helper func to get pyqtSignal for a given axis.

        Args:
            arm: Axis to get signal for, must be one of 'x', 'y', 'h' (regardless of config file)
        """
        return getattr(self, f"update_{arm}")

    def close(self):
        """Closes the connection."""
        # Re-enable manual control
        self.set_manual_drive(True)

        self.zaber.close()
        logging.info("Closed Zaber device connection")


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG, format="%(levelname)s - %(message)s")

    zc = ZaberCon()
    print("Zaber connected successfully.")

    zc.close()
    print("Zaber connection closed.")
