"""Script for printing singular organoid bolus/tube.

Step 3/4 for printing organoids. Run from BiOP GUI.

Parameters (`consts') are set in /scripts/constants/local/CONSTANTS.py.

Michelle Khoo 09/2025
"""


import biop.scripts.helpers.functions as helpers

importlib.reload(helpers)  # Make sure mid-run edits to helpers are loaded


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
            f"Viable initial position is <= {min_init_pos:.2f} um. "
        ),
        err=True,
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

# Close piezo valve
self.vc.set_idle()

logging.info("Preparing to print once")

# Home hardware
self.nav.to_home_height(wait=True)

self.break_check()

# -----------------------------------------------
# Print once
# -----------------------------------------------
expel_pos = current_pos + consts.expel_step

helpers.print_here(self, consts, current_pos, expel_pos, once_only=True)
