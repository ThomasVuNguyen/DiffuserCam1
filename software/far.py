"""Far-light diagnostic, runs on the Pi. The Pi's LED stays OFF; an outside light is the source.

  python3 far.py preview [SHUTTER]   one quick frame: how much of the sensor is lit, and where
  python3 far.py light NAME          outside light ON: find exposure, average 4 frames, keep them
  python3 far.py dark NAME           outside light OFF: same exposure, average 4 frames, save NAME.npz

Exposure comes from cam.find_exposure: the lit-area median of the strongest channel at about
a quarter of full scale; a few bright spots may clip. NAME.npz has the same layout as cam.py.
"""
import json, sys, time
import numpy as np
import cam                    # sets up the camera, measures the black level, LED off

FRAMES = 4


def lit_map(img, block=16):
    """Block means of img and which blocks count as lit."""
    h, w = img.shape[0] // block * block, img.shape[1] // block * block
    m = img[:h, :w].reshape(h // block, block, w // block, block).mean(axis=(1, 3))
    return m, m > max(8.0, 0.2 * np.percentile(m, 99))


def preview(us):
    cam.led.off()
    cam.settle(us, 1.0)
    ch = cam.channels(cam.frame()[0], cam.BLACK)
    best = max(ch, key=lambda k: ch[k].mean())
    m, lit = lit_map(ch[best])
    print(f"  {best} channel, {us} us: {lit.mean():.0%} of the sensor lit")
    rows = np.array_split(np.arange(lit.shape[0]), 3); cols = np.array_split(np.arange(lit.shape[1]), 3)
    for name, r in zip(("top", "middle", "bottom"), rows):
        print(f"  {name:>6}: " + "  ".join(f"{lit[np.ix_(r, c)].mean():4.0%}" for c in cols))
    ys, xs = np.nonzero(lit)
    if xs.size:
        print(f"  lit centre at x {xs.mean() / lit.shape[1]:.2f}, y {ys.mean() / lit.shape[0]:.2f} "
              f"(0.50, 0.50 is the middle of the sensor)")
    from PIL import Image
    v = np.sqrt(np.clip(ch[best] / max(np.percentile(ch[best], 99.5), 1), 0, 1)) * 255
    Image.fromarray(v.astype(np.uint8)).resize((648, 486)).save("preview.jpg", quality=85)


def main():
    a = sys.argv[1:]
    if a[:1] == ["preview"]:
        preview(int(a[1]) if len(a) > 1 else 53000)
    elif len(a) == 2 and a[0] == "light":
        name = a[1]
        us, gain, best, level = cam.find_exposure(use_led=False)
        md = cam.settle(us, gain)
        lit, md = cam.average(FRAMES)
        clip_all, clip_ch = cam.clipped(lit, best)
        np.save(name + "_light.npy", lit.astype(np.float16))
        json.dump({"exposure_us": md["ExposureTime"], "gain": md["AnalogueGain"], "channel": best,
                   "clipped_all": clip_all, "clipped_channel": clip_ch}, open(name + "_light.json", "w"))
        print(f"  kept light frames: {md['ExposureTime']} us, gain {md['AnalogueGain']:.2f}, channel {best}, "
              f"clipped {clip_all:.3%} of all pixels, {clip_ch:.3%} of {best}")
    elif len(a) == 2 and a[0] == "dark":
        name = a[1]
        info = json.load(open(name + "_light.json"))
        lit = np.load(name + "_light.npy").astype(np.float32)
        cam.settle(info["exposure_us"], info["gain"])
        dark, _ = cam.average(FRAMES)
        meta = {"name": name, "bayer": cam.BAYER, "format": cam.FMT, "white": cam.WHITE, "frames": FRAMES,
                "exposure_us": info["exposure_us"], "gain": info["gain"], "black": cam.BLACK,
                "source": "outside light, Pi LED off", "channel": info["channel"],
                "clipped_all": info["clipped_all"], "clipped_channel": info["clipped_channel"],
                "time": time.strftime("%Y-%m-%d %H:%M:%S")}
        np.savez(name + ".npz", light=lit.astype(np.float16), dark=dark.astype(np.float16), meta=json.dumps(meta))
        x, y = cam.channels(lit, cam.BLACK)[info["channel"]], cam.channels(dark, cam.BLACK)[info["channel"]]
        print(f"  saved {name}.npz; {info['channel']} signal mean {float((x - y).mean()):.1f}, "
              f"room light {float(y.mean() / max(x.mean(), 1e-6)):.1%} of the lit frame")
    else:
        print(__doc__)


if __name__ == "__main__":
    try:
        cam.led.off()
        main()
    finally:
        cam.led.off()
        cam.cam.stop()
