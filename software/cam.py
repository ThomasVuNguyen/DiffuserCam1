"""DiffuserCam v1.1 capture, runs on the Pi.

  python3 cam.py calibrate            guided: pin to 10, 20, 30, 40; saves psf_10 ... psf_40
  python3 cam.py shoot NAME LEVEL     one sample, saves NAME_LEVEL (for example shrimp_20)
  python3 cam.py snap NAME [SHUTTER]  one picture, no prompts, SHUTTER in microseconds
"""
# Every picture sets its own exposure (brightest red pixel about 70 % of full), then takes
# a dark frame with the LED off at the same exposure. Both go into NAME.npz with the
# settings, plus NAME.png for a quick look.
# Status: capture chain tested on the real Pi (2zero, OV5647, Debian 13) on 2026-12-01; calibration not yet done.
import json, sys, time
import numpy as np
from gpiozero import LED
from picamera2 import Picamera2

FRAMES = 4            # frames averaged per picture (less noise)
TARGET = 0.70         # brightest red pixel as a fraction of full scale
START_US = 20000      # first exposure guess, microseconds
MAX_GAIN = 8.0        # gain is raised only when the longest exposure is still too dark

led = LED(17)         # GPIO17 = header pin 11
cam = Picamera2()
mode = max(cam.sensor_modes, key=lambda m: m["size"][0] * m["size"][1])
W, H = mode["size"]
FMT = str(mode["unpacked"])                     # for example SGBRG10
BAYER = FMT[1:5]                                # for example GBRG
WHITE = (1 << mode["bit_depth"]) - 1
EXP_MIN, EXP_MAX = mode["exposure_limits"][:2]
EXP_MIN, EXP_MAX = EXP_MIN or 100, EXP_MAX or 1000000
RED = (BAYER.index("R") // 2, BAYER.index("R") % 2)   # row, column of red in each 2 x 2 cell
cam.configure(cam.create_still_configuration(
    main={"size": (640, 480)}, raw={"format": FMT, "size": (W, H)}, buffer_count=2))
cam.set_controls({"AeEnable": False, "AwbEnable": False, "AnalogueGain": 1.0,
                  "ExposureTime": START_US})
cam.start()
time.sleep(1)


def frame():
    req = cam.capture_request()
    raw = req.make_array("raw").view(np.uint16)[:, :W].astype(np.float32)
    md = req.get_metadata()
    req.release()
    return raw, md


def settle(us, gain):
    """Apply exposure and gain, then drop frames until the camera reports them."""
    cam.set_controls({"ExposureTime": int(us), "AnalogueGain": float(gain)})
    for _ in range(12):
        _, md = frame()
        if abs(md["ExposureTime"] - us) <= max(0.05 * us, 100) and abs(md["AnalogueGain"] - gain) < 0.1:
            return md
    print("  warning: camera did not confirm exposure", us, "gain", gain)
    return md


def light(on):
    led.on() if on else led.off()
    for _ in range(3):          # frames already under way saw the old LED state
        frame()


def average(n):
    total, md = frame()
    for _ in range(n - 1):
        total += frame()[0]
    return total / n, md


def red_peak(raw):
    # 99.99th percentile, not max: a few hot pixels must not set the exposure
    return float(np.percentile(raw[RED[0]::2, RED[1]::2], 99.99))


def measure_black():
    # The camera reports 64 (10-bit) but this OV5647 really sits at about 16, so measure it:
    # shortest exposure, LED off, median pixel.
    led.off()
    settle(200, 1.0)
    return float(np.median(frame()[0]))


BLACK = measure_black()


LAST = [START_US, 1.0]      # the next search starts from the last exposure found


def find_exposure():
    us, gain = LAST
    light(True)
    for _ in range(10):
        settle(us, gain)
        raw, md = frame()
        peak = (red_peak(raw) - BLACK) / (WHITE - BLACK)
        print(f"  exposure {int(us)} us, gain {gain:g}: peak {peak:.0%}")
        if peak >= 0.98:
            us = max(us / 4, EXP_MIN)
        elif 0.55 <= peak <= 0.85:
            break
        else:
            factor = min(TARGET / max(peak, 1e-3), 8)
            if us >= EXP_MAX and factor > 1:
                if gain >= MAX_GAIN:
                    print("  still too dark at the longest exposure and highest gain")
                    break
                gain = min(gain * factor, MAX_GAIN)
            us = min(max(us * factor, EXP_MIN), EXP_MAX)
    LAST[:] = [us, gain]
    return us, gain


def snap(name, us=None):
    gain = 1.0
    if us is None:
        us, gain = find_exposure()
    md = settle(us, gain)
    light(True)
    lit, md = average(FRAMES)
    light(False)
    dark, _ = average(FRAMES)
    meta = {"name": name, "bayer": BAYER, "format": FMT, "white": WHITE, "frames": FRAMES,
            "exposure_us": md["ExposureTime"], "gain": md["AnalogueGain"],
            "black": BLACK, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    np.savez(name + ".npz", light=lit.astype(np.float16), dark=dark.astype(np.float16), meta=json.dumps(meta))
    report(name, lit, dark, BLACK)
    print(f"  saved {name}.npz  ({md['ExposureTime']} us, gain {md['AnalogueGain']:.2f})")


def report(name, lit, dark, black=0.0):
    r = np.clip(lit[RED[0]::2, RED[1]::2] - dark[RED[0]::2, RED[1]::2], 0, None)
    raw_r = lit[RED[0]::2, RED[1]::2]
    sat = float((raw_r >= WHITE - 1).mean())
    leak = (dark[RED[0]::2, RED[1]::2].mean() - black) / max(raw_r.mean() - black, 1e-6)
    print(f"  room light {leak:.0%} of the total " +
          ("(fine)" if leak < 0.05 else "(light is leaking in: check ports, slots, lid, LED glow)"))
    rim = np.concatenate([r[:8].ravel(), r[-8:].ravel(), r[:, :8].ravel(), r[:, -8:].ravel()])
    edge = rim.mean() / max(r.mean(), 1e-6)
    print(f"  signal peak {r.max():.0f}, saturated pixels {sat:.3%}")
    print(f"  edge brightness / average {edge:.2f} " +
          ("(rough sign: pattern runs off the sensor)" if edge > 0.5 else "(rough sign: pattern fits)"))
    try:
        from PIL import Image
        v = np.sqrt(r / max(r.max(), 1)) * 255
        Image.fromarray(v.astype(np.uint8)).save(name + ".png")
    except ImportError:
        pass


def calibrate():
    print("Calibration. LED out of the tower with the fiber cap on, all four ports plugged,")
    print("no slide, slots taped. Cover the LED itself so its glow does not leak in.")
    for level in (10, 20, 30, 40):
        input(f"\nPut the pin in rod hole {level}, then press Enter ")
        snap(f"psf_{level}")
    print("\nDone. Copy psf_*.npz and psf_*.png to the Mac.")


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        if a[:1] == ["calibrate"]:
            calibrate()
        elif a[:1] == ["shoot"] and len(a) == 3:
            print(f"Slide at level {a[2]}, LED in port {a[2]}, other ports plugged, rod pin at P.")
            snap(f"{a[1]}_{a[2]}")
        elif a[:1] == ["snap"] and len(a) in (2, 3):
            snap(a[1], int(a[2]) if len(a) == 3 else None)
        else:
            print(__doc__)
    finally:
        led.off()
        cam.stop()
