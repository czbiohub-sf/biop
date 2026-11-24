# BiOP
Python GUI and control scripts for the Biohub Organoid Printer (BiOP). This repo accompanies an upcoming preprint, which includes analysis of BiOP-generated organoids in https://github.com/czbiohub-sf/biop-analysis.

## Dependencies

This repo was developed and validated on Python 3.13.3.

### Via vendors
_NOTE: Always use 64-bit installation if available._

Download the following SDKs from vendor sources to get the DLLs necessary to drive the hardware:
- **[Dino-Lite SDK](https://www.dino-lite.com/download06.php):** Dino-Lite requires access request and a signed license agreement
   - Windows may struggle with password protected .zip. If so, use 7zip, WinRAR, or Peazip to extract the .zip
- **Mad City Labs piezo SDK:** Included in vendor-provided USB with piezo purchase
- **[Thorlabs MCM301 SDK](https://www.thorlabs.com/en/software-pages/mcm301/)**: Direct download

For all DLLs, you will need to point to the DLL (and sometimes a Python wrapper too) in `config/local/general.py`. Check out the variables included in `config/default/general.py` for the complete list. See section "Local setup" below for more info on how to create a `local` config file from the `default` file.

Install non-DLL drivers from vendor sources:
- **[Vimba X](https://www.alliedvision.com/en/support/software-downloads/vimba-x-sdk/vimba-x), verified on version v1.0.7 (released 2025-3):** Install from Allied Vision's website, not from pip (it will be missing dependencies via pip)
- **[Zaber Launcher](https://www.zaber.com/zaber-launcher)**: Direct download
   - After installing, add connection under ‘This Computer’ > ‘Zaber Device (USB/Serial)’ > select correct COM port
- **[VS code](https://code.visualstudio.com/download):** Needs to be installed for opencv-python to be installed


### Via Python

Install the remaining Python packages via pip:
1. Navigate to top level directory `BiOP/`
2. Run `pip install -e .`

## Local setup
Note that any `configs` folder contains a `local` subfolder and a `default` subfolder.
- `default` subfolder is tracked in Git
- `local` subfolder is untracked, so that minor config/calibration changes do not show up in the Git work tree

When setting up BiOP for the first time:
1. Copy the contents of the `default` subfolder into `local`
2. Edit the values in the `local` version to suit your hardware/PC configuration
3. If any changes need to be tracked in Git, take care to update the `default` file copy too and push to Git.

## Operation
To start the GUI:
1. Navigate to `biop/gui/`
2. Run `python runner.py`

See full SOP in `SOP/SOP.pdf` for more details, including hardware startup.

## Other notes

### Piezo timing
Mad City Lab's piezo driver doesn't have a built in "return on motion complete" option. To simulate this, if `wait=True` as an input arg when driving piezo motion, the function computes an estimated motion execution time (based on piezo position and velocity) then sleeps for this duration. This allows the code to return only on expected motion completion.

However, the estimated time may not match actual exacution time in case of communication delays, etc. If the estimated time is shorter than the actual motion timie, the software may allow a new motion to be commanded when the piezo is still executing its last command. In this case the piezo will raise a "Piezo in motion" error.

In scripts where this timing mismatch has repeatedly been observed, a retry loop is implemented. This loop catches the "Piezo in motion" exception and re-attempts the next piezo motion until it executes. The measured delay in these cases is typically ~200 ms. 

The retry loop is primarily needed where slow and large piezo motion is required. Specifically, it's currently used for tube printing in`scripts/print_once.py` and `scripts/print_array.py` and G-code execution in `hardware/gcode_executor.py`.

### Hardware/firmware

For LED setup instructions on initial instrument build, see README in`firmware/LED/`.

For fluidics details, see README and schematics in `fluidics/`.

### G-code
G-code is a new feature still in testing.

Zaber's G-code API requires that all stages are homed before starting its data stream. `GCodeExec` in `gcode-executor.py` commands all stages to home before starting this API, but occasionally the home doesn't register. If you repeatedly encounter an unsuccessful stream startup when running the script `run_gcode.py`, explicitly home the Zaber stages:
1. Close BiOP GUI
2. Open Zaber Launcher
3. Click "Basic Controls" tab
4. Here any unhomed stage will be highlighted. Click the home icon and verify that its home has been registered
5. Close Zaber Launcher
6. Open BiOP GUI and rerun `run_gcode.py`

## Repository

### License
This software is licensed under the BSD 3-Clause License and hardware designs are licensed under the CERN-OHL-P License. See `LICENSE` and `HARDWARE_LICENSE` for full details.

This repo may include or depend on third-party software and libraries, each of which is licensed under its own terms. Where applicable, these licenses are provided in `THIRD_PARTY_LICENSES/` and noted in source files.

### Reporting security issues
If you believe you have found a security issue, please responsibly disclose by contacting us at security@biohub.org.

### Code of conduct
This project adheres to the Contributor Covenant code of conduct. By participating, you are expected to uphold this code. Please report unacceptable behavior to opensource@biohub.org.

## Acknowledgements
BiOP was developed by Michelle W.L. Khoo (@mwlkhoo), as a member of Rafael-Gomez Sjoberg's (@rafa-gomez-s) Bioengineering team at Biohub. BiOP was validated and run by Austin Graham, as a Biohub collaborative post-doc fellow from Zev Gartner's lab at UCSF.
