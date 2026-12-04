"""
Portions of this file uses code which inherits methods from Mad City Labs (MCL)
DLL Madlib, licensed under the LGPL 2.1 License.

The original license text is included in THIRD_PARTY_LICENSES/MCL_LGPL-2.1.txt.
"""

import numpy as np

import os
import logging
import traceback

from PyQt5.QtCore import pyqtSignal, pyqtSlot, QObject
from time import perf_counter, sleep
from pathlib import Path

from biop.configs.local.general import MCL_DLL
from biop.hardware.mcl_nanodrive import (
    NanodriveFix,
    MCL_ND_Exceptions,
    MCL_In_Use_Exception,
)


MAX_WAVEFORM_DATAPOINTS = 10000  # for 16-bit system

MIN_WAVEFORM_READ_TIME_MS = 1.0 / 30.0  # ms
MAX_WAVEFORM_READ_TIME_MS = 5  # ms
DEFAULT_WAVEFORM_READ_TIME_MS = MIN_WAVEFORM_READ_TIME_MS  # ms

MILLISEC2SEC = 1 / 1000.0  # ms / s

PZ_AXIS = 3

VALIDATION_THRESHOLD = 0.2  # um


class MCLPiezo(QObject):
    """Wraps Nanodrive(Fix) class to define BiOP-related piezo actions."""

    # PyQt signals mirror hardware activity in GUI
    update_pos = pyqtSignal(float)
    update_velocity = pyqtSignal(float)
    error = pyqtSignal(str)

    @staticmethod
    def check_if_in_use(e: Exception):
        """Check if Exception is an instance of MCL_ND_Exceptions with err code -5.

        Err code -5 is MCL Usage Error, meaning piezo is still executing a previous
        motion command.

        Args:
            e: Input Exception to be checked
        """
        return isinstance(e, MCL_ND_Exceptions) and str(e)[-2:] == "-5"

    def __init__(self):
        """Open connection to piezo and set initial velocity."""
        super().__init__()

        # Ensure cdll can find Madlib DLL to import Nanodrive from
        os.add_dll_directory(Path(MCL_DLL).parent)

        self.driver = NanodriveFix()

        self.handle = self.driver.init_handle()
        self.um_per_s = 0.0

    def close(self):
        """Release hardware."""
        self.set_velocity(0)
        self.to_pos(0, wait=True)
        self.driver.release_all_handles()

    def set_velocity(self, um_per_s: float):
        """Set and save velocity.

        Args:
            um_per_s: Velocity to be set, in microns/s
                      NOTE: Velocity of 0.0 is a special flag to skip velocity setting.
                      For 0.0 velocity, piecewise path is not used and piezo is driven to desired position
                      immediately (ie. near instantaneously, only limited by hardware) instead
        """
        self.um_per_s = um_per_s
        self.update_velocity.emit(self.um_per_s)

    def get_velocity(self) -> float:
        """Get saved velocity in microns/s."""
        return self.um_per_s

    def validate_HV10(self):
        """Check if piezo offset (measured via HV/10 BNC port on controller) needs re-calibration.

        Verify calibraration by comparing set and actual piezo position is within defined VALIDATION_THRESHOLD.
        May throw false error for rapid + large motions (eg. in scripts/clean_pipette.py),
        so only use this where slow velocities are expected.
        """
        actual_pos = self.get_pos()
        set_pos = self.get_set_pos()
        if abs(actual_pos - set_pos) > VALIDATION_THRESHOLD:
            msg = (
                f"Piezo cannot achieve set position (set = {set_pos:.2f} um, actual = {actual_pos:.2f} um). "
                "Check HV/10 offset is within -1.0 V to -1.7 V when set position is 0.00 um."
                f"\n\nNOTE: False errors can be thrown if piezo velocity is high enough that piezo position is still in motion during validation."
            )
            logging.error(msg)
            self.error.emit(msg)

    def to_pos(
        self,
        pos: float,
        wait: bool = False,
        readtime_ms: float | int = DEFAULT_WAVEFORM_READ_TIME_MS,
        raise_err: bool = False,
    ):
        """Move piezo to commanded position.

        Args:
            pos:         Position to move to
            wait:        If True, return only when motion is complete
                         NOTE: This is based on a computed execution time, not a hardware signal,
                         so it may be inaccurate at times
            readtime_ms: Period of readrate for piecewise path
                         NOTE: Piecewise paths are used to satisfy all non-0.0 velocity settings
            raise_err:   If True, raise all Exceptions instead of handling with a dialog box
        """

        def calc_waveform(current_pos, set_pos, readtime_ms):
            """Compute number of steps to create a waveform from current and set position.

            NOTE: Minimum steps = 2, since two points are needed to define a path/waveform.

            Args:
                current_pos:    Position to move from
                set_pos:        Position to move to
                readtime_ms:    Period of readrate for piecewise path
                                NOTE: Piecewise paths are used to satisfy all non-0.0 velocity settings
            """
            step_size = self.um_per_s * readtime_ms * MILLISEC2SEC
            step_count = max(int(np.ceil(abs(set_pos - current_pos) / step_size)), 2)
            return step_count

        self.update_pos.emit(pos)

        # Use default (ie. max) speed if 0
        if self.um_per_s == 0.0:
            try:
                self.driver.single_write_z(pos, self.handle)
            except Exception as e:
                if self.check_if_in_use(e):
                    # Piezo in use error needs special handling
                    msg = "Piezo in motion! Please wait..."

                    if raise_err:
                        raise (MCL_In_Use_Exception(msg))
                    else:
                        logging.error(msg)
                        self.error.emit(msg)
                else:
                    msg = traceback.format_exc()
                    logging.error(msg)
                    self.error.emit(msg)

        else:
            current_pos = self.get_pos()

            step_count = calc_waveform(current_pos, pos, readtime_ms)
            if step_count > MAX_WAVEFORM_DATAPOINTS:
                # Lower readtime so that max datapoints are not exceeded
                readtime_ms = abs(pos - current_pos) / (
                    self.um_per_s * (MAX_WAVEFORM_DATAPOINTS - 1) * MILLISEC2SEC
                )
                step_count = calc_waveform(current_pos, pos, readtime_ms)

            wave = np.linspace(current_pos, pos, step_count, endpoint=True)

            # Move piezo
            self.ride_wave(
                wave, readtime_ms=readtime_ms, wait=wait, raise_err=raise_err
            )
            # NOTE: Exception handling already included in ride_wave definition

    def to_pos_and_validate(
        self,
        pos: float,
        readtime_ms: float | int = DEFAULT_WAVEFORM_READ_TIME_MS,
        raise_err: bool = False,
    ):
        """Move piezo to commanded position and verify final position is reached.

        This command always returns only when motion is estimated to be complete
        with to_pos(..., wait=True). If final position is not reached after 'completion',
        validate_HV10() will raise an error.

        Args:
            pos:         Position to move to
            readtime_ms: Period of readrate for piecewise path
                         NOTE: Piecewise paths are used to satisfy all non-0.0 velocity settings
            raise_err:   If True, raise all Exceptions instead of handling with a dialog box
        """
        self.to_pos(pos, wait=True, readtime_ms=readtime_ms, raise_err=raise_err)
        self.validate_HV10()

    def get_pos(self) -> float:
        """Get piezo's actual position."""
        pos = self.driver.single_read_z(self.handle)
        return pos

    def get_set_pos(self) -> float:
        """Get piezo's commanded position."""
        _, _, z = self.driver.get_commanded_position(self.handle)
        self.update_pos.emit(z)
        return z

    def get_max(self) -> float:
        """Get maximum position of piezo's travel range in microns."""
        return self.driver.get_calibration(PZ_AXIS, self.handle)

    def ride_wave(
        self,
        waveform: np.ndarray[tuple[int], np.dtype[np.float64]],
        readtime_ms: float | int = DEFAULT_WAVEFORM_READ_TIME_MS,
        wait: bool = True,
        raise_err: bool = False,
    ):
        """Execute piezo motion according to provided waveform.

        Args:
            waveform:    List of positions forming a piecewise path
            readtime_ms: Period of readrate for piecewise path
                         NOTE: Piecewise paths are used to satisfy all non-0.0 velocity settings
            wait:        If True, return only when motion is complete
                         NOTE: This is based on a computed execution time, not a hardware signal,
                         so it may be inaccurate at times
            raise_err:   If True, raise all Exceptions instead of handling with a dialog box
        """
        datapoints = len(waveform)
        if datapoints > MAX_WAVEFORM_DATAPOINTS:
            raise (
                MCL_Input_Arg_Exception(
                    f"Provided datapoints ({datapoints}) exceeds max allowable ({MAX_WAVEFORM_DATAPOINTS})"
                )
            )

        try:
            # From Mad City Labs Nano-C50 manual, Table 3: Valid readtime is 5ms - 1/30ms
            self.driver.setup_load_waveform_n(
                PZ_AXIS, datapoints, readtime_ms, list(waveform), self.handle
            )

            if wait:
                # Archived approach below. This blocks GUI via main thread
                # self.driver.setup_read_waveform_n(PZ_AXIS, datapoints, readtime_ms, self.handle)
                # self.driver.trigger_waveform_acquisition(PZ_AXIS, datapoints, self.handle)

                self.driver.trigger_load_waveform_n(PZ_AXIS, self.handle)
                runtime = datapoints * readtime_ms / 1000.0  # secs
                sleep(runtime)
            else:
                self.driver.trigger_load_waveform_n(PZ_AXIS, self.handle)

        except Exception as e:
            if self.check_if_in_use(e):
                # Piezo in use error needs special handling
                msg = "Piezo in motion! Please wait..."

                if raise_err:
                    raise (MCL_In_Use_Exception(msg))
                else:
                    logging.error(msg)
                    self.error.emit(msg)
            else:
                msg = traceback.format_exc()
                logging.error(msg)
                self.error.emit(msg)


if __name__ == "__main__":
    # Initialize the piezo
    pz = MCLPiezo()
    pz.set_velocity(10.0)

    # Set up logger to view any MCL exceptions
    logging.basicConfig(
        level=logging.DEBUG,  # capture all levels (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        format="%(asctime)s - %(levelname)s - %(message)s",
    )

    print(pz.driver.get_commanded_position(pz.handle))
    print(f"Valid range of motion up to {pz.get_max()}")

    # Allow repeated commands until user quits with -1 command
    while True:
        try:
            pos = int(input("\nEnter desired position or -1 to quit: "))
        except ValueError:
            print("Invalid input!")
            continue

        if pos == -1:
            print("Resetting piezo and quitting")
            break

        print(f"Last pos = {pz.get_pos():.2f} um")
        try:
            t0 = perf_counter()
            pz.to_pos(pos, wait=True, raise_err=True)
            t1 = perf_counter()

            print(f"New pos = {pz.get_pos():.2f} um")
            print(f"[{t1-t0:.2f} s]")
        except MCL_In_Use_Exception as e:
            print("Piezo in motion! Please wait...")
        except MCL_ND_Exceptions as e:
            print(e)
            break

    pz.close()
