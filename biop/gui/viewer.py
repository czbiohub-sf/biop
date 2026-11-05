import sys
import importlib
import re
import json

import numpy as np

from pathlib import Path
from functools import partial
from natsort import natsorted

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QGridLayout,
    QTabWidget,
    QWidget,
    QLabel,
    QLineEdit,
    QPushButton,
    QCheckBox,
    QSizePolicy,
    QVBoxLayout,
    QHBoxLayout,
    QSpacerItem,
    QDesktopWidget,
    QComboBox,
    QPlainTextEdit,
    QShortcut,
)
from PyQt5.QtCore import (
    Qt,
    pyqtSlot,
    QRect,
)
from PyQt5.QtGui import (
    QPixmap,
    QIcon,
    QPainter,
    QPen,
    QDoubleValidator,
    QKeySequence,
)
from qimage2ndarray import gray2qimage, array2qimage

from biop.configs.local.general import USING_SYRINGE

if __name__ == "__main__":
    try:
        import biop.scripts.constants.local.CONSTANTS as consts
    except:
        raise ModuleNotFoundError(
            "No module named 'biop.scripts.constants/local.CONSTANTS'. "
            "Copy CONSTANTS.py from biop/scripts/default/ (tracked in Git) to biop/scripts/constants/local (untracked local copy)"
        )


INF_FLOAT = float("inf")

MIN_IMG_DIM = 800

DEFAULT_STR = "0"
DEFAULT_DECIMALS = 2  # Decimal points to display in entry boxes
DEFAULT_MAX_PIEZO_POS = 26  # um


class Viewer(QWidget):
    """GUI for user interaction/hardware control.

    Needs to be connected to hardware via Runner class.
    """

    # PyQt signal allows Runner to shutoff hardware when child Viewer is closed
    closing = pyqtSignal()

    def __init__(
        self,
        img_height: int,
        img_width: int,
        run_here: bool = False,
    ):
        """Load all GUI elements and set default configurations.

        Args:
            img_height: Placeholder image height for liveviewer
            img_width:  Placeholder image width for liveviewer
            run_here:   If True, enable 'Run' button to run scripts (typ. for testing)
                        If False, 'Run' button has no function within Viewer (typ. when owned by Runner)
        """
        self.metadata = None
        self.target_flowrate = None

        # Get screen parameters
        self.screen = QDesktopWidget().screenGeometry()

        super().__init__()

        self._load_main_ui()

        # Load placeholder image
        dummy_img = np.zeros((img_height, img_width))
        self.update_img(dummy_img)
        self._draw_x()

        self._populate_scripts()

        # By default, no ceiling specified
        self.clamp_inputs()

        # Preset vacuum positions
        self.update_vacuum_valve(True)
        self.update_piezo_valve(True)

        self._load_hotkeys()

        if run_here:
            # Connect script runner
            self.scripts_run_btn.clicked.connect(self._run_script)

    def resize_to_layout(self):
        """Resize window based on all GUI elements.

        Called by Runner after AVT camera init so liveviewer adjusts to frame size.
        """
        self.resize(self.main_layout.sizeHint())

    def _load_main_ui(self):
        """Load top level GUI containing all submodules."""
        self.setWindowTitle("BiOP")
        self.setWindowIcon(QIcon("thumbnail.png"))

        # Set up central layouts + widgets
        self.main_layout = QGridLayout()
        self.main_widget = QWidget(self)
        self.main_widget.setLayout(self.main_layout)

        self.lcol_layout = QVBoxLayout()
        self.lcol_widget = QWidget(self)
        self.lcol_widget.setLayout(self.lcol_layout)

        self.rcol_layout = QVBoxLayout()
        self.rcol_widget = QWidget(self)
        self.rcol_widget.setLayout(self.rcol_layout)

        self._load_controls_ui()
        self._load_xy_ui()
        self._load_heights_ui()
        self._load_plate_ui()
        self._load_liveview_ui()
        self._load_dino_ui()
        self._load_piezo_and_focus_ui()
        self._load_valve_ui()
        self._load_capture_ui()
        self._load_scripts_ui()

        # Set up tabs
        self.tab_widget = QTabWidget()
        self.tab_widget.addTab(self.liveview_widget, "Liveviewer (L)")
        self.tab_widget.addTab(self.dino_widget, "Dino cam (Ctrl+L)")
        self.tab_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        # Populate window
        self.lcol_layout.addWidget(self.tab_widget)
        self.lcol_layout.addWidget(self.capture_widget)
        self.lcol_layout.addWidget(self.scripts_widget)

        self.rcol_layout.addWidget(self.controls_widget)
        self.rcol_layout.addWidget(self.xy_widget)
        self.rcol_layout.addWidget(self.heights_widget)
        self.rcol_layout.addWidget(self.plate_widget)
        self.rcol_layout.addWidget(self.valve_widget)
        self.rcol_layout.addWidget(self.hwtrack_widget)
        self.rcol_layout.addWidget(self.terminal_val)

        self.main_layout.addWidget(self.lcol_widget, 0, 0)
        self.main_layout.addWidget(self.rcol_widget, 0, 1)

        # self.setGeometry(
        #     self.screen.x(),
        #     self.screen.y(),
        #     self.main_layout.sizeHint().width(),
        #     self.main_layout.sizeHint().height(),
        # )

    def _load_controls_ui(self):
        """Load submodule containing Zaber XYZ controls."""

        def get_max_height() -> int:
            """Get Zaber stage limits from config file."""
            cfg_path = Path(__file__).parent.parent / "configs" / "local" / "zaber.json"
            with open(cfg_path, "r") as f:
                zc_cfg = json.load(f)

            return zc_cfg["zaber_config"]["max_position"]["h"]

        self.controls_layout = QGridLayout()
        self.controls_widget = QWidget()
        self.controls_widget.setLayout(self.controls_layout)

        self.step_master_layout = QHBoxLayout()
        self.step_master_widget = QWidget()
        self.step_master_widget.setLayout(self.step_master_layout)

        # General controls
        self.zaber_header = self._make_header("ALL AXES CONTROL")

        self.home_all_btn = QPushButton("Home all stages (Ctrl+H)")
        self.home_tip_btn = QPushButton("Home tip only (H)")

        self.manual_chkbx = QCheckBox("Allow manual stage control")

        # Manual control layout (for center alignment)
        self.manual_con_layout = QHBoxLayout()
        self.manual_con_widget = QWidget()
        self.manual_con_widget.setLayout(self.manual_con_layout)

        self.manual_con_layout.addWidget(self.manual_chkbx)
        self.manual_con_layout.setAlignment(Qt.AlignCenter)

        # Tip height controls
        self.tip_header = self._make_header(
            f"TIP HEIGHT CONTROL, 0-{get_max_height()} um"
        )

        self.tip_step_val, self.tip_step_val_widget = self._make_entry_w_units(
            DEFAULT_STR, "um per step"
        )
        self.tip_down_btn = QPushButton("Step down")
        self.tip_up_btn = QPushButton("Step up")

        self.tip_height_val, self.tip_height_val_widget = self._make_entry_w_units(
            DEFAULT_STR, "um", read_only=True, prefix="Current tip height:"
        )

        # Step master layout
        self.step_master_layout.addWidget(self.tip_step_val_widget)
        self.step_master_layout.addWidget(self.tip_down_btn)
        self.step_master_layout.addWidget(self.tip_up_btn)

        # Controls layout
        self.controls_layout.addWidget(self.zaber_header, 0, 0, 1, 2)
        self.controls_layout.addWidget(self.home_tip_btn, 1, 0)
        self.controls_layout.addWidget(self.home_all_btn, 1, 1)
        self.controls_layout.addWidget(self.manual_chkbx, 2, 0, 1, 2)

        self.controls_layout.addWidget(self.tip_header, 0, 2, 1, 2)
        self.controls_layout.addWidget(self.step_master_widget, 1, 2, 1, 2)
        self.controls_layout.addWidget(self.tip_height_val_widget, 2, 2, 1, 2)

        # Set columns equal width
        self.controls_layout.setColumnStretch(0, 1)
        self.controls_layout.setColumnStretch(1, 1)
        self.controls_layout.setColumnStretch(2, 1)
        self.controls_layout.setColumnStretch(3, 1)

        self.controls_layout.setAlignment(Qt.AlignCenter)

    def _load_xy_ui(self):
        """Load submodule for stepwise control of X and Y position."""
        self.xy_layout = QGridLayout()
        self.xy_widget = QWidget()
        self.xy_widget.setLayout(self.xy_layout)

        self.x_master_layout = QHBoxLayout()
        self.x_master_widget = QWidget()
        self.x_master_widget.setLayout(self.x_master_layout)

        self.y_master_layout = QHBoxLayout()
        self.y_master_widget = QWidget()
        self.y_master_widget.setLayout(self.y_master_layout)

        # X step controls
        self.x_header = self._make_header("X POSITION CONTROL")

        self.x_step_val, self.x_step_val_widget = self._make_entry_w_units(
            DEFAULT_STR, "um per step"
        )

        self.x_dec_btn = QPushButton("Step -x")
        self.x_inc_btn = QPushButton("Step +x")

        # X step master layout
        self.x_master_layout.addWidget(self.x_step_val_widget)
        self.x_master_layout.addWidget(self.x_dec_btn)
        self.x_master_layout.addWidget(self.x_inc_btn)

        # Y step controls
        self.y_header = self._make_header("Y POSITION CONTROL")

        self.y_step_val, self.y_step_val_widget = self._make_entry_w_units(
            DEFAULT_STR, "um per step"
        )

        self.y_dec_btn = QPushButton("Step -y")
        self.y_inc_btn = QPushButton("Step +y")

        # Y step master layout
        self.y_master_layout.addWidget(self.y_step_val_widget)
        self.y_master_layout.addWidget(self.y_dec_btn)
        self.y_master_layout.addWidget(self.y_inc_btn)

        # XY layout
        self.xy_layout.addWidget(self.x_header, 0, 0)
        self.xy_layout.addWidget(self.x_master_widget, 1, 0)
        self.xy_layout.addWidget(self.y_header, 0, 1)
        self.xy_layout.addWidget(self.y_master_widget, 1, 1)

    def _load_heights_ui(self):
        """Load submodule containing settable ink and print height."""
        self.heights_layout = QGridLayout()
        self.heights_widget = QWidget()
        self.heights_widget.setLayout(self.heights_layout)

        # Tip height settings
        self.ink_h_lbl = self._make_header("INK HEIGHT")
        self.print_h_lbl = self._make_header("PRINT HEIGHT")

        self.ink_h_goer = QPushButton("Go to ink height")
        self.print_h_goer = QPushButton("Go to print height")

        self.ink_h_setter = QPushButton("Set ink height here")
        self.print_h_setter = QPushButton("Set print height here")

        # Format setters
        self._format_setter_btn(self.ink_h_setter)
        self._format_setter_btn(self.print_h_setter)

        self.ink_h_val, self.ink_h_val_widget = self._make_entry_w_units(
            DEFAULT_STR,
            "um",
            read_only=True,
            prefix="Current ink height:",
        )
        self.print_h_val, self.print_h_val_widget = self._make_entry_w_units(
            DEFAULT_STR,
            "um",
            read_only=True,
            prefix="Current print height:",
        )

        # Heights layout
        self.heights_layout.addWidget(self.ink_h_lbl, 4, 0, 1, 2)
        self.heights_layout.addWidget(self.print_h_lbl, 4, 2, 1, 2)

        self.heights_layout.addWidget(self.ink_h_goer, 5, 0)
        self.heights_layout.addWidget(self.print_h_goer, 5, 2)

        self.heights_layout.addWidget(self.ink_h_setter, 5, 1)
        self.heights_layout.addWidget(self.print_h_setter, 5, 3)

        self.heights_layout.addWidget(self.ink_h_val_widget, 6, 0, 1, 2)
        self.heights_layout.addWidget(self.print_h_val_widget, 6, 2, 1, 2)

    def _load_plate_ui(self):
        """Load submodule containing ink and print plate interface."""
        self.plate_layout = QGridLayout()
        self.plate_widget = QWidget()
        self.plate_widget.setLayout(self.plate_layout)

        # Ink plate settings
        self.ink_plate_header = self._make_header("INK PLATE")

        self.ink_calib_btn = QPushButton("Calibrate plate")
        self.ink_calib_saver = QPushButton("Save calibration")
        self.ink_plate_menu = QComboBox()

        self.ink_well_goer = QPushButton("Go to well")
        self.ink_well_letter_menu = QComboBox()
        self.ink_well_number_menu = QComboBox()

        # Print plate settings
        self.print_plate_header = self._make_header("PRINT PLATE")

        self.print_calib_btn = QPushButton("Calibrate plate")
        self.print_calib_saver = QPushButton("Save calibration")
        self.print_plate_menu = QComboBox()

        self.print_well_goer = QPushButton("Go to well")
        self.print_well_letter_menu = QComboBox()
        self.print_well_number_menu = QComboBox()

        # Format "setters"
        self._format_setter_btn(self.ink_calib_btn)
        self._format_setter_btn(self.ink_calib_saver)
        self._format_setter_btn(self.print_calib_btn)
        self._format_setter_btn(self.print_calib_saver)

        # Layout
        self.plate_layout.addWidget(self.ink_plate_header, 0, 0, 1, 3)

        self.plate_layout.addWidget(self.ink_plate_menu, 1, 0)
        self.plate_layout.addWidget(self.ink_calib_btn, 1, 1)
        self.plate_layout.addWidget(self.ink_calib_saver, 1, 2)

        self.plate_layout.addWidget(self.ink_well_goer, 2, 2)
        self.plate_layout.addWidget(self.ink_well_letter_menu, 2, 0)
        self.plate_layout.addWidget(self.ink_well_number_menu, 2, 1)

        self.plate_layout.addWidget(self.print_plate_header, 3, 0, 1, 3)

        self.plate_layout.addWidget(self.print_plate_menu, 4, 0)
        self.plate_layout.addWidget(self.print_calib_btn, 4, 1)
        self.plate_layout.addWidget(self.print_calib_saver, 4, 2)

        self.plate_layout.addWidget(self.print_well_goer, 5, 2)
        self.plate_layout.addWidget(self.print_well_letter_menu, 5, 0)
        self.plate_layout.addWidget(self.print_well_number_menu, 5, 1)

    def _load_piezo_and_focus_ui(self):
        """Load submodule containing piezo controls and focus stage interface."""
        self.hwtrack_layout = QGridLayout()
        self.hwtrack_widget = QWidget()
        self.hwtrack_widget.setLayout(self.hwtrack_layout)

        self.piezo_layout = QGridLayout()
        self.piezo_widget = QWidget()
        self.piezo_widget.setLayout(self.piezo_layout)

        self.focus_btn_layout = QHBoxLayout()
        self.focus_btn_widget = QWidget()
        self.focus_btn_widget.setLayout(self.focus_btn_layout)

        # Piezo settings
        self.piezo_header = self._make_header(
            f"PIEZO ACTUATOR, 0-{DEFAULT_MAX_PIEZO_POS} um"
        )

        self.piezo_velocity_lbl = QLabel("Velocity (set 0 for max)")
        self.piezo_velocity_val = QLineEdit(DEFAULT_STR)
        self.piezo_velocity_units = QLabel("um / s")

        self.piezo_setter_lbl = QLabel("Set position")
        self.piezo_setter_val = QLineEdit(DEFAULT_STR)
        self.piezo_setter_units = QLabel("um")

        self.piezo_readout_lbl = QLabel("Current position")
        self.piezo_readout_val = QLineEdit(DEFAULT_STR)
        self.piezo_readout_units = QLabel("um")

        self._format_read_only(self.piezo_readout_val)

        # Piezo layout
        # NOTE: Use grid instead of _make_entry_w_units to standardize textbox size
        self.piezo_layout.addWidget(self.piezo_velocity_lbl, 1, 0)
        self.piezo_layout.addWidget(self.piezo_velocity_val, 1, 1)
        self.piezo_layout.addWidget(self.piezo_velocity_units, 1, 2)

        self.piezo_layout.addWidget(self.piezo_setter_lbl, 2, 0)
        self.piezo_layout.addWidget(self.piezo_setter_val, 2, 1)
        self.piezo_layout.addWidget(self.piezo_setter_units, 2, 2)

        self.piezo_layout.addWidget(self.piezo_readout_lbl, 3, 0)
        self.piezo_layout.addWidget(self.piezo_readout_val, 3, 1)
        self.piezo_layout.addWidget(self.piezo_readout_units, 3, 2)

        self.hwtrack_layout.addWidget(self.piezo_header, 0, 2, 1, 1)
        self.hwtrack_layout.addWidget(self.piezo_widget, 1, 2, 2, 1)

        # Focus control
        self.focus_header = self._make_header("FOCUS STAGE")

        self.focus_pos_val, self.focus_pos_widget = self._make_entry_w_units(
            DEFAULT_STR,
            "um",
            read_only=True,
            prefix="Focus position relative to zero:",
        )

        self.focus_zero_goer = QPushButton("Go to zero")
        self.focus_zero_setter = QPushButton("Set zero here")

        # Format setter
        self._format_setter_btn(self.focus_zero_setter)

        # Layout
        self.hwtrack_layout.addWidget(self.focus_header, 0, 0)

        self.hwtrack_layout.addWidget(self.focus_pos_widget, 1, 0)
        self.hwtrack_layout.addWidget(self.focus_btn_widget, 2, 0)

        self.focus_btn_layout.addWidget(self.focus_zero_goer)
        self.focus_btn_layout.addWidget(self.focus_zero_setter)

    def _load_valve_ui(self):
        """Load submodule containing valve controls."""
        self.valve_layout = QGridLayout()
        self.valve_widget = QWidget()
        self.valve_widget.setLayout(self.valve_layout)

        # Piezo valve switch
        self.piezo_valve_header = self._make_header("PIEZO VALVE (Ctrl+2)")
        self.piezo_off_btn = self._make_valve_btn("Closed")
        self.piezo_on_btn = self._make_valve_btn("Open")

        # Vacuum valve switch
        self.vacuum_valve_header = self._make_header("SELECT SOURCE (Crtl+1)")
        self.vacuum_off_btn = self._make_valve_btn(
            "Syringe" if USING_SYRINGE else "Pressure (off on start up)"
        )
        self.vacuum_on_btn = self._make_valve_btn("Vacuum")

        # Layout
        self.valve_layout.addWidget(self.vacuum_valve_header, 0, 0, 1, 2)
        self.valve_layout.addWidget(self.vacuum_off_btn, 1, 0)
        self.valve_layout.addWidget(self.vacuum_on_btn, 1, 1)

        self.valve_layout.addWidget(self.piezo_valve_header, 0, 2, 1, 2)
        self.valve_layout.addWidget(self.piezo_off_btn, 1, 2)
        self.valve_layout.addWidget(self.piezo_on_btn, 1, 3)

    def _load_liveview_ui(self):
        """Load submodule containing AVT camera preview."""
        # Set up liveview layout + widget
        self.liveview_layout = QGridLayout()
        self.liveview_widget = QWidget()
        self.liveview_widget.setLayout(self.liveview_layout)

        # Populate liveview tab
        self.liveview_img = QLabel()

        self.liveview_img.setAlignment(Qt.AlignCenter)
        self.liveview_img.setMinimumSize(MIN_IMG_DIM, MIN_IMG_DIM)

        self.liveview_layout.addWidget(self.liveview_img, 0, 0)

        # Crosshairs overlay
        self._draw_crosshairs()

        self.crosshairs_btn = QPushButton("Toggle crosshairs")
        self.crosshairs_btn.clicked.connect(self.toggle_crosshairs)

        # # X overlay
        # self._draw_x()

        self.toggle_cam = QPushButton("Toggle camera ON/OFF")

        self.liveview_layout.addWidget(self.crosshairs_btn, 1, 0)
        self.liveview_layout.addWidget(self.toggle_cam, 2, 0)

    def _load_dino_ui(self):
        """Load submodule containing Dino camera preview."""
        # Set up liveview layout + widget
        self.dino_layout = QGridLayout()
        self.dino_widget = QWidget()
        self.dino_widget.setLayout(self.dino_layout)

        # Populate liveview tab
        self.dino_img = QLabel()

        self.dino_img.setAlignment(Qt.AlignCenter)
        self.dino_img.setMinimumSize(MIN_IMG_DIM, MIN_IMG_DIM)

        self.dino_layout.addWidget(self.dino_img, 0, 0)

        self.dino_leds_btn = QPushButton("Toggle LEDs")
        self.dino_layout.addWidget(self.dino_leds_btn, 1, 0)

    def _load_capture_ui(self):
        """Load submodule containing pic/video capture interface."""
        # General layout
        self.capture_layout = QGridLayout()
        self.capture_widget = QWidget()
        self.capture_widget.setLayout(self.capture_layout)

        # Capture pic/vid buttons
        self.capture_btns_layout = QHBoxLayout()
        self.capture_btns_widget = QWidget()
        self.capture_btns_widget.setLayout(self.capture_btns_layout)

        self.capture_header = self._make_header("RECORD LIVEVIEWER")
        self.capture_dir_val, self.capture_dir_widget = self._make_entry_w_units(
            "",
            "",
            prefix="Save to directory:",
        )
        self.capture_suffix_val, self.capture_prefix_widget = self._make_entry_w_units(
            "",
            "",
            prefix="File prefix:",
        )

        self.capture_dir_lbl = QLabel("Save to directory:")
        self.capture_dir_val = QLineEdit("")
        self.capture_suffix_lbl = QLabel("File suffix:")
        self.capture_suffix_val = QLineEdit("")

        self.capture_vid_btn = QPushButton("Start video")
        self.capture_pic_btn = QPushButton("Take snapshot")

        # Buttons need separate QHBox instead of QGrid so they are evenly sized
        self.capture_btns_layout.addWidget(self.capture_pic_btn)
        self.capture_btns_layout.addWidget(self.capture_vid_btn)

        self.capture_layout.addWidget(self.capture_header, 0, 0, 1, 2)
        self.capture_layout.addWidget(self.capture_dir_lbl, 1, 0)
        self.capture_layout.addWidget(self.capture_dir_val, 1, 1)
        self.capture_layout.addWidget(self.capture_suffix_lbl, 2, 0)
        self.capture_layout.addWidget(self.capture_suffix_val, 2, 1)
        self.capture_layout.addWidget(self.capture_btns_widget, 3, 0, 1, 2)

    def _load_scripts_ui(self):
        """Load submodule containing script interface."""
        self.terminal_val = QPlainTextEdit("")

        self.scripts_layout = QGridLayout()
        self.scripts_widget = QWidget()
        self.scripts_widget.setLayout(self.scripts_layout)

        self.scripts_lbl = self._make_header("SCRIPTS")
        self.scripts_menu = QComboBox()
        self.scripts_run_btn = QPushButton("Run")
        self.scripts_stop_btn = QPushButton("Stop")

        self.scripts_layout.addWidget(self.scripts_lbl, 0, 0)
        self.scripts_layout.addWidget(self.scripts_menu, 1, 0)
        self.scripts_layout.addWidget(self.scripts_run_btn, 2, 0)
        self.scripts_layout.addWidget(self.scripts_stop_btn, 3, 0)

    def _format_read_only(self, txtbox: QLineEdit):
        """Grey out all read only QLineEdits for visual clarity.

        Args:
            txtbox: QLineEdit textbox to be formatted
        """
        txtbox.setReadOnly(True)
        txtbox.setStyleSheet("background-color: #f0f0f0;")

    def _format_setter_btn(self, btn: QPushButton):
        """Make setter buttons blue for visual distinction from goer/doer buttons.

        Args:
            btn: Button to be formatted
        """
        font = btn.font()
        font.setWeight(63)
        btn.setFont(font)

        btn.setStyleSheet("color: #1F8CFF;")

    def _make_header(self, lbl: str) -> QLabel:
        """Return a standardized and formatted header for submodules."""
        # Pick height header
        header = QLabel(f"<b>{lbl}</b>")
        header.setStyleSheet("border: 1px solid black")
        header.setAlignment(Qt.AlignCenter)
        header.setFixedHeight(25)

        return header

    def _make_entry_w_units(
        self, lbl: str, units: str, read_only: bool = False, prefix: str | None = None
    ) -> tuple[QLineEdit, QWidget]:
        """Make a standardized widget with an entry box, units, and optional descriptor.

        Returns widget and QLineEdit entry box.

        Args:
            lbl:       Initial text in entry box
            units:     Units for entry, displayed to the right of entry box
            read_only: If True, entry box is read only
                       If False, entry box can be edited
            prefix:    Optional descriptor, displayed to the left of entry box
        """
        val = QLineEdit(lbl)
        if read_only:
            self._format_read_only(val)

        unit_lbl = QLabel(units)

        layout = QHBoxLayout()
        widget = QWidget()
        widget.setLayout(layout)
        # widget.setFixedWidth(500)

        if prefix:
            prefix_lbl = QLabel(prefix)
            layout.addWidget(prefix_lbl)

        layout.addWidget(val)
        layout.addWidget(unit_lbl)

        return val, widget

    def _make_valve_btn(self, lbl: str) -> QPushButton:
        """Make a standardized button with colors indicating valve control status.

        Args:
            lbl: Button text
        """
        btn = QPushButton(lbl)
        btn.setStyleSheet(
            """
            QPushButton:disabled {
                background-color: lightgreen;
                color: black;
            }
            QPushButton:enabled {
                background-color: white;
                color: black;
            }
        """
        )

        return btn

    def _make_validator(self, decimals: int) -> QDoubleValidator:
        """Validator truncates numerical input to specified decimal places.

        Args:
            decimals: Number of allowed decimal places
        """
        return QDoubleValidator(-float("inf"), float("inf"), decimals, self)

    def _clamp_pair(
        self, lineedit: QLineEdit, ceiling: QDoubleValidator, decimals: int
    ):
        """Clamp numerical input to fall within designated range.

        Takes in a ceiling but not a floor, because the floor is always assumed to be 0.

        Args:
            lineedit: QLineEdit taking input
            ceiling:  Maximum allowable numerical value
            decimals: Number of allowed decimal places
        """
        txt = lineedit.text()
        if txt:
            val = float(txt)
            if val < 0.0:
                lineedit.setText("0.00")
            elif val > ceiling:
                # Specify decimal points to standardize overriding input (otherwise may be int or float)
                lineedit.setText(f"{ceiling:.{decimals}f}")

    def clamp_inputs(
        self,
        tip_step: float = INF_FLOAT,
        piezo_pos: float = INF_FLOAT,
        piezo_vel: float = INF_FLOAT,
    ):
        """Configure clamps and validators for all numerical inputs that need it.

        Args:
            tip_step: Ceiling for tip step input
            piezo_pos: Ceiling for piezo position input
            piezo_vel: Ceiling for piezo velocity input
        """
        ceilings = [
            # Format: [QLineEdit, ceiling value, allowed decimal places]
            [self.tip_step_val, tip_step, 1],
            [self.piezo_setter_val, piezo_pos, DEFAULT_DECIMALS],
            [self.piezo_velocity_val, piezo_vel, DEFAULT_DECIMALS],
        ]

        for specs in ceilings:
            specs[0].setValidator(self._make_validator(specs[2]))

            handler = partial(self._clamp_pair, specs[0], specs[1], specs[2])
            specs[0].editingFinished.connect(handler)

    def populate_plates(self, plates: list[str]):
        """Populate all plate formats in dropdown menus.

        Includes all formats that have matching files in both:
            biop/hardware/plates/templates/
            biop/hardware/plates/configs/local/
        """
        self.ink_plate_menu.addItems(plates)
        self.print_plate_menu.addItems(plates)

        self.ink_plate_menu.setCurrentIndex(0)
        self.print_plate_menu.setCurrentIndex(0)

    def split_well_ids(self, wells: list[str]) -> tuple[str, str]:
        """Split well IDs into letters and numbers.

        Used to populate separate dropdowns for well col (number) vs row (letter).
        """
        segments = [re.split(r"(\d+)", well) for well in wells]
        letters = natsorted(list({seg[0] for seg in segments}))
        numbers = natsorted(list({seg[1] for seg in segments}))
        return letters, numbers

    def populate_ink_wells(self, wells: list[str]):
        """Populate all well IDs in inkplate dropdown menu."""
        letters, numbers = self.split_well_ids(wells)

        self.ink_well_letter_menu.clear()
        self.ink_well_letter_menu.addItems(letters)
        self.ink_well_letter_menu.setCurrentIndex(0)

        self.ink_well_number_menu.clear()
        self.ink_well_number_menu.addItems(numbers)
        self.ink_well_number_menu.setCurrentIndex(0)

    def populate_print_wells(self, wells: list[str]):
        """Populate all well IDs in printplate dropdown menu."""
        letters, numbers = self.split_well_ids(wells)

        self.print_well_letter_menu.clear()
        self.print_well_letter_menu.addItems(letters)
        self.print_well_letter_menu.setCurrentIndex(0)

        self.print_well_number_menu.clear()
        self.print_well_number_menu.addItems(numbers)
        self.print_well_number_menu.setCurrentIndex(0)

    def _populate_scripts(self):
        """Populate all scripts in dropdown menu.

        Includes all files present in biop/scripts/.
        """
        self.scripts = {
            str(s.name): s
            for s in (Path(__file__).parent.parent / "scripts").glob("*.py")
        }

        self.scripts_menu.addItems(self.scripts)

    def _draw_x(self):
        """Draw X to be displayed over AVT camera preview.

        Used to indicate camera is OFF.
        """
        self.x_img = QLabel()
        self.x_img.setGeometry(self.liveview_img.geometry())

        w = self.liveview_img.pixmap().width()
        h = self.liveview_img.pixmap().height()

        # Set pixmap size and background
        pixmap = QPixmap(w, h)
        pixmap.fill(Qt.transparent)
        pixmap.scaled(self.liveview_img.size(), Qt.KeepAspectRatio)

        # Setup painter and pen
        painter = QPainter(pixmap)
        pen = QPen(Qt.yellow, 5)
        painter.setPen(pen)

        # Draw X
        painter.drawLine(0, 0, w, h)
        painter.drawLine(w, 0, 0, h)

        painter.end()

        # Add to widget
        self.x_img.setPixmap(pixmap)
        self.x_img.setAlignment(Qt.AlignCenter)

        self.liveview_layout.addWidget(self.x_img, 0, 0)

    def _draw_crosshairs(self):
        """Draw crosshairs to be displayed over AVT camera preview.

        Used for alignment/centering pipette tip in FOV.
        """
        self.crosshairs_img = QLabel()
        self.crosshairs_img.setGeometry(self.liveview_img.geometry())

        # Set pixmap size and background
        size = 80
        radius = size // 4
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)

        # Setup painter and pen
        painter = QPainter(pixmap)
        pen = QPen(Qt.red, 1)
        painter.setPen(pen)

        # Draw crosshairs
        center = size // 2
        painter.drawLine(center, 0, center, size)
        painter.drawLine(0, center, size, center)
        painter.drawEllipse(QRect(center - radius, center - radius, center, center))

        painter.end()

        # Add to widget
        self.crosshairs_img.setPixmap(pixmap)
        self.crosshairs_img.setAlignment(Qt.AlignCenter)

        self.liveview_layout.addWidget(self.crosshairs_img, 0, 0)

    def toggle_crosshairs(self):
        """Toggle crosshairs ON/OFF over AVT camera preview."""
        if self.crosshairs_img.isVisible():
            self.crosshairs_img.hide()
        else:
            self.crosshairs_img.show()

    def show_crosshairs(self):
        """Display crosshairs over AVT camera preview."""
        self.crosshairs_img.show()

    def _load_hotkeys(self):
        """Create hotkeys."""

        # Valve control
        self.piezo_hotkey = QShortcut(QKeySequence("Ctrl+2"), self)
        self.vacuum_hotkey = QShortcut(QKeySequence("Ctrl+1"), self)

        # Liveviewer
        self.liveview_hotkey = QShortcut(QKeySequence("L"), self)
        self.dino_hotkey = QShortcut(QKeySequence("Ctrl+L"), self)

        # Homing stages
        self.home_tip_hotkey = QShortcut(QKeySequence("H"), self)
        self.home_all_hotkey = QShortcut(QKeySequence("Ctrl+H"), self)

    def update_piezo_valve(self, on: bool):
        """Update piezo valve buttons to reflect valve state."""
        self.piezo_off_btn.setEnabled(on)
        self.piezo_on_btn.setEnabled(not on)

    def update_vacuum_valve(self, on: bool):
        """Update vacuum valve buttons to reflect valve state."""
        self.vacuum_off_btn.setEnabled(on)
        self.vacuum_on_btn.setEnabled(not on)

    @pyqtSlot(np.ndarray)
    def update_img(self, img: np.ndarray[tuple[int, int], np.dtype[np.uint8]]):
        """Update AVT camera preview with new image."""
        pixmap = QPixmap.fromImage(gray2qimage(img))
        scaled_pixmap = pixmap.scaled(self.liveview_img.size(), Qt.KeepAspectRatio)
        self.liveview_img.setPixmap(scaled_pixmap)

    @pyqtSlot(np.ndarray)
    def update_dino_img(
        self, img: np.ndarray[tuple[int, int, int], np.dtype[np.uint8]]
    ):
        """Update Dino camera preview with new image."""
        pixmap = QPixmap.fromImage(array2qimage(img))
        scaled_pixmap = pixmap.scaled(self.dino_img.size(), Qt.KeepAspectRatio)
        self.dino_img.setPixmap(scaled_pixmap)

    def _run_script(self):
        """Connect 'Run' script button to functionality.

        Intended for use when testing Viewer only.
        """
        f_name = self.scripts_menu.currentText()
        f = self.scripts[f_name]

        try:
            importlib.reload(consts)
            exec(open(f).read(), globals(), locals())
        except Exception as e:
            print(e)

    def closeEvent(self, event):
        """Handle closing event.

        Emitted pyqtSignal closing enables Runner to shut off hardware.
        """
        self.closing.emit()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    gui = Viewer(2000, 2000, run_here=True)
    gui.resize_to_layout()
    gui.show()

    # Set validators
    gui.clamp_inputs(tip_step=10000, piezo_pos=26)

    # Don't show X (ie. AVT camera off indicator in preview)
    gui.x_img.hide()

    sys.exit(app.exec_())
