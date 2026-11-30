# Turns raw .dng captures into files the reconstruction tools can read.
# Usage: python3 prep.py dark.dng sample.dng psf_10.dng psf_20.dng psf_30.dng psf_40.dng
import sys
import numpy as np
import rawpy
from PIL import Image


def load(path):
    with rawpy.imread(path) as r:
        a = r.raw_image_visible.astype(np.float32)
        print(path, "peak", int(a.max()), "of", r.white_level)
    h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    a = a[:h, :w]
    # add each 2 x 2 colour cell into one grey pixel
    return a[0::2, 0::2] + a[0::2, 1::2] + a[1::2, 0::2] + a[1::2, 1::2]


def clean(path, dark):
    return np.clip(load(path) - dark, 0, None)


def save_png(a, name):
    Image.fromarray((a / max(a.max(), 1) * 65535).astype(np.uint16)).save(name)


dark = load(sys.argv[1])
save_png(clean(sys.argv[2], dark), "sample.png")
psfs = []
for p in sys.argv[3:]:
    a = clean(p, dark)
    psfs.append(a)
    save_png(a, p.replace(".dng", ".png"))
np.save("psf_stack.npy", np.stack(psfs)[..., None])   # depth, height, width, 1
print("wrote sample.png, one .png per PSF, psf_stack.npy", np.stack(psfs).shape)
