"""Script for printing organoid bolus/tube arrays.

Step 3/4 for printing organoids. Run from BiOP GUI.

Parameters (`consts') are set in /scripts/constants/local/CONSTANTS.py.

NOTE: XY coordinates are such that TL is > than BR corner.
Set MAX_ROWS and MAX_COLS here locally, not in CONSTANTS.py.

Michelle Khoo 09/2025
"""

import numpy as np

import biop.scripts.helpers.functions as helpers

importlib.reload(helpers)  # Make sure mid-run edits to helpers are loaded


MAX_ROWS = 4
MAX_COLS = 0 # set 0 for no hard stop in this dimension

# -----------------------------------------------
# Calculate array bounds
# -----------------------------------------------
# Check if array bounds have been defined
if not (hasattr(self, "TL_bound") and hasattr(self, "BR_bound")):
    res = self.pop_popup(
        "Undefined array bounds",
        "No array bounds found, run define_array_bounds.py.",
        err=True,
    )
    raise (DoneScript)

# Check if print length fits within array bounds
bounds_width = self.TL_bound[0] - self.BR_bound[0]
bounds_height = self.TL_bound[1] - self.BR_bound[1]

if bounds_width < consts.total_print_length:
    res = self.pop_popup(
        "Array bounds too small",
        f"Cannot fit {consts.total_print_length} mm print horizontally within {bounds_width:.2f} mm wide bounds.",
        err=True,
    )
    raise (DoneScript)

# Calculate number of rows and columns that fit within array bounds
max_rows = int(np.floor((self.TL_bound[0] - self.BR_bound[1]) / consts.row_gap))
if MAX_ROWS != 0:
    max_rows = min(max_rows, MAX_ROWS) # Account for hard stop if needed

if not consts.fixed_arr:
    # Non-fixed array populates as many prints as can fit in print area, left to right then top to bottom
    max_cols = int(
        1
        + np.floor(
            (bounds_width - consts.total_print_length - consts.detachment_x_gap)
            / consts.total_col_gap
        )
    )
    if MAX_COLS != 0:
        max_cols = min(max_cols, MAX_COLS) # Account for hard stop if needed

    fixed_arr_xoffset = 0.0
    fixed_arr_yoffset = 0.0
else:
    # Fixed array prints user-defined number of rows/cols, centered in print area
    # Position is centered (ie. symmetric), so detachment_x_gap buffer is required on both sides
    max_cols = int(
        1
        + np.floor(
            (bounds_width - consts.total_print_length - (2 * consts.detachment_x_gap))
            / consts.total_col_gap
        )
    )

    if max_rows < consts.fixed_rows or max_cols < consts.fixed_cols:
        res = self.pop_popup(
            "Array bounds too small",
            f"Array bounds can only fit {max_rows} x {max_cols} rows/columns, but a fixed array of {consts.fixed_rows} x {consts.fixed_cols} rows/columns was set.",
            err=True,
        )
        raise (DoneScript)

    # Cap max rows and max columns to match fixed array dimensions
    max_rows = int(consts.fixed_rows)
    max_cols = int(consts.fixed_cols)

    # Set offset to center boluses/tubes if fixed array is selected
    fixed_arr_yoffset = (bounds_height - ((consts.fixed_rows - 1) * consts.row_gap)) / 2

    if consts.shape == consts.BOLUS:
        fixed_arr_xoffset = (
            bounds_width - ((consts.fixed_cols - 1) * consts.total_col_gap)
        ) / 2
    else:
        fixed_arr_xoffset = (
            bounds_width
            - (consts.fixed_cols - 1) * consts.total_col_gap
            - consts.tube_print_length
        ) / 2

max_arr_size = int(max_rows * max_cols)

# -----------------------------------------------
# Prepare to print
# -----------------------------------------------
current_pos = self.piezo.get_set_pos()
min_init_pos = consts.init_piezo_draw_pos - consts.expel_step

# Check that piezo position is valid
if current_pos > min_init_pos:
    res = self.pop_popup(
        "Invalid piezo position",
        (
            f"Full piezo step cannot be executed from current position ({current_pos:.2f} um). "
            f"Viable position is <= {min_init_pos:.2f} um. "
        ),
    )
    raise (DoneScript)

# Check that fluidizing can be executed
fluidizing_amplitude = consts.fluidizing_peak2peak / 2.0
if consts.fluidize_print and current_pos - fluidizing_amplitude < 0.0:
    res = self.pop_popup(
        "Invalid piezo position",
        (
            f"Fluidizing profile with {fluidizing_amplitude:.2f} um amplitude cannot be executed from current position ({current_pos:.2f} um). "
            f"Viable initial position is >= {fluidizing_amplitude:.2f} um. "
        ),
        err=True,
    )
    raise (DoneScript)

# Set piezo speed
self.piezo.set_velocity(consts.expel_speed)

# Close piezo valve
self.vc.set_idle()

logging.info("Preparing to print array")

# Home hardware
self.nav.to_home_height(wait=True)

self.break_check()

# -----------------------------------------------
# Process each well
# -----------------------------------------------

# first_print = True
first_print = False # To skip fluidizing
shape = "bolus" if consts.shape == consts.BOLUS else "tube"

try:
    for well_row_idx in range(consts.multiwell_row_span):
        for well_col_idx in range(consts.multiwell_col_span):
            well_col_offset = (
                well_col_idx + consts.well_col_skip
            ) * self.nav.printplate.well_gaps[1]
            well_row_offset = (
                well_row_idx + consts.well_row_skip
            ) * self.nav.printplate.well_gaps[0]

            total_xoffset = well_col_offset + fixed_arr_xoffset + consts.array_x_offset
            total_yoffset = well_row_offset + fixed_arr_yoffset + consts.array_y_offset

            # -----------------------------------------------
            # Set array size
            # -----------------------------------------------
            current_piezo_pos = self.piezo.get_set_pos()

            max_steps = 1 + np.floor(
                (
                    consts.final_expel_pos
                    - current_piezo_pos
                    - consts.fluidizing_expel_step
                )
                / consts.expel_step
            )

            # Cap array size based on array bounds vs. remaining piezo steps
            max_arr_idx = int(min(max_arr_size, max_steps))

            if max_steps < 1:
                logging.warning(
                    f"No slurry left to expel based on current piezo position ({current_piezo_pos} um)"
                )
                raise (ExitLoop)

            # -----------------------------------------------
            # Set array positions
            # -----------------------------------------------

            arr_idx = 0
            locs = []

            try:
                for row_idx in range(max_rows):
                    for col_idx in range(max_cols):
                        xpos = self.TL_bound[0] - (
                            (col_idx * consts.total_col_gap) + total_xoffset
                        )
                        ypos = self.TL_bound[1] - (
                            (row_idx * consts.row_gap) + total_yoffset
                        )

                        locs.append([xpos, ypos, f"R{row_idx}C{col_idx}"])

                        arr_idx += 1
                        if arr_idx == max_arr_idx:
                            raise (ExitLoop)

            except ExitLoop:
                # Catch break from multiple loops
                pass

            # -----------------------------------------------
            # Set piezo positions
            # -----------------------------------------------

            # Define piezo expel steps
            if first_print and consts.fluidizing_bolus:
                first_expel_pos = [current_piezo_pos + consts.fluidizing_expel_step]
                other_expel_pos = [
                    first_expel_pos[0] + (consts.expel_step * i)
                    for i in range(1, max_arr_idx)
                ]
                all_expel_pos = first_expel_pos + other_expel_pos
            else:
                all_expel_pos = [
                    current_piezo_pos + (consts.expel_step * i)
                    for i in range(1, max_arr_idx + 1)
                ]

            # -----------------------------------------------
            # Print array
            # -----------------------------------------------
            for arr_idx in range(max_arr_idx):
                self.break_check()

                logging.info(
                    f"Print {shape} {locs[arr_idx][2]} ({arr_idx + 1}/{max_arr_idx}) in well R{well_row_idx}C{well_col_idx}"
                )

                # Move to pre-print position
                self.nav.zc.move_arm("x", locs[arr_idx][0], wait=True)
                self.nav.zc.move_arm("y", locs[arr_idx][1], wait=True)

                if not first_print:
                    if arr_idx == 0:
                        current_pos = current_piezo_pos
                    else:
                        current_pos = all_expel_pos[arr_idx-1]
    
                helpers.print_here(
                    self,
                    consts,
                    current_pos,
                    all_expel_pos[arr_idx],
                    first_print=(first_print and consts.fluidizing_bolus),
                )

                first_print = False

            # Move tip home between each well
            self.nav.to_home_height(wait=True)

except ExitLoop:
    # Catch break from multiple loops
    pass