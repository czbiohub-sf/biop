"""Script for full automated, multi-condition loading and printing.

Step 1/1 for autorun workflow, including ink loading, printing, and tip clearing.

Parameters (`consts') are set in /scripts/constants/local/CONSTANTS.py, but can
be overwritten within the script to change print/load conditions

Michelle Khoo 04/2026
"""

from pathlib import Path

SCRIPTS_DIR = Path.cwd().parent / 'scripts'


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


# -----------------------------------------------
# Run full load and print workflow
# -----------------------------------------------

# (EDIT ME!) Run for selected number of loops
# Must manually ensure it won't run beyond the valid print area
for n in range(4): 
    # Load bioink
    exec(open(SCRIPTS_DIR / 'load_slurry.py').read(), globals(), locals())
    self.break_check()

    # Print bioink with defined rows/col
    exec(open(SCRIPTS_DIR / 'print_array_w_stop.py').read(), globals(), locals())
    self.break_check()
    
    # Clear tip
    clear_tip(self)

    logging.info(f"Completed autorun loop {n + 1}")

    # (EDIT ME!) Shift next array's position as needed
    consts.array_x_offset += 4500
    consts.array_y_offset += 1000