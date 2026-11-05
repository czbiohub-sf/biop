import logging
import numpy as np
import json

from pathlib import Path
from enum import Enum
from natsort import natsorted

from PyQt5.QtCore import pyqtSignal, QObject


# Raise exception for division by zero, etc.
np.seterr(all="raise")


class PlateContent(Enum):
    """Enum designator for type of plate."""

    INK = 1
    PRINT = 2


class PlateHandler:
    """Load and handle all available plate formats."""

    def __init__(self):
        """Load all available plate formats."""
        config_dir = Path(__file__).parent / "configs" / "local"
        template_dir = Path(__file__).parent / "templates"

        valid_files = self.validate_files(template_dir, config_dir)
        self.plates = {f: self.load_template(template_dir / f) for f in valid_files}

    def validate_files(self, template_dir: Path, config_dir: Path) -> list[str]:
        """Return all plates with required files.

        Valid plates require the following .json files:
            - Local config in /plates/local/
                    Copy default config in /plates/default/
                    into local folder
            - Template file in /plates/templates/
                    Generate template file with template_generator.py

        Note that both files must have matching filenames for each plate.
        See plates/README.md for more info.

        Args:
            template_dir: Path to templates folder
            config_dir:   Path to local configs folder
        """
        config_files = [pth.name for pth in config_dir.iterdir()]
        template_files = [pth.name for pth in template_dir.iterdir()]

        # Find configs without templates and vice versa
        missing = {
            f
            for f in (set(config_files).symmetric_difference(set(template_files)))
            if f != ".gitkeep"
        }
        if missing:
            print(
                "Warning! Some plates have a template but no matching local config, or vice versa. "
                f"The following plate(s) will not show up in GUI: {missing}\n"
            )

        return list(set(config_files).intersection(set(template_files)))

    def load_template(self, template_file: str) -> dict:
        """Load a given plate template from .json file.

        Args:
            template: Plate template filename, eg. '6well.json'
        """
        with open(template_file, "r") as f:
            return json.load(f)

    def list_filenames(self) -> list[str]:
        """Return natsorted list of plate files."""
        return natsorted(list(self.plates))


class Plate(QObject):
    """Holds all plate metadata including well positions and calibrations."""

    # PyQt signals mirror activity in GUI
    update_wells = pyqtSignal(list)

    def __init__(self, template_file: str, content: PlateContent):
        """Loads all plate metadata and previous calibrations.

        Args:
            template_file: Plate template filename, eg. '6well.json'
            content:       Ink vs print plate identifier, eg. PlateContent.INK
                           See PlateContent class above.
        """
        super().__init__()

        self.plate_file = template_file

        with open(self.get_template_path(), "r") as f:
            metadata = json.load(f)
        self.load_current_config()

        self.plate_name = metadata["name"]
        self.plate_content = f"{content.name.lower()}plate"

        self.well_ids = metadata["wells"]["names"]
        self.relative_well_coords = -np.array(metadata["wells"]["coords_um"]).reshape(
            -1, 2
        )

        self.TL_well = np.array(self.config[self.plate_content]["TL"])
        self.BR_well = np.array(self.config[self.plate_content]["BR"])

        self.well_gaps = [metadata["wells"]["xgap_um"], metadata["wells"]["ygap_um"]]

        # Load default plate position
        self.calibrate()

        # Update well dropdown
        self.update_wells.emit(self.well_ids)

    def load_current_config(self):
        """Load current local config for calibration."""
        with open(self.get_config_path(), "r") as f:
            self.config = json.load(f)

    def get_config_path(self) -> Path:
        """Return full path to local config file."""
        file = Path(__file__).parent / "configs" / "local" / self.plate_file
        if file.exists():
            return file

        raise (
            FileNotFoundError(
                f"No local (untracked in Git) {self.plate_file} config file in {file.parent}"
                "Copy default version (tracked in Git) from configs\\default\\"
            )
        )

    def get_template_path(self) -> Path:
        """Return full path to local template file."""
        file = Path(__file__).parent / "templates" / self.plate_file
        if file.exists():
            return file

        raise (FileNotFoundError(f"No {self.plate_file} config file in {file.parent}"))

    def calibrate(
        self,
        TL: np.ndarray[tuple[int], np.dtype[np.float64]] = None,
        BR: np.ndarray[tuple[int], np.dtype[np.float64]] = None,
    ):
        """Calibrates well positions based on top left and bottom right corner.

        Accounts for:
        - XY offset
        - Rotation
        - Scaling

        Assumes all units are in microns (as set in hardware/zaber_controller.py)
        and that TL/BR position correspond to center of TL/BR well.

        Args:
            TL: Coordinates to top left corner
                If None, use preloaded TL_well position
                If not None, update TL_well position and use this for calib
            BR: Coordinates to top left corner
                If None, use preloaded BR_well position
                If not None, update BR_well position and use this for calib
        """
        if TL is not None:
            self.TL_well = np.array(TL)
        if BR is not None:
            self.BR_well = np.array(BR)

        # Compute offset by comparing expected rel pos [um] with actual rel pos [um]
        vector_actual = self.BR_well - self.TL_well
        vector_expected = self.get_furthest_pos()

        # Compute rotation transformation
        def calc_theta(vector):
            return np.arctan(vector[1] / vector[0])

        theta_diff = calc_theta(vector_actual) - calc_theta(vector_expected)
        theta_transform = np.array(
            [
                [np.cos(theta_diff), np.sin(theta_diff)],
                [-np.sin(theta_diff), np.cos(theta_diff)],
            ]
        )

        # Compute scaling transformation
        scale = np.sqrt(
            (vector_actual[1] ** 2 + vector_actual[0] ** 2)
            / (vector_expected[1] ** 2 + vector_expected[0] ** 2)
        )
        scale_transform = np.array([[scale, 0], [0, scale]])

        # Compute total transformation
        transform = np.dot(theta_transform, scale_transform)
        logging.info(f"Calibrated {self.plate_content.lower()} as {self.plate_name}")
        logging.debug(f"Computed transform matrix = {transform}")

        self.calibrated_well_coords = (
            np.matmul(self.relative_well_coords, transform) + self.TL_well
        )

    def save(self):
        """Save calibration so it can be reloaded across runs."""
        # Reload calibration in case it was updated by the other well plate
        self.load_current_config()

        # Overwrite well plate of interest only
        self.config[self.plate_content] = {
            "TL": self.TL_well.tolist(),
            "BR": self.BR_well.tolist(),
        }

        # Save to file
        savefile = self.get_config_path()
        with open(savefile, "w") as f:
            json.dump(self.config, f, indent=4)

        logging.info(f"Saved {self.plate_name} plate calibration to {savefile}")

    def get_furthest_pos(self) -> np.ndarray[tuple[int], np.dtype[np.float64]]:
        """Get distance from bottom right (BR) well to top left (TL) well.

        Useful for plate calibrations, which use TL and BR corner as calibration
        points.
        """
        return np.min(self.relative_well_coords, axis=0)  # values are negative!

    def get_well_pos(
        self, id: str, relative: bool = False
    ) -> np.ndarray[tuple[int], np.dtype[np.float64]]:
        """Get XY coordinates for a given well in the plate.

        Args:
            id:        Well ID, must be zero padded
                       Valid:   'A01'
                       Invalid: 'A1'
            relative:  If True, assumes well A01 is at [0, 0]
                       If False, returns absolute coordinates with calibrated transform applied
        """
        if self.well_exists(id):
            if relative:
                return self.relative_well_coords[self.well_ids.index(id)]
            else:
                return self.calibrated_well_coords[self.well_ids.index(id)]

        raise ValueError(f"Well {id} does not exist in {self.plate_name}")

    def well_exists(self, id: str) -> bool:
        """Check if well ID exists in the plate.

        Args:
            id:     Well ID, must be zero padded
                    Valid:   'A01'
                    Invalid: 'A1'
        """
        return id in self.well_ids

    def get_plate_format(self) -> str:
        """Get plate format name."""
        return self.plate_name


if __name__ == "__main__":
    PH = PlateHandler()
    p = Plate("6well.json", PlateContent.INK)
