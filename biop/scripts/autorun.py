"""Script for full automated, multi-condition loading and printing.

Step 1/1 for autorun workflow, including ink loading, printing, and tip clearing.

Parameters (`consts') are set in /scripts/helpers/local/CONSTANTS.py, but can
be overwritten within the script to change print/load conditions

Michelle Khoo 04/2026

Updated 09/2026 by Michelle Khoo + Austin Graham
"""

from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent.parent / 'scripts'


def clear_tip(self):
    """Clear tip between prints.
    
    Derived from script clear_tip.py, but simplified for autorun use case."""
    # Reset hardware
    self.nav.to_home_height(wait=True)
    self.nav.to_ink_well(consts.slurry_well, wait=True)
    self.vc.set_idle()

    logging.info("Clearing tip")
    self.break_check()

    # Purge remaining ink
    self.piezo.to_pos_and_validate(consts.init_piezo_draw_pos)
    self.break_check()

    # Briefly dip tip in slurry well
    self.nav.to_ink_height(wait=True)
    sleep(consts.prime_pause)
    self.nav.to_home_height(wait=True)

    logging.info("Done clearing tip")
    self.break_check()

# def sacrificial_bolus(self, scripts_dir: Path, pos_x: float, pos_y: float, n: int):
#     """Print a single sacrificial bolus (for fluidizing) in a defined well.
    
#     Note bolus size is based on bolus_expel_step, not fluidizing_expel step
#     because this function uses the print_once.py script."""

#     # Save set shape
#     cached_shape = consts.shape
#     consts.shape = 0

#     # Save fluidizing bolus
#     cached_expel = consts.expel_step
#     consts.expel_step = 0.5

#     offset_x = 0 - n * 500
#     offset_y = 0

#     # Navigate to sacrificial well, offsetting position each time
#     self.nav.to_home_height(wait=True)
#     # self.nav.to_print_well(sacrificial_well, wait=True)
#     # self.nav.zc.move_arm("x", offset_x, is_relative=True, wait=True)
#     # self.nav.zc.move_arm("y", offset_y, is_relative=True, wait=True)

#     self.nav.zc.move_arm("x", pos_x + offset_x, is_relative=False, wait=True)
#     self.nav.zc.move_arm("y", pos_y + offset_y, is_relative=False, wait=True)

#     # Print one bolus in sacrificial well
#     exec(open(scripts_dir / 'print_once.py').read(), globals(), locals())
#     self.nav.to_home_height(wait=True)

#     # Restore set shape
#     consts.shape = cached_shape
#     consts.expel_step = cached_expel


# -----------------------------------------------
# Set initial fluidizing bolus position
# -----------------------------------------------

# self.nav.zc.set_manual_drive(True)
# if consts.shape == consts.TUBE:
#     res = self.pop_popup(
#         "Define fludizing bolus position",
#         "Move pipette to initial fluidizing position or click 'No' to end script now.",
#         yn=True,
#     )
#     if res:
#         fluidizing_x_pos = self.nav.zc.get_pos("x")
#         fluidizing_y_pos = self.nav.zc.get_pos("y")
#     else:
#         self.nav.zc.set_manual_drive(False)
#         raise (DoneScript)


# -----------------------------------------------
# (EDIT ME!) Run full load and print workflow
# -----------------------------------------------

# # (EDIT ME!) Overwrite existing constants
# consts.array_y_offset += 6000
# consts.array_x_offset += 7500

# (EDIT ME!) Run for selected number of loops
# Take care to ensure it won't run beyond the defined array bounds
for n in range(2):
    # workflow is load, print, clear tip
    if True:
    # if n > 0:
        exec(open(SCRIPTS_DIR / 'load_slurry.py').read(), globals(), locals())
        self.break_check()

    # if consts.shape == consts.TUBE:
    #     sacrificial_bolus(self, SCRIPTS_DIR, fluidizing_x_pos, fluidizing_y_pos, n) # Optional, typ. used for tubes
    #     self.break_check()

    exec(open(SCRIPTS_DIR / 'print_array.py').read(), globals(), locals())
    # exec(open(SCRIPTS_DIR / 'print_array_w_stop.py').read(), globals(), locals())
    self.break_check()
    
    # clear_tip(self)

    logging.info(f"Completed autorun loop {n + 1}")

    # (EDIT ME!) Shift array down
    # consts.array_x_offset += 4500
    # consts.array_y_offset += 1000

    if (n + 1) % 2 != 0:
        consts.well_col_skip += 2
    else:
        consts.well_col_skip = 0
        consts.well_row_skip += 1
