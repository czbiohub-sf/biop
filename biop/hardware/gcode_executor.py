# TEMP: Includes commented out print statements for debug purposes below

import logging
import re
import math

# TEMP
from time import perf_counter

from biop.hardware.zaber_controller import ZaberCon
from biop.hardware.mcl_piezo import MCLPiezo
from biop.hardware.mcl_nanodrive import MCL_In_Use_Exception

from zaber_motion.gcode import Translator
from zaber_motion.ascii import Stream


# Axes names
EXPECTED_AXES = ["x", "y", "h"]
GCODE_AXES = ["x", "y", "z"]

# Regex
F_ONLY_REGEX = r"^[Ff](\d+)[ \t]*(?:;.*)?$"  # for default feedrate
NO_SEMICOLON_REGEX = r"^[^;]*?"  # for comments
WILDCARD_REGEX = r"([+-]?\d+(?:\.\d+)?)"

# Conversion rates, noting that g-code feedrate is defined in mm / min
UM2MM = 1000.0  # um / mm
SEC2MIN = 60.0  # sec / min


class GCodeExec:
    """Executes G-code

    Expands on Zaber's G-code API for XYZ control to integrate piezo extrusion.

    See more info on Zaber's API here:
    https://software.zaber.com/motion-library/docs/guides/library_features/gcode

    NOTE: Development in-progress, may contain minor bugs.
    """

    def __init__(self, zc: ZaberCon, piezo: MCLPiezo):
        """Include required hardware."""
        self.zc = zc
        self.piezo = piezo

    def _set_stream(self) -> tuple[Stream, Translator]:
        """Set up Zaber device stream for pushing G-code commands to stages.

        Zaber requires that stages be homed (ie. carriage detected by limit switch)
        before enabling stream. Failure to home will raise an error.

        To ensure limit switch press is consistently detected, add a short sleep (~1 sec)
        when manually homing before running this function.
        """
        if not all(ax in self.zc.stage_alias.keys() for ax in EXPECTED_AXES):
            raise ValueError(
                f"Configured axes {list(self.stage_alias.keys())} missing one or more of expected axes {EXPECTED_AXES}"
            )

        # Must home before connecting to stream
        # Commented out because stage is now homed in scripts/run_gcode.py
        # self.zc.home_all(zero=True, wait=True)

        stream = self.zc.controller.streams.get_stream(1)
        stream.setup_live(
            int(self.zc.config["axis"][EXPECTED_AXES[0]]),
            int(self.zc.config["axis"][EXPECTED_AXES[1]]),
            int(self.zc.config["axis"][EXPECTED_AXES[2]]),
        )  # Order as X, Y, Z axes

        translator = Translator.setup(stream)

        return stream, translator

    def _search_regex(self, pattern: str, line: str, return_zero: bool = False):
        """Match for a given regex.

        Args:
            pattern:     Regex pattern to match
            line:        Line to search for a match
            return_zero: If True, return 0.0 if no match found
                         If False, return None if no match found
        """
        match = re.search(pattern, line, flags=re.IGNORECASE)
        if return_zero:
            return float(match.group(1)) if match else 0.0
        else:
            return float(match.group(1)) if match else None

    def _search_letter(self, letter: str, line: str, return_zero: bool = False):
        """Match for a given letter code

        Return command (usually numerical value) following letter code, if present

        Args:
            letter:      Letter code to match, formatted <letter><command, usually numerical>
            line:        Line to search for a match
            return_zero: If True, return 0.0 if no match found
                         If False, return None if no match found
        """
        return self._search_regex(
            rf"{NO_SEMICOLON_REGEX}{letter}{WILDCARD_REGEX}",
            line,
            return_zero=return_zero,
        )

    def _check_abs(self, parse: dict[str, int]):
        """Check if relative (G91) vs absolute (G90) coordinates are set.

        Args:
            parse: Dict containing all parsed letter codes"""
        res = parse["g"]
        if res == 90:  # G90 is absolute
            return True
        elif res == 91:  # G91 is relative
            return False
        else:
            return None

    def run_gcode(self, path: str):
        """Runs G-code command line-by-line as a generator.

        Generator format allows BiOP GUI scripting interface to run a break_check()
        after each command, so user can interrupt execution mid-run.

        Args:
            path: Path to gcode script to be run
        """

        def calc_new_pos(raw_pos, last_pos, absolute):
            """Helper function to compute new position after command execution."""
            # Assumes relative motion is used, which means relative X and Y but absolute Z
            new_pos = {}

            for axis in GCODE_AXES:
                # if axis == 'z':
                if absolute:
                    # Overwrite whenever new position has been commanded
                    new_pos[axis] = (
                        raw_pos[axis] if raw_pos[axis] is not None else last_pos[axis]
                    )
                else:
                    # Update whenever new displacement has been commanded
                    new_pos[axis] = (
                        last_pos[axis] + raw_pos[axis]
                        if raw_pos[axis] is not None
                        else last_pos[axis]
                    )
            return new_pos

        # Start stream
        stream, translator = self._set_stream()

        try:
            default_feedrate = None

            last_pos = {
                "x": self.zc.get_pos("x") / UM2MM,
                "y": self.zc.get_pos("y") / UM2MM,
                "z": self.zc.get_pos("h") / UM2MM,
            }

            absolute_coords = (
                False  # Relative coords (G91) is default, according to Zaber API notes
            )

            with open(path) as f:
                while True:
                    line = f.readline()
                    # print(f'\n--> LINE: {line}')
                    # print(f'PIEZO: {self.piezo.get_set_pos()}')

                    if not line:
                        break  # EOF
                    else:
                        # Check for default feedrate
                        match = self._search_regex(F_ONLY_REGEX, line)
                        default_feedrate = match if match else default_feedrate
                        # print(f'DEFAULT FEEDRATE: {default_feedrate}')

                        # Parse for basic commands
                        parse = {
                            code: self._search_letter(code, line)
                            for code in ["g", "e", "f", "i", "j", "r"]
                        }

                        # Check if absolute vs relative units in use
                        # Overwrite when new relative/absolute setting is found, otherwise preserve previous setting
                        absolute_coords = (
                            r
                            if (r := self._check_abs(parse)) is not None
                            else absolute_coords
                        )
                        # print(f"ABSOLUTE? {absolute_coords}")

                        # Parse and track positions
                        raw_pos = {
                            axis: self._search_letter(axis, line, return_zero=False)
                            for axis in GCODE_AXES
                        }
                        new_pos = calc_new_pos(raw_pos, last_pos, absolute_coords)

                        # Prep command for Zaber stages
                        out = translator.translate(line)

                        # Compute extrusion, if E-command is used
                        if parse["e"]:
                            feedrate = parse["f"] if parse["f"] else default_feedrate
                            # print(f'CURRENT FEEDRATE: {feedrate}')
                            if not feedrate:
                                raise ValueError(
                                    "No set feedrate. Use F-command standalone or inline with "
                                    "other commands to set default or temporary feedrate."
                                )

                            # Push command to piezo and Zaber stages
                            self.extrude(feedrate, new_pos, last_pos, parse)
                            translator.flush()

                        # print(f"LAST POS BEFORE: {last_pos}")
                        last_pos = new_pos
                        # print(f"LAST POS AFTER: {last_pos}")

                    yield line

        except Exception as e:
            logging.error(f"Terminating G-code early due to exception: {e}")
            raise e
            # WARNING: Piezo currently fails quietly and does not raise an exception if limit of travel is reached?

        finally:
            # Stop stream
            stream.disable()

    def extrude(
        self,
        feedrate: float,
        pos: dict[str, float],
        last_pos: dict[str, float],
        parse: dict[str, float | int],
    ):
        """Coordinates piezo extrusion with XYZ stage motion.

        Timing is based on the total path distance from last_pos to next pos.
        Feedrate is used as the absolute velocity and must be set. Current
        feedrate may be a default (previous F-code only line) or temporary
        (current F-code in-line) value.

        Args:
            feedrate: Current feedrate, as set by default or temporary value
            pos:      Commanded position
            last_pos: Current positions (ie. before executing current G-code cmd)
            parse:    Dict containing all parsed letter codes

        """
        # TEMP: Fow now, assume G91 (relative position) and G17 (XY plane for arcs)

        pathlen = None

        # Linear motion
        if parse["g"] == 1:
            dists = [pos[axis] - last_pos[axis] for axis in GCODE_AXES]
            pathlen = math.sqrt(sum(x**2 for x in dists))

        # Arcs
        # TEMP: Only works in XY plane for now with I J coords (no R coords yet)
        if parse["g"] == 2 or parse["g"] == 3:

            def calc_radius(parse: dict[str, float]):
                """Helper function to compute radius of arc"""
                return math.sqrt(sum(x**2 for x in [parse["i"], parse["j"]]))

            def calc_chord(pos: dict[str, float], last_pos: dict[str, float]):
                """Helper function to compute chord of arc"""
                dists = [pos[axis] - last_pos[axis] for axis in ["x", "y"]]
                return math.sqrt(sum(x**2 for x in dists))

            def calc_angle(radius: float, chord: float, cw: bool):
                """Helper function to compute angle swept by arc"""
                angle = 2.0 * math.asin(chord / 2.0 / radius)
                if angle == 0:
                    return 2.0 * math.pi
                if cw:
                    return (2.0 * math.pi) - angle  # arc sweeps other CW
                return angle

            def calc_arclen(radius: float, angle: float):
                """Helper function to compute arc length"""
                return radius * angle

            def calc_zlen(pos, last_pos):
                """Helper function to compute displacement along Z-axis"""
                return abs(last_pos["z"] - pos["z"])

            radius = calc_radius(parse)
            chord = calc_chord(pos, last_pos)
            angle = calc_angle(radius, chord, cw=parse["g"] == 2)  # G2 is CW, G3 is CCW
            pathlen = math.sqrt(
                calc_arclen(radius, angle) ** 2.0 + calc_zlen(pos, last_pos) ** 2
            )

            # print(f"RADIUS {radius}, CHORD {chord}, ANGLE {angle}, PATHLEN {pathlen}")

        time_s = (
            pathlen / feedrate * SEC2MIN
        )  # feedrate has units: [matching distance unit / min]
        # print(f'TIME: {time_s}')

        self._drive_extrusion(parse["e"], time_s)

    def _drive_extrusion(self, extrusion: float, time_s: float):
        """Execute piezo extrusion.

        Args:
            extrusion: Piezo displacement to execute
            time_s:    Time duration over which displacement should execute, in secs
        """
        self.piezo.set_velocity(extrusion / time_s)  # [um / sec]
        # print(f'PIEZO VELOCITY: {extrusion / time_s}')

        done = False
        t0 = perf_counter()

        while not done:
            try:
                self.piezo.to_pos(self.piezo.get_set_pos() + extrusion, raise_err=True)
            except MCL_In_Use_Exception as e:
                # Retry piezo motion until complete
                continue

            print(f"DELAY: {perf_counter() - t0:.4f} s (G-code retry loop)")
            done = True


if __name__ == "__main__":
    zc = ZaberCon()
    pz = MCLPiezo()
    gce = GCodeExec(zc, pz)

    gcode_file = "./gcode/archive/g1.gcode"
    input(
        f"Manually move to starting position then click enter to run G code ({gcode_file}):"
    )

    # Recall run_gcode() is a generator
    for _ in gce.run_gcode(gcode_file):
        pass
        # input("Continue?")

    print("Done running")

    # No close() function to shutoff Zaber and piezo, because within GUI context GCE doesn't own these
    zc.close()
    pz.close()
