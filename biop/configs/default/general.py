# ----------------------------------------------------------
# Paths to 3rd part installations (DLLs and Python wrappers)
# ----------------------------------------------------------
"""Configure path to vendor-provided DLLs and Python wrappers.

If you can't find the parent directory for a given vendor SDK, open the
relevant application/.exe (if one exists) and right-click its icon in the
toolbar. Select 'More' from the menu and then select 'Open file location'.
"""

# Mad City Labs (MCL) piezo
MCL_DLL = "C:\\Program Files\\Mad City Labs\\NanoDrive\\API\\Madlib.dll"
MCL_PY = (
    "C:\\Program Files\\Mad City Labs\\NanoDrive\\API\\Python\\MCL_Madlib_Wrapper.py"
)

# Dino-Lite camera
DNX64_DLL = "C:\\Program Files\\DNX64\\DNX64.dll"

# Thorlabs focus stage
MCM301_DLL = "C:\\Program Files (x86)\\Thorlabs\\MCM301\\Sample\\Thorlabs_MCM301_PythonSDK\\MCM301Lib_x64.dll"
MCM301_PY = "C:\\Program Files (x86)\\Thorlabs\\MCM301\\Sample\\Thorlabs_MCM301_PythonSDK\\MCM301_COMMAND_LIB.py"

# ----------------------------------------------------------
# Save directories
# ----------------------------------------------------------
# Logs
LOG_DIR = "C:\\Users\\BiOP\\Desktop\\LOGS"
# Media
MEDIA_DIR = "C:\\Users\\BiOP\\Desktop\\MEDIA"

# ----------------------------------------------------------
# Instrument configuration
# ----------------------------------------------------------
# Pressure format
USING_SYRINGE = True  # If False, uses house air for pressure instead of syringe

# Camera settings
CAM_FPS = 17.85  # FPS, as measured by VimbaViewer while camera is running
