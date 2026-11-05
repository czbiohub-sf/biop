## Plates

The plate class allows one to configure and calibrate various well plates on the stage.

### Loading a plate in the GUI
To add a new plate to the GUI, there must be a template of the plate in `plates/templates/` and a
local config in `plates/configs/local/` (NOTE: files under `plates/configs/default/` are for Git tracking only and are not used).

Both requirements must be satisfied for a plate format to be autoloaded into the BiOP GUI. If either file the
template or local config is missing, the plate will not be present in the GUI.

#### Creating a template plate
If the plate does not already exist in `plates/templates/`, edit the values under the section "ENTER PARAMETERS BELOW"
in `template_generator.py` according to your plate's geometry and run:
```
python template_generator.py
```

A template file will be generated under `plates/templates/`.

#### Creating a plate config
If the plate template exists but the config does not exist under `plates/configs/default/` or `plates/configs/local/`:
1. Copy any existing plate config file to `plates/configs/local/` and rename it to match its template file name
2. The plate will now show up in the GUI. Calibrate the plate as an inkplate and a printplate to load the proper
top left (TL) and bottom right (BR) plate positions for each condition
3. OPTIONAL: Copy the calibrated plate config to `plates/configs/default/` to push this config to Git (all files under
`plates/configs/local/` are ignored by Git)

If the plate template exists and the config exists under `plates/configs/default/` but not `plates/configs/local/`:
1. Copy the config file from `plates/configs/default/` to `plates/configs/local/`
2. The plate should now show up in the GUI. Re-calibrate the plate as needed.

For more info on `local` vs `default` configs, see "Local setup" section in the top-level README.