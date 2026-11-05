from machine import Pin, ADC
import neopixel
import time

onboard_led = Pin(25, Pin.OUT)
onboard_led.toggle()

# LED CONFIGURATION
NUM_LEDS = 22

# POT CONFIGURATION
MIN_V = 288
MAX_V = 65535

# SETUP
np = neopixel.NeoPixel(Pin(0), NUM_LEDS)  # GP0
adc_pin = ADC(Pin(28))  # GP28


def rgb(scale):
    value = int(255 * scale)
    return (value, value, value)


def writeLED(scale):
    for i in range(0, NUM_LEDS):
        np[i] = rgb(scale)
    np.write()


# MAIN LOOP
while True:
    try:
        analog_value = adc_pin.read_u16()
        scale = (MAX_V - analog_value) / (MAX_V - MIN_V)

        writeLED(scale)
        time.sleep(0.01)

    except KeyboardInterrupt:
        print("Interrupted!")
        break
