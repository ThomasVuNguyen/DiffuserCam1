# Capture one raw frame on the Pi with the LED on (or off for a dark frame).
# Usage: python3 shot.py <name> <shutter_microseconds> [dark]
# Writes <name>.jpg (quick look) and <name>.dng (raw Bayer, the one that counts).
# Status: written from the Raspberry Pi docs; NOT yet run on the real unit.
import subprocess, sys, time
from gpiozero import LED

name = sys.argv[1]             # file name, for example psf_10
shutter = sys.argv[2]          # exposure in microseconds, for example 20000
dark = len(sys.argv) > 3       # add the word dark to keep the LED off

led = LED(17)                  # GPIO17 = header pin 11
if not dark:
    led.on()
time.sleep(0.5)
subprocess.run(["rpicam-still", "--nopreview", "--immediate", "--raw",
                "--shutter", shutter, "--gain", "1", "--awbgains", "1,1",
                "--denoise", "off", "--output", name + ".jpg"], check=True)
led.off()
