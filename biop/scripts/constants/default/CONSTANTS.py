# NOTE: All units (piezo and Zaber stages) are um

PIEZO_READ_TIME_MS = 0.034 # ms, generally does not need editing

# ---------------------------
# Array well
# ---------------------------
multiwell_col_span = 3 # number of columns of wells
multiwell_row_span = 1 #number of rows of wells

well_col_skip = 2 # number of columns of wells
well_row_skip = 1 # number of rows of wells

# ---------------------------
# Array positions
# ---------------------------

col_gap = 750 # um
row_gap = 750 # um

# Set a reproducible number of columns and rows
# If fixed_arr = True, prints user-defined number of rows/cols, centered in print area
# If fixed_arr = False, populate as many prints as can fit in print area, left to right then top to bottom
fixed_arr = True # True / False
fixed_rows = 5
fixed_cols = 5

# Shift entire array by x- or y-offset
array_x_offset = 0 # um
array_y_offset = 0 # um

# ---------------------------
# Pipette cleaning
# ---------------------------
wash_well = 'P01'

purge_pause = 5 # sec
wash_pause = 0.5 # sec

purge_z_offset = 1000 # um

num_wash_cycles = 5
wash_piezo_step = 5 # um
piezo_wash_speed = 100 # um / sec

# ---------------------------
# Purge line
# ---------------------------
piezo_prepurge_speed = 10 # um / sec

# ---------------------------
# Prime tip
# ---------------------------
piezo_preprime_speed = 10 # um / sec

prime_pause = 0 # sec , normally 1

# ---------------------------
# Slurry loading
# ---------------------------
slurry_well = 'P10'

init_piezo_draw_pos = 20 #um; max. 26 um
final_piezo_draw_pos = 10 # um; min. 0 um

final_expel_pos = 26 # um; max. 26 um

piezo_draw_speed = 1 # um / sec , normally 1

fluidizing_piezo_load_step = 0.5 # um , normally 0.5

post_load_offset = 1000 # um
mid_load_pause = 1 # sec, pause while loading slurry
post_load_pauses = 1 # sec, pause in between loading/fluidizing steps

# ---------------------------
# Fluidizing profile
# ---------------------------
fluidize_print = False
fluidize_load = False

fluidizing_peak2peak = 1 # um; NOTE must be smaller than or equal to expel step
fluidizing_frequency = 1 # Hz (ie. cycles per sec)
fluidizing_cycles = 3

# ---------------------------
# G-code
# ---------------------------
gcode_file = 'helix.gcode' # filename only, don't include path

# ---------------------------
# General printing
# ---------------------------
fluidizing_bolus = True
fluidizing_expel_step = 0.02 # um

z_entry_speed = 5000 # um / sec; 23500 is max (see hardware/configs/../zaber.json)
z_exit_speed = 23500 # um / sec; 23500 is max (see hardware/configs/../zaber.json)

mid_array_z_offset = 4000 # um

detachment_piezo_step = 0.02 # um
detachment_piezo_speed = 100 # um / sec
detachment_z_gap = 100 # um
detachment_z_speed = 23500 # um / sec; 23500 is max (see hardware/configs/../zaber.json)
detachment_x_gap = 0 # um
detachment_x_speed = 10000 # um / sec; 46000 is max (see hardware/configs/../zaber.json)
detachment_pause = 1 # s (previously 1, changed to 0.5 for mich)

# Pre-defined print shapes
BOLUS = 0 # ie. spheroid
TUBE = 1 # ie. cylinder

# Select print shape
shape = 0 #see pre-defined print shapes above

# ---------------------------
# Bolus (spheroid) printing
# ---------------------------
bolus_expel_step = 0.02 # um
bolus_expel_speed = 1 # um / sec

bolus_pre_print_pause = 0 # sec, if pausing without motion
bolus_post_print_pause = 1 # sec, if pausing with z motion (used to be 0.5 s for 125 um tip)
bolus_post_print_pause_z_gap = 100 # um
bolus_post_print_pause_z_speed = 10000 # um / sec; 3500 is max (see hardware/configs/../zaber.json)

# ---------------------------
# Tube (cylinder) printing
# ---------------------------
print_tube_along_x = True # Only sets orientation for single tube (print_once.py) and doesn't affect orientation for array of tubes (print_array.py)

tube_expel_step = 1 # um
tube_stage_speed = 1200 # um / sec
# Previously 0.2
tube_expel_speed = tube_stage_speed / 2400 # um / sec

tube_pre_print_pause = 0 # sec
tube_mid_print_pause = 0 # sec, continues moving stage after piezo motion completes
tube_post_print_pause = 0 # sec
tube_post_print_pause_z_gap = 100 # um
tube_post_print_pause_z_speed = 10000 # um / sec

# Select post print pause behavior
move_during_post_print_pause = True # If False: Pause without motion (postPrintPause)
                                    # If True: Pause with motion (postPrintPauseZGap displacement, postPrintPauseZSpeed speed)

# ---------------------------
# Computed parameters
# ---------------------------
fluidizing_piezo_load_pos = final_piezo_draw_pos + fluidizing_piezo_load_step

tube_print_time = (tube_expel_step / tube_expel_speed) + tube_mid_print_pause
tube_print_length = tube_stage_speed * tube_print_time

if shape == TUBE:
    expel_speed = tube_expel_speed
    expel_step = tube_expel_step

    total_print_length = tube_print_length

    pre_print_pause = tube_pre_print_pause
    post_print_pause = tube_post_print_pause
    post_print_pause_z_gap = tube_post_print_pause_z_gap
    post_print_pause_z_speed = tube_post_print_pause_z_speed

else:
    expel_speed = bolus_expel_speed
    expel_step = bolus_expel_step

    total_print_length = 0

    pre_print_pause = bolus_pre_print_pause
    post_print_pause = bolus_post_print_pause
    post_print_pause_z_gap = bolus_post_print_pause_z_gap
    post_print_pause_z_speed = bolus_post_print_pause_z_speed

total_col_gap = total_print_length + col_gap