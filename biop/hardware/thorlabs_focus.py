import logging
import time

from ctypes import cdll

# Import MCM301 from path defined in configs/local/general.py
from biop.hardware.helpers.importer import import_module
from biop.configs.local.general import MCM301_PY, MCM301_DLL

_, MCM301 = import_module(MCM301_PY, class_name="MCM301")

AXIS_SLOT = 4  # Axes slots available: [4, 5, 6]


class MCM301IOError(Exception):
    """MCM301 stage access error."""

    pass


class MCM301CommandError(Exception):
    """MCM301 unaccepted command error."""

    pass


class MCM301Local(MCM301):
    """Subclasses MCM301 to take in custom DLL path."""

    def __init__(self, dll_dir: str):
        try:
            super().__init__()
        except (
            FileNotFoundError
        ):  # fails when loading win32 DLL via relative import by default
            # Manually load DLL with custom path instead
            if not MCM301.isLoad:
                MCM301.mcm301Lib = cdll.LoadLibrary(dll_dir)
                MCM301.isLoad = True
            self.hdl = -1


class FocusStage:
    """Wraps MCM301(Local) class to define BiOP-related focus stage actions.

    Implementation informed by MCM301_COMMAND_LIB.py, provided in Thorlabs' SDK:
    https://www.thorlabs.com/en/software-pages/mcm301
    """

    def __init__(self):
        """Open connection to focus stage and set initial zero."""
        try:
            self.stage = MCM301Local(MCM301_DLL)
        except Exception as e:
            print(e)

        devs = MCM301Local.list_devices()
        if len(devs) <= 0:
            msg = "No MCM301 connection found."
            logging.error(msg)
            raise MCM301IOError(msg)

        device_info = devs[0]
        sn = device_info[0]

        handle_num = self.stage.open(sn, 115200, 3)
        if handle_num < 0 or self.stage.is_open(sn) == 0:
            msg = f"Failed to open MCM301 connection (serial number {sn})."
            logging.error(msg)
            raise MCM301IOError(msg)

        logging.info(f"Successfully opened MCM301 connection (serial number {sn}).")

        self.encoder_zero = 0  # encoder count units

    def set_zero_here(self):
        """Set currrent position as zero."""
        current_pos = self.get_encoder_pos()
        self.encoder_zero = current_pos

        logging.info(f"Set focus stage zero at encoder position {current_pos}.")

    def get_encoder_pos(self, rel: bool = False) -> int:
        """Get current stage position in encoder units.

        Args:
            rel: If True, return position relative to set zero
                 If False, return absolute position
        """
        pos = [0]
        status_bit = [0]
        res = self.stage.get_mot_status(AXIS_SLOT, pos, status_bit)
        if res < 0:
            msg = "MCM301 get_mot_status() failed."
            logging.error(msg)
            raise MCM301CommandError(msg)

        pos = pos[0]
        if rel:
            pos -= self.encoder_zero
        return pos

    def get_um_pos(self, rel: bool = False) -> float:
        """Get current stage position in microns.

        Args:
            rel: If True, return position relative to set zero
                 If False, return absolute position
        """
        return self.encoder_to_um(self.get_encoder_pos(rel=rel))

    def to_encoder_pos(self, pos: float | int, rel: bool = False):
        """Move to given position in encoder units.

        Args:
            rel: If True, move to pos relative to set zero
                 If False, move to absolute pos
        """
        if rel:
            pos += self.encoder_zero

        res = self.stage.move_absolute(AXIS_SLOT, int(pos))
        if res < 0:
            msg = "MCM301 move_absolute() failed."
            logging.error(msg)
            raise MCM301CommandError(msg)
        else:
            logging.debug(f"Moved focus stage to encoder position {pos}.")

    def to_um_pos(self, pos: float, rel: bool = False):
        """Move to given position in microns.

        Args:
            rel: If True, move to pos relative to set zero
                 If False, move to absolute pos
        """
        self.to_encoder_pos(self.um_to_encoder(pos), rel=rel)

    def to_zero(self):
        """Move to set zero position."""
        self.to_encoder_pos(self.encoder_zero)

    def encoder_to_um(self, encoder_pos: int) -> float:
        """Convert encoder units to microns.

        Args:
            encoder_pos: Position to be converted
        """
        nm_pos = [0]
        res = self.stage.convert_encoder_to_nm(AXIS_SLOT, int(encoder_pos), nm_pos)
        if res < 0:
            msg = "MCM301 convert_encoder_to_nm() failed."
            logging.error(msg)
            raise MCM301CommandError(msg)
        else:
            return nm_pos[0] / 1000.0

    def um_to_encoder(self, um_pos: float) -> int:
        """Convert microns to encoder units

        Args:
            um_pos: Position to be converted
        """
        encoder_pos = [0]
        res = self.stage.convert_nm_to_encoder(AXIS_SLOT, um_pos * 1000.0, encoder_pos)
        if res < 0:
            msg = "MCM301 convert_nm_to_encoder() failed."
            logging.error(msg)
            raise MCM301CommandError(msg)
        else:
            return encoder_pos[0]

    def close(self):
        """Close connection to focus stage."""
        self.stage.close()


if __name__ == "__main__":
    focuser = FocusStage()

    print("GET", focuser.get_encoder_pos())

    focuser.to_encoder_pos(2000)
    time.sleep(5)  # Wait for motion to complete, stage moves slowly
    print("GET", focuser.get_encoder_pos())

    focuser.set_zero_here()
    print("GET", focuser.get_encoder_pos())
    print("REL", focuser.get_encoder_pos(rel=True))

    focuser.to_encoder_pos(10000)
    time.sleep(2)
    print("GET", focuser.get_encoder_pos())

    focuser.to_zero()
    time.sleep(2)
    print("GET", focuser.get_encoder_pos())

    focuser.close()
