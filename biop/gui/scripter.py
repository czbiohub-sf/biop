import logging
import importlib
import traceback

from PyQt5.QtCore import pyqtSignal, QObject, QEventLoop

from biop.hardware.print_navigator import PrintNav
from biop.hardware.mcl_piezo import MCLPiezo
from biop.hardware.valve_controller import ValveCon
from biop.hardware.dino_cam import DinoCam
from biop.gui.viewer import Viewer

# To be inherited by all scripts run by Scripter
from time import sleep
from biop.configs.local.general import USING_SYRINGE

try:
    import biop.scripts.constants.local.CONSTANTS as consts
except:
    raise ModuleNotFoundError(
        "No module named 'biop.scripts.constants.local.CONSTANTS'. "
        "Copy CONSTANTS.py from biop/scripts/default/ (tracked in Git) to biop/scripts/constants/local (untracked local copy)"
    )


class DoneScript(Exception):
    """Raise this exception to cleanly terminate script early via Scripter."""

    pass


class ExitLoop(Exception):
    """Raise this exception to break out of all nested loops at once."""

    pass


class Scripter(QObject):
    popup = pyqtSignal(str, str, bool, bool)  # title, msg, err, yn

    def __init__(
        self, nav: PrintNav, piezo: MCLPiezo, vc: ValveCon, dino: DinoCam, gui: Viewer
    ):
        """Save all input arg objects and initialize caching.

        Args:
            All input args are objects owned by Runner.
            Note that Scripter is also owned by Runner.
        """
        super().__init__()

        self.break_flag = False
        self.loop = None

        self.nav = nav
        self.piezo = piezo
        self.vc = vc
        self.dino = dino
        self.gui = gui

        self.cached_piezo_speed = None
        self.cached_manual_drive = None

        self.popup_yes = None

    def popup_result(self, popup_yes: bool):
        """Register user response to popup message box.

        Call this function from Runner class to unblocks QEventLoop in pop_popup().
        See pop_popup() docstring below for more info.
        """
        self.popup_yes = popup_yes
        if self.loop is not None and self.loop.isRunning():
            self.loop.quit()

    def pop_popup(self, title: str, text: str, err: bool = False, yn: bool = False):
        """Popup message box with status update on script completion or termination.

        Returns True if user clicks 'Ok' or 'Yes'.
        Returns False if user clicks 'No'.

        QEventLoop blocks until user response from Runner is registered.
        Call to popup_result() from Runner signal-slot quits loop so that function can continue.

        This QEventLoop is necessary because the popup is created in the Runner's event
        loop when the Scripter emits a 'popup' pyqtSignal. The message box and any user
        interaction with it then occurs in the Runner's event loop. To send user interaction
        back to the Scripter's event loop, the Runner emits a 'popup_result' pyqtSignal which
        is connected to the Scripter's popup_result() function above.

        Args:
            title: Window title
            text:  Window message
            err:   If True, use 'Warning' icon
                   If False, use 'Information' icon
            yn:    If True, include 'Yes' and 'No' buttons
                   If False, include 'Ok' button only
        """
        self.popup.emit(title, text, err, yn)

        # Wait for signal from Runner
        self.loop = QEventLoop()
        self.loop.exec_()

        self.loop = None
        return self.popup_yes

    def run_script(self, f, f_name):
        """Run script in current interpreter.

        Using exec() allows the script to be run (in biop/scripts/)
        to be dynamically loaded and automatically access all variables
        in the current instance. Edits made mid-BiOP run will be reflected
        immediately on script restart.

        Included variables:
            self.consts: Loaded from biop/scripts/constants/local/CONSTANTS.py
                         Reloaded via importlib.reload() to always run with latest edits
            self.nav, self.piezo, etc. (all hardware objects)

        Note this does not include the helper functions under
        biop/scripts/constants/functions.py because importing that module
        results in a circulor import.

        Args:
            f_name:   Name of script file
            f:        Path to script file
        """
        self.break_flag = False
        try:
            # Make sure mid-run edits to constants are loaded
            importlib.reload(consts)

            # Cache current settings
            self.cached_piezo_speed = self.piezo.get_velocity()
            self.cached_manual_drive = self.nav.zc.check_manual_drive()

            # Run script in current interpretor and share existing variables
            exec(open(f).read(), globals(), locals())
        except DoneScript as e:
            logging.info(f"Terminated script {f_name}")
            self.reset_hardware()
            self.pop_popup(f_name, "Script terminated")
        except Exception as e:
            logging.error(traceback.format_exc())
            self.reset_hardware()
            self.pop_popup(f_name, traceback.format_exc(), err=True)
        else:
            logging.info(f"Completed script {f_name}")
            self.reset_hardware()
            self.pop_popup(f_name, "Script completed")

    def reset_hardware(self):
        """Reset hardware after script completion or termination.

        Returns stages to safe position (home) and restores cached settings.
        """
        self.nav.to_home_height(wait=True)

        self.nav.zc.set_manual_drive(self.cached_manual_drive)
        self.cached_manual_drive = None

        self.piezo.set_velocity(self.cached_piezo_speed)
        self.cached_piezo_speed = None

    def trigger_break(self):
        """Manually trigger stop flag."""
        self.break_flag = True
        logging.info("Stop flag triggered")

    def break_check(self):
        """Check if break_flag was triggered.

        If triggered, reset break_flag and terminate via DoneScript Exception.
        """
        logging.debug("Checking for stop flag")
        if self.break_flag == True:
            self.break_flag = False
            raise (DoneScript)
