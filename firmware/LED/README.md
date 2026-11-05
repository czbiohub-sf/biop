# LED control

Illumination is provided by the Adafruit NeoPixel ring (PN [2855](https://www.adafruit.com/product/2855)).
The LED ring is controlled by a RPi Pico, with analog input from a potentiometer to control LED brightness.

## Setting up the Pico

### Load MicroPython
Use the following instructions to load MicroPython onto a new Pico. This only needs to be executed once.
1. Hold down the `bootsel` button while plugging the Pico to your computer. This mounts the Pico as a volume in your file explorer
2. Navigate to the Pico's top level directory (eg. `RPI-RP2`) and paste the `.uf2` file from [MicroPython](https://micropython.org/download/)
4. The Pico will unmount/reboot and now runs MicroPython

NOTE: This protocol was verified on MicroPython v1.25.0.

### Load main.py
If a `main.py` script is copied into the Pico's top level directory, it will automatically run on bootup. A copy of the current `main.py` is provided in this folder.

Use the following instructions to load a `main.py` script.
1. Open Thonny IDE
2. Go to "Tools > Interpreter" and set the interpretor to "MicroPython (Raspberry Pi Pico)"
3. Plug in Pico to computer via USB
4. Click "Stop/Restart backend" icon in Thonny and confirm it successfully connected to the Pi (ie. no errors in Thonny shell)
5. Select "View > Files" so that you can view the Pico's directory. Delete `main.py` if it already exists in the directory
6. Open `main.py` in Thonny
7. OPTIONAL: Test the script by clicking "Run current script" icon
8. Go to " File > Save copy" and save script to "Rapberry Pi Pico" as `main.py` in the top level directory
9. The Pico will now run `main.py` automatically on start up 

## Editing/testing main.py
Thonny IDE is the easiest way to interface with the Pico. It automatically connects to the Pico and makes it easy to test scripts within the IDE.
