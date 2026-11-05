import logging
import cv2

import numpy as np

from time import sleep, perf_counter
from pathlib import Path

from biop.gui.scripter import DoneScript
from biop.hardware.mcl_piezo import (
    MIN_WAVEFORM_READ_TIME_MS,
    MAX_WAVEFORM_DATAPOINTS,
    MILLISEC2SEC,
    MCL_In_Use_Exception,
)


def ink_well_exists(self, well, description):
    if not self.nav.inkplate.well_exists(well):
        self.pop_popup(
            "Invalid well",
            f"{description.capitalize()} {well} does not exist in {self.nav.inkplate.get_plate_format()} inkplate",
            err=True,
        )
        raise (DoneScript)


def fluidize(self, consts, current_pos, flip=False):
    duration = float(consts.fluidizing_cycles) / float(consts.fluidizing_frequency)
    amplitude = consts.fluidizing_peak2peak / 2.0

    def calc_datapoints(duration, readtime_ms):
        return int(duration / MILLISEC2SEC / float(readtime_ms))

    readtime_ms = MIN_WAVEFORM_READ_TIME_MS
    datapoints = calc_datapoints(duration, readtime_ms)
    # Recalculate readtime if number of datapoints is too large
    if datapoints > MAX_WAVEFORM_DATAPOINTS:
        readtime_ms = duration / MILLISEC2SEC / float(MAX_WAVEFORM_DATAPOINTS - 1)
        datapoints = calc_datapoints(duration, readtime_ms)

    time = np.linspace(0.0, duration, datapoints, endpoint=True)
    cos = amplitude * np.cos(2.0 * np.pi * consts.fluidizing_frequency * time)
    if flip:
        # Fluidizing profile aspirates first
        fluidizing_profile = cos - amplitude + current_pos
    else:
        # Fluidizing profile extrudes first
        fluidizing_profile = -cos + amplitude + current_pos

    # Run waveform as fluidizing profile
    self.piezo.ride_wave(fluidizing_profile, readtime_ms=readtime_ms, wait=True)


def print_here(
    self, consts, current_pos, expel_pos, once_only=False, first_print=False
):
    logging.info("Printing slurry")

    # Set piezo speed
    self.piezo.set_velocity(consts.expel_speed)

    # Fluidize, if needed
    if consts.fluidize_print:
        fluidize(self, consts, current_pos, flip=True)

    # Move to pre-print height
    self.nav.to_print_height(offset=consts.mid_array_z_offset, wait=True)

    # Move to print height
    self.nav.to_print_height(speed=consts.z_entry_speed, wait=True)

    # Print
    if not consts.fluidize_print:
        sleep(consts.pre_print_pause)

    if first_print or consts.shape == consts.BOLUS:
        self.piezo.to_pos_and_validate(expel_pos)
        sleep(consts.post_print_pause)
        existing_offset = 0
    else:
        if once_only and not consts.print_tube_along_x:
            self.nav.zc.move_arm(
                "y",
                -consts.tube_print_length,
                speed=consts.tube_stage_speed,
                is_relative=True,
                wait=False,
            )
        else:
            self.nav.zc.move_arm(
                "x",
                -consts.tube_print_length,
                speed=consts.tube_stage_speed,
                is_relative=True,
                wait=False,
            )

        self.piezo.to_pos_and_validate(expel_pos)
        sleep(consts.tube_mid_print_pause)

        if consts.move_during_post_print_pause:
            self.nav.to_print_height(
                offset=consts.post_print_pause_z_gap,
                speed=consts.post_print_pause_z_speed,
                wait=False,
            )
            sleep(consts.post_print_pause)
            existing_offset = consts.post_print_pause_z_gap

        else:
            sleep(consts.post_print_pause)
            existing_offset = 0

    # Prepare to detach bolus from tip
    self.piezo.set_velocity(consts.detachment_piezo_speed)

    # Attempt to detach bolus from tip (with z stage motion)
    self.nav.to_print_height(
        offset=existing_offset + consts.detachment_z_gap,
        speed=consts.detachment_z_speed,
        wait=True,
    )

    # Attempt to detach bolus from tip (with piezo)
    detach_done = False
    t0 = perf_counter()
    while (
        not detach_done
    ):  # Retry until detachment step executes, in case of piezo in motion err
        try:
            self.piezo.to_pos_and_validate(
                expel_pos - consts.detachment_piezo_step, raise_err=True
            )
        except MCL_In_Use_Exception as e:
            # Retry piezo motion until complete
            continue

        print(f"DELAY: {perf_counter() - t0:.4f} s (print_here retry loop)")
        detach_done = True

    sleep(consts.detachment_pause)

    # Attempt to detach bolus from tip (with x stage motion)
    self.nav.zc.move_arm(
        "x",
        -consts.detachment_x_gap,
        is_relative=True,
        speed=consts.detachment_x_speed,
        wait=True,
    )
    self.nav.to_print_height(
        offset=consts.mid_array_z_offset, speed=consts.z_exit_speed, wait=True
    )

    logging.info("Printing slurry done")


def snap(self, suffix=""):
    for i in range(5):
        ret, frame = self.dino.cam.read()
        if ret:
            pass
        if cv2.waitKey(1) == "q":
            break

    self.dino.snap(Path(__file__).parent.parent / "SNAPS", suffix=suffix, preview=True)
