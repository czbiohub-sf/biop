import json
import code
import logging
import time

from uxibxx import UxibxxIoBoard
from PyQt5.QtCore import pyqtSignal, QObject
from pathlib import Path


CFG_FILE = f"{Path(__file__).parent.parent}/configs/local/valves.json"


class ValveCon(QObject):
    """Valve controller to route pneumatics to piezo printhead for fluid handling.

    This implementation is specific to BiOP's pneumatic layout. See documentation
    in pneumatics/BiOP-pneumatics.pdf.

    There exists two pressure options: House air or syringe. The BiOP GUI was designed
    with syringe operation in mind, but both the GUI and this class remain functional
    with house air too. Define which configuration is in use via var USING_SYRINGE in
    biop/configs/local/general.py.

    Configure board metadata in biop/configs/local/valves.json. If
    'pressure' valve is not installed (ie. syringe in use instead of house air), just
    provide an unpopulated port ID in valves.json.
    """

    # PyQt signals mirror hardware activity in GUI
    update_piezo_valve = pyqtSignal(bool)
    update_vacuum_valve = pyqtSignal(bool)

    def __init__(self):
        """Open connection with valve controller board."""
        super().__init__()

        cfg_path = Path(CFG_FILE)

        # Load valve IDs
        if not cfg_path.exists():
            raise (
                FileNotFoundError(
                    f"Missing local (untracked in Git) valves.json config file in {cfg_path.parent}. "
                    "Copy default version (tracked in Git) from configs\\default\\"
                )
            )
        with open(cfg_path, "r") as f:
            cfg = json.load(f)

        self.vacuum_id = int(cfg["valve_ids"]["vacuum"])
        self.source_id = int(cfg["valve_ids"]["source"])
        self.piezo_id = int(cfg["valve_ids"]["piezo"])
        self.pressure_id = int(cfg["valve_ids"]["pressure"])

        self.ioboard = UxibxxIoBoard.from_board_id(cfg["board_id"])
        # ...or UxibxxIoBoard.from_serial_portname("COM2")
        # ...or UxibxxIoBoard.open_first_device()

        self.set_idle()

    def print_status(self):
        """Print valve controller board metadata."""
        print(f"Model: {self.ioboard.board_model}")
        print(f"Serial no: {self.ioboard.board_id}")

        # Print state of inputs
        print()
        for i in self.ioboard.input_nos:
            print(f"Input {i} is {self.ioboard.get_input(i)}")

    def connect_piezo(self, on: bool):
        """Open/close piezo valve connection to source valve.

        When closed, output of source valve is routed to waste line.
        """
        self.ioboard.set_output(self.piezo_id, on)
        self.update_piezo_valve.emit(on)
        logging.debug(f"Piezo connected to line: {on}")

    def connect_vacuum(self, on: bool):
        """Connect/disconnect source valve to vacuum.

        When disconnected, vacuum line is routed to atmosphere."""
        self.ioboard.set_output(self.vacuum_id, on)
        # Connect pressure line to atmosphere when not in use
        self.ioboard.set_output(self.pressure_id, False)
        self.ioboard.set_output(self.source_id, on)
        self.update_vacuum_valve.emit(on)

        logging.debug(f"Vacuum connected to line: {on}")

    def connect_pressure(self, on: bool):
        """Connect/disconnect source valve to pressure.

        When disconnected, pressure line is routed to atmosphere.

        Only applies active pressure if pressure line to house air exists.
        If no house air, pressure line connects to a syringe instead
        which needs to be depressed by user."""
        # Connect vacuum line to atmosphere when not in use
        self.ioboard.set_output(self.vacuum_id, False)
        self.ioboard.set_output(self.pressure_id, not on)
        self.update_vacuum_valve.emit(not on)
        self.ioboard.set_output(self.source_id, on)

        logging.debug(f"Pressure connected to line: {on}")

    def pulse_vacuum(self, time_s: float):
        """Connect source valve to vacuum and pulse piezo valve open.

        Initial pulses may have low efficiency if liquid trap
        (jar along vacuum line) pressure has not equalized to vacuum line.

        Args:
            time_s: Pulse time in seconds
        """
        # Prep all valves
        self.connect_piezo(False)
        self.connect_vacuum(True)

        # Pulse vacuum
        self.update_piezo_valve.emit(True)
        self.ioboard.pulse_output(self.piezo_id, True, time_s, wait=True)
        self.update_piezo_valve.emit(False)

    # Pulse pressure, if pressure line exists (otherwise pulses connection to syringe)
    def pulse_pressure(self, time_s: float):
        """Connect source valve to pressure and pulse piezo valve open.

        Initial pulses may have low efficiency if water reservoir
        (jar along pressure line) pressure has not equalized to vacuum line.

        Only applies active pressure if pressure line to house air exists.
        If no house air, pressure line connects to a syringe instead
        which needs to be depressed by user.

        Args:
            time_s: Pulse time in seconds
        """
        # Prep all valves
        self.connect_piezo(False)
        self.connect_pressure(True)

        # Pulse vacuum
        self.update_piezo_valve.emit(True)
        self.ioboard.pulse_output(self.piezo_id, True, time_s, wait=True)
        self.update_piezo_valve.emit(False)

    def set_idle(self):
        """Port piezo valve to waste, degas vacuum/pressure valve to atmostphere,
        and connect source to degassed vacuum line.
        """
        self.connect_piezo(False)

        # Degas vacuum valve to atmosphere
        self.ioboard.set_output(self.vacuum_id, False)

        # Connect source valve to degassed vacuum line
        self.update_vacuum_valve.emit(True)
        self.ioboard.set_output(self.source_id, False)

        # If pressure valve exists, degas pressure valve to atmosphere
        self.ioboard.set_output(self.pressure_id, False)


if __name__ == "__main__":
    vc = ValveCon()

    vc.set_idle()
    vc.print_status()

    print("Manual pulse piezo")
    vc.connect_piezo(True)
    time.sleep(2)
    vc.connect_piezo(False)
    time.sleep(1)

    print("Manual pulse vacuum")
    vc.connect_vacuum(True)
    time.sleep(2)
    vc.connect_vacuum(False)
    time.sleep(1)

    print("Firmare pulse vacuum")
    vc.pulse_vacuum(2.0)
    time.sleep(1)
    vc.set_idle()
    time.sleep(1)

    print("Firmare pulse pressure")
    vc.pulse_pressure(2.0)
    time.sleep(1)
    vc.set_idle()
    time.sleep(1)
