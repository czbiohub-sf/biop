"""Script to print all computed constants, as defined in CONSTANTS.py.

Run from BiOP GUI.

Parameters (`consts') are set in /scripts/constants/local/CONSTANTS.py.

Michelle Khoo 09/2025
"""

msg = (
    f"Tube print time = {consts.tube_print_time:.2f} s\n"
    f"Tube print length = {consts.tube_print_length:.2f} mm\n"
    f"Total column gap = {consts.total_col_gap:.2f}\n"
)
self.pop_popup("Constants", msg)
