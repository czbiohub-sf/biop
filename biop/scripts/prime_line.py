"""Script to standardize purging and refill to prime fluidics line.

Step 1/1 for instrument start up or tip treatment. Run from BiOP GUI.
Parameters (`consts') are set in /scripts/constants/local/CONSTANTS.py.

Michelle Khoo 01/2026
"""

# -----------------------------------------------
# Prepare to prime
# -----------------------------------------------
res = self.pop_popup(
    "Prime line",
    "Before priming, the piezo will move to its 0 um position.\n\nProceed? Click 'Yes' to continue or 'No' to cancel purge.",
    yn=True,
)
if not res:
    raise (DoneScript)

self.nav.to_home()

# Move piezo to zero
self.piezo.set_velocity(consts.piezo_prepurge_speed)
self.piezo.to_pos(0.0, wait=True)

logging.info("Preparing to prime line")

self.break_check()

# -----------------------------------------------
# Purge via syringe
# -----------------------------------------------
if USING_SYRINGE:
    self.vc.connect_vacuum(False)
    self.vc.connect_piezo(True)

    res = self.pop_popup(
        "Purge via syringe",
        (
            "Use the syringe to purge any air or cells in the pipette tip."
            "\n\nTake care not to drip any fluid onto the objective! Click 'OK' when done."
        ),
    )

    logging.info("Purged via syringe only")

else:
    res = self.pop_popup(
        "Connecting pressure line",
        (
            "Connecting to pressure!"
            "\n\nMake sure you're ready to catch dripping or streaming fluid from tip. Click 'OK' when ready."
        ),
    )
    self.vc.connect_pressure(True)
    self.vc.connect_piezo(True)

    res = self.pop_popup("Purging via pressure", ("Click 'OK' once cavity is purged."))

    logging.info("Purged via pressure")

self.vc.set_idle()

self.break_check()

# -----------------------------------------------
# Refill via vacuum
# -----------------------------------------------
res = self.pop_popup(
    "Refill via vacuum",
    (
        "The piezo cavity will now be refilled via vacuum. Submerge the tip in a water reservoir while refilling."
        "\n\nProceed? Click 'Yes' once tip is submerged and ready for vacuum or click 'No' to end purge now."
    ),
    yn=True,
)
if not res:
    self.vc.set_idle()
    logging.info("Done purging line only. Fluidics are now primed.")
    raise (DoneScript)

self.vc.connect_vacuum(True)
self.vc.connect_piezo(True)

logging.info("Refilling via vacuum")

res = self.pop_popup(
    "Refill via vacuum",
    (
        "Currently refilling via vacuum to remove air bubbles from piezo cavity."
        "\n\nClick 'OK' once all bubbles are removed."
    ),
)

self.vc.set_idle()

logging.info("Done purging line and refilling cavity. Fluidics are now primed.")
