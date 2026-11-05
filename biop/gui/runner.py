import sys
import logging
import cv2

import numpy as np

from datetime import datetime
from pathlib import Path
from logging.handlers import RotatingFileHandler

from PyQt5.QtWidgets import QApplication, QLineEdit
from PyQt5.QtCore import QThread, pyqtSignal, pyqtSlot, QObject, Qt, QTimer

from biop.hardware.avt_cam import AVTCam, FRAME_HEIGHT, FRAME_WIDTH
from biop.hardware.print_navigator import PrintNav
from biop.hardware.zaber_controller import ZaberCon
from biop.hardware.plates.plate import PlateHandler
from biop.hardware.mcl_piezo import MCLPiezo
from biop.hardware.valve_controller import ValveCon
from biop.hardware.thorlabs_focus import FocusStage
from biop.hardware.dino_cam import DinoCam
from biop.configs.local.general import LOG_DIR, MEDIA_DIR, USING_SYRINGE, CAM_FPS

from biop.gui.viewer import Viewer, DEFAULT_DECIMALS
from biop.gui.messenger import Popup
from biop.gui.scripter import Scripter

from biop.hardware.mcl_nanodrive import MCL_ND_Exceptions


DATETIME_FMT = "%Y-%m-%d-%H%M%S"

# Make folders to store logs and media
Path(LOG_DIR).mkdir(exist_ok=True)
Path(MEDIA_DIR).mkdir(exist_ok=True)

# Set up rotating file handler to prevent excessive log accumulation
log_formatter = logging.Formatter(
    "{asctime} - {levelname} - {message}",
    style="{",  # necessary to parse format above correctly
    datefmt="%Y-%m-%d %H:%M",
)
log_handler = RotatingFileHandler(
    f"{LOG_DIR}/BiOP.log",
    mode="a",
    maxBytes=1000000,  # larger file should contain most full experiments
    backupCount=10,
    encoding="utf-8",
)
log_handler.setFormatter(log_formatter)

logger = logging.getLogger()
logger.setLevel(logging.DEBUG)
logger.addHandler(log_handler)


class Emitter(QObject):
    """QObject owns pyqtSignal to print logs to GUI terminal."""

    print = pyqtSignal(str)


class Printer(logging.Handler):
    """Print logs to log file and GUI terminal."""

    def __init__(self):
        logging.Handler.__init__(self)
        self.emitter = Emitter()

    # emit() must be implemented by Handler subclass
    # NotImplementedError is raised otherwise
    def emit(self, msg):
        text_msg = self.format(msg)
        self.emitter.print.emit(text_msg)


class Runner(QObject):
    """Connect GUI with hardware functionality."""

    run_script = pyqtSignal(str, str)
    popup_result = pyqtSignal(bool)

    def __init__(self):
        super().__init__()

        logging.info("STARTING NEW RUN")

        self.gui = Viewer(FRAME_HEIGHT, FRAME_WIDTH)
        self._setup_terminal()
        self._setup_captures()

        self._setup_zaber_plates()
        self._setup_loaded_heights()

        self.piezo = MCLPiezo()

        # Set Zaber and piezo max vals
        # NOTE: Called after piezo and Zaber init so travel range can be dynamically loaded
        self._clamp_inputs()

        self.focuser = FocusStage()

        self.vc = ValveCon()

        self.cam = AVTCam()
        self.cam.open()

        self._setup_dino()

        self._setup_scripts()
        self._connect_sigslots()
        # Update stage positions
        self._update_readout()

        # Set initial valves in "neutral" position
        # NOTE: Called after sigslot connections to update GUI
        self.vc.connect_piezo(False)
        self.vc.connect_vacuum(False)

        # Set initial piezo velocity
        # NOTE: Called after sigslot connections to update GUI
        self.piezo.set_velocity(1.0)

        # Run camera immediately
        self.cam.start_stream()

        self._setup_hwtimer()

        self.gui.resize_to_layout()  # Fit window to populated GUI elements
        self.gui.show()

    def _clamp_inputs(self):
        """Set numerical bounds for user input to QLineEdit(s)."""
        self.gui.clamp_inputs(
            tip_step=25000,
            piezo_pos=self.piezo.get_max(),
        )

    def _setup_terminal(self):
        """Connect logging printouts to terminal in GUI."""
        # Add the custom handler to root logger
        self.printer = Printer()
        self.printer.setLevel(logging.INFO)  # Higher level than logs written to file
        self.printer.setFormatter(
            logging.Formatter(
                "{asctime} - {levelname} - {message}",
                style="{",
                datefmt="%Y-%m-%d %H:%M",
            )
        )
        logging.getLogger().addHandler(self.printer)

        self.printer.emitter.print.connect(self.gui.terminal_val.appendPlainText)

    def _setup_captures(self):
        """Initialize flags and persistent variables for capture sub-GUI."""
        # Initialize relevant flags and persistent variables
        self.capturing_pic = False
        self.capturing_vid = False

        self.starting_vid = False
        self.ending_vid = False

        self.vid_path = None
        self.vid_writer = None

        self.gui.capture_dir_val.setText(str(MEDIA_DIR))

    def _setup_loaded_heights(self):
        """Load ink and print heights into GUI."""
        self._update_ink_height(self.nav.config["heights"]["inkplate"])
        self._update_print_height(self.nav.config["heights"]["printplate"])

    def _setup_zaber_plates(self):
        """Load ink and print plate data into GUI."""
        self.platehandler = PlateHandler()
        self.gui.populate_plates(self.platehandler.list_filenames())

        zc = ZaberCon()
        self.nav = PrintNav(
            zc,
            self.gui.ink_plate_menu.currentText(),
            self.gui.print_plate_menu.currentText(),
        )
        self.gui.populate_ink_wells(self.nav.inkplate.well_ids)
        self.gui.populate_print_wells(self.nav.printplate.well_ids)

    def _setup_dino(self):
        """Initialize Dino cam and connect to QTimer."""
        self.dino = DinoCam()

        self.dinotimer = QTimer()
        self.dinotimer.setInterval(100)  # ms
        self.dinotimer.timeout.connect(self._update_dino)

        # Don't start timer until Dino cam tab is active
        self.dinotimer.start()

        # Start with LED off
        self.dino_leds_on = False
        self.dino.set_leds(self.dino_leds_on)

    @pyqtSlot()
    def _update_dino(self):
        """Get and show Dino cam image in GUI."""
        ret, frame = self.dino.cam.read()
        if ret:
            self.gui.update_dino_img(frame)

    def _toggle_dino_leds(self):
        """ "Toggle Dino cam LEDs ON/OFF."""
        self.dino_leds_on = not self.dino_leds_on
        self.dino.set_leds(self.dino_leds_on)

    def _setup_scripts(self):
        """Initialize scripts to run in a separate thread."""
        self.scripter = Scripter(
            self.nav,
            self.piezo,
            self.vc,
            self.dino,
            self.gui,
        )
        self.thread = QThread()
        self.scripter.moveToThread(self.thread)
        self.thread.start()

    def _setup_hwtimer(self):
        """Connect QTimer to update hardware readout in GUI."""
        self.hwtimer = QTimer()
        self.hwtimer.setInterval(200)  # ms
        self.hwtimer.timeout.connect(self._update_hw)
        self.hwtimer.start()

    @pyqtSlot()
    def _update_hw(self):
        """Query and update hardware readout in GUI."""
        self.gui.piezo_readout_val.setText(f"{self.piezo.get_pos():.2f}")
        self.gui.focus_pos_val.setText(
            f"{-self.focuser.get_um_pos(rel=True):.{DEFAULT_DECIMALS}f}"
        )
        self.gui.tip_height_val.setText(f"{self.nav.zc.get_pos('h'):.2f}")

    def _connect_sigslots(self):
        """Connect signals and slots across various functions."""
        self.gui.closing.connect(self._shutoff)

        # Camera
        self.cam.new_img.connect(self._process_img)
        self.cam.streaming.connect(self._toggle_x)

        self.gui.toggle_cam.clicked.connect(self.cam.toggle_stream)

        # Dino cam
        self.gui.dino_leds_btn.clicked.connect(self._toggle_dino_leds)

        # Tabbed view
        self.gui.tab_widget.currentChanged.connect(self._change_tab)

        # Liveviewer hotkeys
        self.gui.liveview_hotkey.activated.connect(self._view_liveview)
        self.gui.dino_hotkey.activated.connect(self._view_dino)

        # All axes controls
        self.gui.home_all_btn.clicked.connect(self.nav.to_home)
        self.gui.home_tip_btn.clicked.connect(self.nav.to_home_height)
        self.gui.manual_chkbx.clicked.connect(self.nav.zc.set_manual_drive)

        self.gui.home_all_hotkey.activated.connect(self.nav.to_home)
        self.gui.home_tip_hotkey.activated.connect(self.nav.to_home_height)

        # Manual control signal
        self.nav.zc.manual.connect(self.gui.manual_chkbx.setChecked)

        # Tip height controls
        self.gui.tip_down_btn.clicked.connect(self._step_down)
        self.gui.tip_up_btn.clicked.connect(self._step_up)

        # XY controls
        self.gui.x_dec_btn.clicked.connect(self._x_dec)
        self.gui.x_inc_btn.clicked.connect(self._x_inc)
    
        self.gui.y_dec_btn.clicked.connect(self._y_dec)
        self.gui.y_inc_btn.clicked.connect(self._y_inc)       

        # Ink height buttons
        self.gui.ink_h_setter.clicked.connect(self.nav.set_ink_height)
        self.gui.ink_h_goer.clicked.connect(self.nav.to_ink_height)

        # Print height buttons
        self.gui.print_h_setter.clicked.connect(self.nav.set_print_height)
        self.gui.print_h_goer.clicked.connect(self.nav.to_print_height)

        # Ink/print height setting signals
        self.nav.ink_height.connect(self._update_ink_height)
        self.nav.print_height.connect(self._update_print_height)

        # Ink plate navigation
        self.gui.ink_plate_menu.currentTextChanged.connect(self._reload_inkplate)

        self.gui.ink_calib_btn.clicked.connect(self._calibrate_inkplate)
        self.gui.ink_calib_saver.clicked.connect(self._save_inkplate)
        self.gui.ink_well_goer.clicked.connect(self._to_ink_well)

        # Print plate navigation
        self.gui.print_plate_menu.currentTextChanged.connect(self._reload_printplate)

        self.gui.print_calib_btn.clicked.connect(self._calibrate_printplate)
        self.gui.print_calib_saver.clicked.connect(self._save_printplate)
        self.gui.print_well_goer.clicked.connect(self._to_print_well)

        # Well plate updates
        self.nav.inkplate.update_wells.connect(self.gui.populate_ink_wells)
        self.nav.printplate.update_wells.connect(self.gui.populate_print_wells)

        # Hardware errors
        self.nav.zc.error.connect(self._hardware_error)
        self.piezo.error.connect(self._hardware_error)

        # Piezo control
        self.gui.piezo_velocity_val.returnPressed.connect(self._write_piezo_velocity)
        self.gui.piezo_setter_val.returnPressed.connect(self._to_piezo_pos)

        # Piezo signals on settings
        self.piezo.update_pos.connect(self._update_piezo_pos)
        self.piezo.update_velocity.connect(self._update_piezo_velocity)

        # Focus stage control
        self.gui.focus_zero_goer.clicked.connect(self.focuser.to_zero)
        self.gui.focus_zero_setter.clicked.connect(self.focuser.set_zero_here)

        # Valve updates
        self.vc.update_piezo_valve.connect(self.gui.update_piezo_valve)
        self.vc.update_vacuum_valve.connect(self.gui.update_vacuum_valve)

        self.gui.piezo_on_btn.clicked.connect(self._piezo_on)
        self.gui.piezo_off_btn.clicked.connect(self._piezo_off)
        self.gui.vacuum_on_btn.clicked.connect(self._vacuum_on)
        self.gui.vacuum_off_btn.clicked.connect(self._vacuum_off)

        self.gui.piezo_hotkey.activated.connect(self._toggle_piezo)
        self.gui.vacuum_hotkey.activated.connect(self._toggle_vacuum)

        # Video/photo capture interface
        self.gui.capture_pic_btn.clicked.connect(self._trigger_pic_capture)
        self.gui.capture_vid_btn.clicked.connect(self._toggle_vid_capture)

        self.gui.capture_dir_val.editingFinished.connect(self._check_capture_dir)

        # Script interface
        self.gui.scripts_run_btn.clicked.connect(self._run_script)
        self.gui.scripts_stop_btn.clicked.connect(self._stop_script)

        self.run_script.connect(self.scripter.run_script, Qt.QueuedConnection)
        self.popup_result.connect(self.scripter.popup_result, Qt.QueuedConnection)

        self.scripter.popup.connect(self._script_popup, Qt.QueuedConnection)

    def _view_liveview(self):
        """Switch preview tab to liveviewer."""
        self.gui.tab_widget.setCurrentIndex(0) 

    def _view_dino(self):
        """Switch preview tab to Dino cam."""
        self.gui.tab_widget.setCurrentIndex(1) 

    def _change_tab(self, tab_index: int):
        """Switch between AVT cam vs Dino cam based on active tab.

        Args:
            tab_index: Indicates which tab is active
                        0 for AVT liveviewer
                        1 for Dino cam
        """
        if tab_index == 0:
            self.dinotimer.stop()
            self.cam.start_stream()

            # Camera stream tab must be active, otherwise no frames are sent to _process_frames()
            self.gui.capture_pic_btn.setEnabled(True)
            self.gui.capture_vid_btn.setEnabled(True)
        elif tab_index == 1:
            self.cam.stop_stream()
            self.dinotimer.start()

            # Disable vid/pic capture when camera stream is not active
            self.gui.capture_pic_btn.setEnabled(False)
            self.gui.capture_vid_btn.setEnabled(False)

    def _step(self, stage: str, widget: QLineEdit, posdir: bool = True):
        """Reusable function to step stage a user-specified distance in either direction.
        
        Args:
            stage: One letter ID specifying stage to move (x, y, or h)
            widget: QLineEdit that stores user entry for step size
            posdir: Direction of step
                        True: Positive direction
                        False: Negative direction
        """
        self.nav.zc.move_arm(
            stage, (1 if posdir else -1) * float(widget.text()), is_relative=True, wait=False
        )

    def _step_down(self):
        """Step Z-stage down by user-specified distance."""
        self._step("h", self.gui.tip_step_val, posdir=False)

    def _step_up(self):
        """Step Z-stage up by user-specified distance."""
        self._step("h", self.gui.tip_step_val, posdir=True)

    def _x_dec(self):
        """Step X-stage in negative direction by user-specified distance."""
        self._step("x", self.gui.x_step_val, posdir=False)

    def _x_inc(self):
        """Step X-stage in positive direction by user-specified distance."""
        self._step("x", self.gui.x_step_val, posdir=True)

    def _y_dec(self):
        """Step Y-stage in negative direction by user-specified distance."""
        self._step("y", self.gui.y_step_val, posdir=False)

    def _y_inc(self):
        """Step Y-stage in positive direction by user-specified distance."""
        self._step("y", self.gui.y_step_val, posdir=True)

    def _update_print_height(self, pos: float):
        """Display current set print height in GUI.

        Args:
            pos: Current Z-stage position
        """
        self.gui.print_h_val.setText(f"{pos:.2f}")

    def _update_ink_height(self, pos: float):
        """Display current set ink height in GUI.

        Args:
            pos: Current Z-stage position
        """
        self.gui.ink_h_val.setText(f"{pos:.2f}")

    def _calibrate_printplate(self):
        """Run printplate calibration."""
        self.gui.show_crosshairs()
        self.nav.calibrate_plate("printplate")

    def _calibrate_inkplate(self):
        """Run inkplate calibration."""
        self.gui.show_crosshairs()
        self.nav.calibrate_plate("inkplate")

    def _reload_printplate(self, plate: str):
        """Load metadata for user-selected printplate.

        Args:
            plate: Name of plate config to use
                   Eg. '24-well' as defined in 24well.json
        """
        self.nav.reload_printplate(plate)
        self.gui.populate_print_wells(self.nav.printplate.well_ids)

    def _reload_inkplate(self, plate: str):
        """Load metadata for user selected inkplate.

        Args:
            plate: Name of plate config to use
                   Eg. '24-well' as defined in 24well.json
        """
        self.nav.reload_inkplate(plate)
        self.gui.populate_ink_wells(self.nav.inkplate.well_ids)

    def _save_printplate(self):
        """Save current printplate calibration."""
        box = Popup(
            "Save printplate",
            "Are you sure you want to overwrite the previously saved printplate calibration?",
            yn=True,
        )
        res = box.exec()
        if res == Popup.Yes:
            self.nav.printplate.save()
            box = Popup(
                "Save printplate",
                "Printplate calibration saved.",
            )
            _ = box.exec()

    def _save_inkplate(self):
        """Save current inkplate calibration."""
        box = Popup(
            "Save inkplate",
            "Are you sure you want to overwrite the previously saved printplate calibration?",
            yn=True,
        )
        res = box.exec()
        if res == Popup.Yes:
            self.nav.inkplate.save()
            box = Popup(
                "Save printplate",
                "Printplate calibration saved.",
            )
            _ = box.exec()

    def _update_readout(self):
        """Update Zaber stage position readout in GUI."""
        self.nav.zc.get_pos("h")
        # X and Y readout are now obsolete as there is no corresponding GUI element
        # self.nav.zc.get_pos('x')
        # self.nav.zc.get_pos('y')

    def _hardware_error(self, msg: str):
        """Popup message box to display any hardware errors.

        Args:
            msg: Error message to be displayed
        """
        # Close previous dialog if still open
        if hasattr(self, "hw_box"):
            self.hw_box.done(0)

        self.hw_box = Popup(
            "Hardware error",
            msg,
            err=True,
        )
        _ = self.hw_box.exec()

    def _script_popup(self, title: str, msg: str, err: bool, yn: bool):
        """Popup message box for any messages raised by Scripter class.

        Args:
            title: Window title
            msg:   Window message
            err:   If True, use 'Warning' icon
                   If False, use 'Information' icon
            yn:    If True, include 'Yes' and 'No' buttons
                   If False, include 'Ok' button only
        """
        box = Popup(title, msg, err=err, yn=yn)
        res = box.exec()

        if yn:
            self.popup_result.emit(res == Popup.Yes)
        else:
            self.popup_result.emit(True)

    def _run_script(self):
        """Run user-selected script via Sripter class."""
        f_name = self.gui.scripts_menu.currentText()
        f = self.gui.scripts[f_name]

        logging.info(f"Starting script {f_name}")

        self.run_script.emit(str(f), f_name)

    def _stop_script(self):
        """Interrupt and stop script currently running."""
        self.scripter.trigger_break()

    def _to_ink_well(self):
        """Move to user-selected ink well, after safely raising tip first."""
        self.nav.to_home_height(wait=True)

        id_letter = self.gui.ink_well_letter_menu.currentText()
        id_number = self.gui.ink_well_number_menu.currentText()
        self.nav.to_ink_well(id_letter + id_number)

    def _to_print_well(self):
        """Move to user-selected print well, after safely raising tip first."""
        self.nav.to_home_height(wait=True)

        id_letter = self.gui.print_well_letter_menu.currentText()
        id_number = self.gui.print_well_number_menu.currentText()
        self.nav.to_print_well(id_letter + id_number)

    def _write_piezo_velocity(self):
        """Set piezo velocity to user-specified value."""
        velocity = float(self.gui.piezo_velocity_val.text())
        self.piezo.set_velocity(velocity)

    def _to_piezo_pos(self):
        """Move piezo to user-specified position."""
        self.piezo.to_pos(float(self.gui.piezo_setter_val.text()))

    def _update_piezo_velocity(self, velocity: float):
        """Update piezo velocity readout from hardware setting."""
        self.gui.piezo_velocity_val.setText(f"{velocity:.2f}")

    def _update_piezo_pos(self, pos: float):
        """Update piezo position readout from hardware setting."""
        self.gui.piezo_setter_val.setText(f"{pos:.2f}")

    def _toggle_piezo(self):
        """Toggle piezo valve ON/OFF on hotkey trigger."""
        on_prev = self.gui.piezo_off_btn.isEnabled()
        self.gui.update_piezo_valve(not on_prev)
        self.vc.connect_piezo(not on_prev)

    def _toggle_vacuum(self):
        """Toggle vacuum valve ON/OFF on hotkey trigger."""
        on_prev = self.gui.vacuum_off_btn.isEnabled()
        self.gui.update_vacuum_valve(not on_prev)
        self.vc.connect_vacuum(not on_prev)

    def _piezo_on(self):
        """Open piezo valve on button press.

        End state:
            Piezo printhead:  Connected to source valve
            Waste line:       Disconnected to source valve
        Note that the source valve is sometimes referred to as the
        vacuum valve, since it selects between vacuum and pressure
        """
        self.vc.connect_piezo(True)

    def _piezo_off(self):
        """Close piezo valve on button press.

        End state:
            Piezo printhead:  Disconnected to source valve
            Waste line:       Connected to source valve
        Note that the source valve is sometimes referred to as the
        vacuum valve, since it selects between vacuum and pressure
        """
        self.vc.connect_piezo(False)

    def _vacuum_on(self):
        """Open vacuum valve on button press.

        End state:
            Vacuum:   Connected
            Pressure: Disconnected
        Note that pressure may be from a syringe (default) or house air,
        depending on selected pneumatic configuration.
        """
        self.vc.connect_vacuum(True)

    def _vacuum_off(self):
        """Close vacuum valve on button press.

        End state:
            Vacuum:   Disconnected
            Pressure: Connected
        Note that pressure may be from a syringe (default) or house air,
        depending on selected pneumatic configuration.
        """
        if USING_SYRINGE:
            self.vc.connect_vacuum(False)
        else:
            self.vc.connect_pressure(True)

    def _process_img(self, img: np.ndarray[tuple[int, int], np.dtype[np.uint8]]):
        """Process incoming images from AVT cam.

        Processing includes:
        - Updating liveviewer
        - Capturing frame as pic or vid, depending on status flags

        Args:
            img: AVT cam image to be processed
        """
        # Update liveview first, regardless of downstream capture complications
        self.gui.update_img(img)

        def write_frame():
            """Write frame to video."""
            # Only write if video writer is working
            if self.vid_writer.isOpened():
                self.vid_writer.write(
                    cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
                )  # must write color image
            else:
                box = Popup(
                    "Failed video capture",
                    f"Could not write video to {self.vid_path}",
                )
                res = box.exec()

        if self.capturing_pic:
            self.capturing_pic = False

            save_dir = self._get_capture_filepath("png")
            write_status = cv2.imwrite(save_dir, img)

            # Check status
            if write_status:
                box = Popup(
                    "Saved snapshot",
                    f"Wrote image to {save_dir}.",
                )
                res = box.exec()
            else:
                box = Popup(
                    "Failed snapshot",
                    f"Image could not be saved to {save_dir}.",
                )
                res = box.exec()

        elif self.capturing_vid:
            if self.starting_vid:
                self.starting_vid = False
                self.vid_path = self._get_capture_filepath("avi")

                # Set up video writer
                fourcc = cv2.VideoWriter_fourcc(
                    *"XVID"
                )  # set codec, XVID compatible with AVI for good compression + quality
                self.vid_writer = cv2.VideoWriter(
                    self.vid_path, fourcc, CAM_FPS, (FRAME_WIDTH, FRAME_HEIGHT)
                )

                write_frame()

            elif self.ending_vid:
                self.ending_vid = False
                self.capturing_vid = False

                self.vid_writer.release()
                box = Popup(
                    "Saved video",
                    f"Wrote video to {self.vid_path}",
                )
                res = box.exec()

                self.vid_path = None
                self.vid_writer = None

            else:  # Normal frame capture, ie. not opening or closing video writer
                write_frame()

    def _get_capture_filepath(self, extension: str):
        """Get path to save pic or vid to, based on user-specified directory and prefix.

        Args:
            extension: File extension to use (.png for pic, .avi for vi
        """
        return str(
            Path(self.gui.capture_dir_val.text())
            / f"{datetime.now().strftime(DATETIME_FMT)}_{self.gui.capture_suffix_val.text()}.{extension}"
        )

    def _trigger_pic_capture(self):
        """Trigger pic capture on next frame via status flag."""
        self.capturing_pic = True

    def _toggle_vid_capture(self):
        """Start/stop vid capture via status flags."""
        if not self.capturing_vid:
            self.capturing_vid = True
            self.starting_vid = True

            # GUI hints for user
            self.gui.capture_vid_btn.setText("Stop video")
            self.gui.capture_vid_btn.setStyleSheet("background-color: red;")

            # Switching to Dino cam will stop frame stream to _process_img()
            self.gui.tab_widget.tabBar().setDisabled(True)

        else:
            self.ending_vid = True

            # GUI hints for user
            self.gui.capture_vid_btn.setText("Start video")
            self.gui.capture_vid_btn.setStyleSheet("background-color: None;")

            self.gui.tab_widget.tabBar().setDisabled(False)

    def _check_capture_dir(self):
        """Check if user-specified directory to save captures exists.

        If directory does't exist, reset to default media directory.
        '"""
        if not Path(self.gui.capture_dir_val.text()).exists():
            box = Popup(
                "Invalid capture directory",
                f"Reset directory to default location: {MEDIA_DIR}",
            )
            res = box.exec()

            self.gui.capture_dir_val.setText(MEDIA_DIR)

    def _toggle_x(self, streaming: bool):
        """Toggle crosshairs ON/OFF based on triggered AVT camera streaming status.

        Args:
            streaming: If True, AVT streaming started
                       If False, AVT streaming ended
        """
        if streaming:
            self.gui.crosshairs_btn.setEnabled(True)
            self.gui.x_img.hide()

        else:
            self.gui.crosshairs_img.hide()
            self.gui.crosshairs_btn.setEnabled(False)
            self.gui.x_img.show()

    def _shutoff(self):
        """Safely shut off all hardware, timers, and loggers."""
        logging.info("Shutting off hardware at GUI shutdown")

        self.hwtimer.stop()

        # Set valves to "neutral" position
        self.vc.set_idle()

        self.piezo.close()
        self.cam.close()
        self.nav.close()
        self.focuser.close()
        self.dino.close()

        logging.info("ENDING RUN\n")

        # Release handler
        logger = logging.getLogger()
        if self.printer in logger.handlers:
            logger.removeHandler(self.printer)
            self.printer.close()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    runner = Runner()
    sys.exit(app.exec_())
    print("Quitting")
    app.quit()
