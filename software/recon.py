"""DiffuserCam reconstruction, runs on the Mac. Needs only numpy and pillow.

  python3 recon.py psf_20.npz shrimp_20.npz                      flat image at the PSF's depth
  python3 recon.py psf_20.npz shrimp_20.npz --bg blank_20.npz    also subtract an empty-slide frame
  python3 recon.py psf_20.npz shrimp_20.npz --sweep 0.85,1.15,7  refocus: one image per PSF scale
  python3 recon.py psf_20.npz shrimp_20.npz --stack 0.9,1.1,9    3D: all scales solved together

A PSF scale below 1 means farther from the diffuser than the calibration point, above 1 closer.
--sweep is for finding focus (prints a sharpness score per scale and keeps the best);
--stack is the 3D reconstruction, one slice per scale.
Files: .npz from cam.py (light and dark frame inside), or a .dng from shot.py (needs rawpy).
"""
import argparse, json, os
import numpy as np
from PIL import Image


def load(path, ds):
    """Red pixels only (the LED is red), dark frame subtracted, averaged down by ds."""
    if path.endswith(".npz"):
        z = np.load(path)
        meta = json.loads(str(z["meta"]))
        img = np.clip(z["light"].astype(np.float32) - z["dark"].astype(np.float32), 0, None)
        r = meta["bayer"].index("R")
        red = img[r // 2::2, r % 2::2]
    else:
        import rawpy
        with rawpy.imread(path) as raw:
            img = raw.raw_image_visible.astype(np.float32)
            cols = raw.raw_colors_visible
            red_id = raw.color_desc.decode().index("R")
            y, x = np.argwhere(cols[:2, :2] == red_id)[0]
            black = np.mean(raw.black_level_per_channel)
        red = np.clip(img[y::2, x::2] - black, 0, None)
    h, w = red.shape[0] // ds * ds, red.shape[1] // ds * ds
    return red[:h, :w].reshape(h // ds, ds, w // ds, ds).mean(axis=(1, 3)).astype(np.float32)


def rescale(psf, s):
    """Magnify (s > 1) or shrink (s < 1) the PSF about the image centre, keeping its size."""
    h, w = psf.shape
    cy, cx = (h - 1) / 2, (w - 1) / 2
    y = cy + (np.arange(h) - cy) / s
    x = cx + (np.arange(w) - cx) / s
    y0 = np.clip(np.floor(y).astype(int), 0, h - 2); fy = np.clip(y - y0, 0, 1)[:, None]
    x0 = np.clip(np.floor(x).astype(int), 0, w - 2); fx = np.clip(x - x0, 0, 1)[None, :]
    out = (psf[y0][:, x0] * (1 - fy) * (1 - fx) + psf[y0 + 1][:, x0] * fy * (1 - fx)
           + psf[y0][:, x0 + 1] * (1 - fy) * fx + psf[y0 + 1][:, x0 + 1] * fy * fx)
    inside = ((y >= 0) & (y <= h - 1))[:, None] & ((x >= 0) & (x <= w - 1))[None, :]
    return (out * inside).astype(np.float32)


def solve(psfs, b, iters, l1=0.0):
    """FISTA for b = crop(sum_k psf_k * v_k), v >= 0. Returns v with shape (K, 2h, 2w)."""
    h, w = b.shape
    H, W = 2 * h, 2 * w
    top, left = h // 2, w // 2
    pad = np.zeros((len(psfs), H, W), np.float32)
    pad[:, top:top + h, left:left + w] = psfs
    F = np.fft.rfft2(np.fft.ifftshift(pad, axes=(1, 2)))
    step = 1.0 / float((np.abs(F) ** 2).sum(axis=0).max())
    crop = lambda a: a[..., top:top + h, left:left + w]
    v = np.zeros((len(psfs), H, W), np.float32)
    y, t = v.copy(), 1.0
    bpad = np.zeros((H, W), np.float32)
    for _ in range(iters):
        model = crop(np.fft.irfft2((F * np.fft.rfft2(y)).sum(axis=0), s=(H, W)))
        bpad[top:top + h, left:left + w] = model - b
        grad = np.fft.irfft2(np.conj(F) * np.fft.rfft2(bpad), s=(H, W))
        vn = np.maximum(y - step * grad - step * l1, 0).astype(np.float32)
        tn = (1 + np.sqrt(1 + 4 * t * t)) / 2
        y = vn + (t - 1) / tn * (vn - v)
        v, t = vn, tn
    return v


def sharpness(img):
    """Higher when the image is concentrated in fewer, brighter spots."""
    return float((img ** 2).sum() / max(img.sum(), 1e-12) ** 2 * img.size)


def save(img, path, gamma=0.5):
    v = np.clip(img / max(img.max(), 1e-12), 0, 1) ** gamma
    Image.fromarray((v * 255).astype(np.uint8)).save(path)


def montage(imgs, labels_unused=None):
    n = len(imgs)
    cols = int(np.ceil(np.sqrt(n)))
    rows = int(np.ceil(n / cols))
    h, w = imgs[0].shape
    m = np.zeros((rows * (h + 4), cols * (w + 4)), np.float32)
    for i, a in enumerate(imgs):
        r, c = divmod(i, cols)
        m[r * (h + 4):r * (h + 4) + h, c * (w + 4):c * (w + 4) + w] = a / max(a.max(), 1e-12)
    return m


def scales(text):
    a, b, n = text.split(",")
    return np.linspace(float(a), float(b), int(n))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("psf")
    p.add_argument("sample")
    p.add_argument("--bg", help="frame of an empty slide at the same level, subtracted from the sample")
    p.add_argument("--sweep", type=scales, help="refocus: a,b,n -> n separate images, PSF scaled a..b")
    p.add_argument("--stack", type=scales, help="3D: a,b,n -> n slices solved together")
    p.add_argument("--ds", type=int, default=2, help="average this many pixels together (default 2)")
    p.add_argument("--iters", type=int, default=200)
    p.add_argument("--l1", type=float, default=0.0, help="sparsity weight, try 1e-4 if noisy")
    a = p.parse_args()

    psf = load(a.psf, a.ds)
    psf = np.clip(psf - np.median(psf), 0, None)
    psf /= psf.sum()
    b = load(a.sample, a.ds)
    if a.bg:
        b = np.clip(b - load(a.bg, a.ds), 0, None)
    b /= max(b.max(), 1e-12)
    h, w = b.shape
    out = os.path.splitext(a.sample)[0]
    print(f"image {w} x {h} after red-only and ds={a.ds}")

    if a.stack is not None:
        stack = np.stack([rescale(psf, s) for s in a.stack])
        stack /= stack.sum(axis=(1, 2), keepdims=True)
        v = solve(stack, b, a.iters, a.l1)
        slices = [s[h // 2:h // 2 + h, w // 2:w // 2 + w] for s in v]   # sensor-sized view
        for s, img in zip(a.stack, slices):
            print(f"  scale {s:.3f}: brightness {img.sum() / sum(i.sum() for i in slices):.1%}")
        save(montage(slices), out + "_stack.png")
        save(np.max(slices, axis=0), out + "_stack_max.png")
        np.save(out + "_stack.npy", np.stack(slices))
        print(f"wrote {out}_stack.png (one tile per scale), {out}_stack_max.png, {out}_stack.npy")
        return

    best, results = None, []
    for s in (a.sweep if a.sweep is not None else [1.0]):
        k = rescale(psf, s)
        v = solve((k / k.sum())[None], b, a.iters, a.l1)[0][h // 2:h // 2 + h, w // 2:w // 2 + w]
        score = sharpness(v)
        results.append(v)
        print(f"  scale {s:.3f}: sharpness {score:.2f}")
        if best is None or score > best[0]:
            best = (score, s, v)
    if a.sweep is not None:
        save(montage(results), out + "_sweep.png")
        print(f"wrote {out}_sweep.png (one tile per scale, smallest scale first)")
    save(best[2], out + "_recon.png")
    print(f"wrote {out}_recon.png (scale {best[1]:.3f})")


if __name__ == "__main__":
    main()
