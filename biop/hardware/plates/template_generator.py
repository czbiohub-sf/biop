"""Generate template file for a well plate.

To use this template generator, enter values under 'ENTER PARAMETERS BELOW' then
run script. The generated template will be under biop/hardware/plates/templates/.
Do not edit any other values.

For further instructions on using the template, see biop/hardware/plates/README.md.
"""

import json


# -----------------------------------------------
# ENTER PARAMETERS BELOW
# -----------------------------------------------
rows = 1
cols = 4

row_gap_um = 0.0
col_gap_um = 12500.0

# -----------------------------------------------
# DO NOT EDIT BELOW (AUTO COMPUTED VALS)
# -----------------------------------------------
counts = rows * cols

file = f"{counts}well.json"
name = f"{counts}-well"

well_names = [
    f'{chr(ord("A") + row)}{col + 1:02d}' for row in range(rows) for col in range(cols)
]

well_coords_um = [
    [[round(col * col_gap_um, 2), round(row * row_gap_um, 2)] for col in range(cols)]
    for row in range(rows)
]

cfg = {
    "name": name,
    "wells": {
        "counts": counts,
        "xgap_um": col_gap_um,
        "ygap_um": row_gap_um,
        "names": well_names,
        "coords_um": well_coords_um,
    },
}

# Save to .json in configs/defaults
with open(f"templates/{file}", "x") as f:
    json.dump(cfg, f, indent=4)  # indent=4 for pretty-printing
