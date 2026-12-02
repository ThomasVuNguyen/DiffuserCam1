"""DiffuserCam v1.1 capture, runs on the Pi.

  python3 cam.py calibrate            guided: pin to 10, 20, 30, 40; saves psf_10 ... psf_40
  python3 cam.py shoot NAME LEVEL     one sample, saves NAME_LEVEL (for example shrimp_20)
  python3 cam.py snap NAME [SHUTTER [GAIN]]   one picture, no prompts, SHUTTER in microseconds
"""
# Every picture sets its own exposure from the typical level of the lit area (median of the
# lit pixels of the strongest colour at about 25 % of full scale; a few bright spots may
# clip), then takes a dark frame with the LED off at the same exposure. Both go into
# NAME.npz with the settings, plus NAME.png for a quick look. When even the longest
# exposure at the highest gain is too dark, 16 frames are averaged instead of 4.
# Status: tested on the real Pi (2zero, OV5647, Debian 13), 2026-12-01.
import json, sys, time
import numpy as np
from gpiozero import LED
from picamera2 import Picamera2

FRAMES = 4            # frames averaged per picture (less noise)
DIM_FRAMES = 16       # used when the light is too dim even at the longest exposure and highest gain
TARGET = 0.25         # median of the lit area, as a fraction of full scale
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


CELLS = {c + ("1" if c == "G" and BAYER.index("G") == i else "2" if c == "G" else ""): (i // 2, i % 2)
         for i, c in enumerate(BAYER)}                # e.g. GBRG -> G1 (0,0), B (0,1), R (1,0), G2 (1,1)


def channels(raw, black=0.0):
    """Half-size R, G (mean of both greens) and B images with the black level removed."""
    c = {k: raw[a::2, b::2] - black for k, (a, b) in CELLS.items()}
    return {"R": c["R"], "G": (c["G1"] + c["G2"]) / 2, "B": c["B"]}


def lit_median(img):
    """Median of the pixels that carry light (above 20 % of the 99.5th percentile)."""
    lit = img[img > 0.2 * np.percentile(img, 99.5)]
    return float(np.median(lit)) if lit.size else 0.0


def clipped(raw, ch):
    """Share of all pixels, and of channel ch's pixels, at full scale."""
    keys = ["G1", "G2"] if ch == "G" else [ch]
    return float((raw >= WHITE - 1).mean()), float(np.mean([(raw[a::2, b::2] >= WHITE - 1).mean()
                                                            for a, b in (CELLS[k] for k in keys)]))


def measure_black():
    # The camera reports 64 (10-bit) but this OV5647 really sits at about 16, so measure it:
    # shortest exposure, LED off, median pixel.
    led.off()
    settle(200, 1.0)
    return float(np.median(frame()[0]))


BLACK = measure_black()


LAST = [START_US, 1.0]      # the next search starts from the last exposure found


def find_exposure(use_led=True):
    """Bring the lit-area median of the strongest channel to TARGET. Returns us, gain, channel, level."""
    us, gain = LAST
    light(use_led)
    for _ in range(12):
        settle(us, gain)
        med = {k: lit_median(v) for k, v in channels(frame()[0], BLACK).items()}
        best = max(med, key=med.get)
        level = med[best] / (WHITE - BLACK)
        print(f"  exposure {int(us)} us, gain {gain:.2f}: lit median R {med['R']:.0f} G {med['G']:.0f} "
              f"B {med['B']:.0f} -> {best} at {level:.0%} of full")
        if 0.8 * TARGET <= level <= 1.25 * TARGET:
            break
        factor = min(max(TARGET / max(level, 1e-4), 1 / 8), 8)
        if factor > 1 and us >= EXP_MAX:
            if gain >= MAX_GAIN:
                print("  still too dark at the longest exposure and highest gain")
                break
            gain = min(gain * factor, MAX_GAIN)
        elif factor < 1 and gain > 1:
            gain = max(gain * factor, 1.0)
        else:
            us = min(max(us * factor, EXP_MIN), EXP_MAX)
    LAST[:] = [us, gain]
    return us, gain, best, level


def snap(name, us=None, gain=1.0):
    frames = FRAMES
    if us is None:
        us, gain, ch, level = find_exposure()
        if level < 0.5 * TARGET:
            frames = DIM_FRAMES
            print(f"  too dim for the target: averaging {frames} frames")
    md = settle(us, gain)
    light(True)
    lit, md = average(frames)
    light(False)
    dark, _ = average(frames)
    sig = {k: v.mean() for k, v in channels(lit - dark).items()}
    ch = max(sig, key=sig.get)
    clip_all, clip_ch = clipped(lit, ch)
    meta = {"name": name, "bayer": BAYER, "format": FMT, "white": WHITE, "frames": frames,
            "exposure_us": md["ExposureTime"], "gain": md["AnalogueGain"], "black": BLACK,
            "channel": ch, "clipped_all": clip_all, "clipped_channel": clip_ch,
            "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    np.savez(name + ".npz", light=lit.astype(np.float16), dark=dark.astype(np.float16), meta=json.dumps(meta))
    report(name, lit, dark, ch, clip_all, clip_ch)
    print(f"  saved {name}.npz  ({md['ExposureTime']} us, gain {md['AnalogueGain']:.2f}, {frames} frames)")


def report(name, lit, dark, ch, clip_all, clip_ch):
    a, b = channels(lit, BLACK)[ch], channels(dark, BLACK)[ch]
    s = np.clip(a - b, 0, None)
    leak = b.mean() / max(a.mean(), 1e-6)
    print(f"  channel {ch}: signal mean {s.mean():.1f}, lit-area median {lit_median(s):.0f}")
    print(f"  room light {leak:.1%} of the total " +
          ("(fine)" if leak < 0.02 else "(light is leaking in: check ports, slots, lid, cloth)"))
    print(f"  clipped: {clip_all:.3%} of all pixels, {clip_ch:.3%} of {ch}")
    try:
        from PIL import Image
        v = np.sqrt(s / max(np.percentile(s, 99.9), 1)).clip(0, 1) * 255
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
        elif a[:1] == ["snap"] and len(a) in (2, 3, 4):
            snap(a[1], int(a[2]) if len(a) >= 3 else None, float(a[3]) if len(a) == 4 else 1.0)
        else:
            print(__doc__)
    finally:
        led.off()
        cam.stop()
