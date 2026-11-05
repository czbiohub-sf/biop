"""Script to standardize clearing tip post-print.

Step 4/4 for printing organoids. Run from BiOP GUI.

Parameters (`consts') are set in /scripts/constants/local/CONSTANTS.py.

Michelle Khoo 01/2026
"""

import biop.scripts.helpers.functions as helpers

importlib.reload(helpers)  # Make sure mid-run edits to helpers are loaded


# -----------------------------------------------
# Prepare to clear tip
# -----------------------------------------------

# Check wells exist in current inkplate
helpers.ink_well_exists(self, consts.slurry_well, "slurry well")

self.nav.to_home_height(wait=True)
self.nav.to_ink_well(consts.slurry_well, wait=True)

self.vc.set_idle()

self.piezo.to_pos_and_validate(consts.init_piezo_draw_pos)

logging.info("Preparing to clear tip")

self.break_check()

# -----------------------------------------------
# Purge via syringe
# -----------------------------------------------
self.vc.connect_vacuum(False)
self.vc.connect_piezo(True)

res = self.pop_popup(
    "Purge via syringe",
    (
        "Use the syringe to purge any air or cells in the pipette tip."
        "\n\nClick 'OK' when done."
    ),
)

logging.info("Purged via syringe only")

self.break_check()

# -----------------------------------------------
# Dip tip
# -----------------------------------------------
self.vc.set_idle()

self.break_check()

# Briefly dip tip in slurry well
self.nav.to_ink_height(wait=True)
sleep(consts.prime_pause)
self.nav.to_home_height(wait=True)

logging.info("Done clearing tip")
