"""Far-light diagnostic, runs on the Pi. The Pi's LED stays OFF; an outside light is the source.

  python3 far.py light NAME   outside light ON: find exposure, average 4 frames, keep them
  python3 far.py dark NAME    outside light OFF: same exposure, average 4 frames, save NAME.npz

Exposure is set from the bulk of the pattern, not the brightest pixels: the median of the
lit area of the strongest colour channel is brought to about a quarter of full scale, and a
few bright spots may clip. NAME.npz has the same layout as cam.py (light, dark, meta).
"""
import json, sys, time
import numpy as np
import cam                    # sets up the camera, measures the black level, LED off

TARGET = 0.25                 # median of the lit area, as a fraction of full scale
FRAMES = 4
CELLS = {"G1": (0, 0), "B": (0, 1), "R": (1, 0), "G2": (1, 1)} if cam.BAYER == "GBRG" else None


def channels(raw):
    """Half-size R, G (mean of both greens), B images, black removed."""
    c = {k: raw[a::2, b::2] - cam.BLACK for k, (a, b) in CELLS.items()}
    return {"R": c["R"], "G": (c["G1"] + c["G2"]) / 2, "B": c["B"]}


def lit_median(img):
    """Median of the pixels that carry light (above 20 % of the 99.5th percentile)."""
    top = np.percentile(img, 99.5)
    lit = img[img > 0.2 * top]
    return float(np.median(lit)) if lit.size else 0.0


def find_exposure():
    us, gain, full = 100000, 1.0, cam.WHITE - cam.BLACK
    for _ in range(12):
        cam.settle(us, gain)
        ch = channels(cam.frame()[0])
        med = {k: lit_median(v) for k, v in ch.items()}
        best = max(med, key=med.get)
        level = med[best] / full
        print(f"  exposure {int(us)} us, gain {gain:g}: lit median R {med['R']:.0f} G {med['G']:.0f} "
              f"B {med['B']:.0f} -> {best} at {level:.0%} of full")
        if 0.8 * TARGET <= level <= 1.25 * TARGET:
            break
        factor = min(max(TARGET / max(level, 1e-4), 1 / 8), 8)
        if us >= cam.EXP_MAX and factor > 1:
            if gain >= cam.MAX_GAIN:
                print("  still too dark at the longest exposure and highest gain")
                break
            gain = min(gain * factor, cam.MAX_GAIN)
        else:
            us = min(max(us * factor, cam.EXP_MIN), cam.EXP_MAX)
    return us, gain, best


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return
    step, name = sys.argv[1], sys.argv[2]
    cam.led.off()
    if step == "light":
        us, gain, best = find_exposure()
        md = cam.settle(us, gain)
        lit, md = cam.average(FRAMES)
        clip_all = float((lit >= cam.WHITE - 1).mean())
        cells = ["G1", "G2"] if best == "G" else [best]
        clip_best = float(np.mean([(lit[a::2, b::2] >= cam.WHITE - 1).mean() for a, b in (CELLS[k] for k in cells)]))
        np.save(name + "_light.npy", lit.astype(np.float16))
        json.dump({"exposure_us": md["ExposureTime"], "gain": md["AnalogueGain"], "channel": best,
                   "clipped_all": clip_all, "clipped_channel": clip_best}, open(name + "_light.json", "w"))
        print(f"  kept light frames: {md['ExposureTime']} us, gain {md['AnalogueGain']:.2f}, channel {best}, "
              f"clipped {clip_all:.3%} of all pixels, {clip_best:.3%} of {best}")
    elif step == "dark":
        info = json.load(open(name + "_light.json"))
        lit = np.load(name + "_light.npy").astype(np.float32)
        md = cam.settle(info["exposure_us"], info["gain"])
        dark, md = cam.average(FRAMES)
        meta = {"name": name, "bayer": cam.BAYER, "format": cam.FMT, "white": cam.WHITE, "frames": FRAMES,
                "exposure_us": info["exposure_us"], "gain": info["gain"], "black": cam.BLACK,
                "source": "outside light, Pi LED off", "channel": info["channel"],
                "clipped_all": info["clipped_all"], "clipped_channel": info["clipped_channel"],
                "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        np.savez(name + ".npz", light=lit.astype(np.float16), dark=dark.astype(np.float16), meta=json.dumps(meta))
        a, b = channels(lit)[info["channel"]], channels(dark)[info["channel"]]
        print(f"  saved {name}.npz; {info['channel']} signal mean {float((a - b).mean()):.1f}, "
              f"room light {float(b.mean() / max(a.mean(), 1e-6)):.0%} of the lit frame")
    else:
        print(__doc__)


if __name__ == "__main__":
    try:
        main()
    finally:
        cam.led.off()
        cam.cam.stop()
