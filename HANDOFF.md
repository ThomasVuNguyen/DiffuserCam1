# DiffuserCam v1: project handoff

Written 2026-11-30 for a coding agent picking this project up cold. Read this file first; everything else in the folder is referenced from here.

**What this is.** A home-built lensless 3D camera in the style of DiffuserCam: a bare image sensor, a bumpy transparent "diffuser" a few millimetres above it, and software that turns the scrambled raw picture back into an image. The hardware is designed, printed and assembled. The software has barely started. That is the job being handed over.

**Status in one line.** Hardware assembled 2026-11-30. No picture has been taken with it yet. Nothing in the software path has been run on the real unit.

**Build versions.** The current build is **v1.1, with the double-sided tape diffuser (Diffuser B)**. **v1.2**, next, switches to the glue-drop diffuser (Diffuser A). Calibrate again when switching.

---

## 1. Goal and owner

- **Goal:** see a brine shrimp in 3D with a camera the owner built themselves. Tracked as Jira issue ITE-28 in the owner's "Internal Tools & Experiments" project.
- **Context:** a learning project ("Journal Club") about lensless tomography: how a 3D scene maps onto a 2D sensor and how a measured point spread function (PSF) lets software undo that.
- **First test sample:** a small cutout of wet tree leaf, mounted slide / sample / cover glass. Brine shrimp come after.
- **Owner background:** long-time robot builder, comfortable with soldering, 3D printing and a Raspberry Pi. Not an optics specialist.

### How the owner wants to be worked with

These are stated preferences. Follow them.

- "Keep it stupid simple. That's the mantra." Simple enough that the worst printer can print it and the least skilled assembler can build it. Apply the same standard to software: few files, few steps, few dependencies.
- Wants things "simple to print and understand in principle but reliable and easy to work with and not a lot of moving things around just to get stuff working".
- Yes/no questions get a fast plain "Yes" or "No". When they check their understanding ("so X and Y?"), confirm in a word; do not re-explain.
- Explanations short and plain.
- They rejected over-built solutions twice (a 3-LED + driver-chip lighting design, and a printed LED/resistor holder). Do not add machinery that the task does not need.
- Say plainly what is tested and what is not.

---

## 2. How the machine works

![Assembled unit](images/assembled.png)

From bottom to top:

1. **Pi case** (tray + deck) holding a Raspberry Pi Zero 2 W.
2. **Optics stack** screwed to the deck: sensor base, camera board (lens removed, sensor facing up), diffuser holder, spacer, cover glass carrying the diffuser, aperture lid.
3. **Shroud tower**, a black box that drops over the optics stack. It keeps room light out, holds a microscope slide at one of four heights, holds one LED in a side port at the matching height, and guides a calibration rod down through its roof.

![Section through the centre line](images/section-centre-line.png)

**Imaging principle.** A point of light above the diffuser does not form a point on the sensor. It forms a web of sharp bright lines (caustics). That web is the PSF. Move the point sideways and the web shifts; move it closer or farther and the web changes size. A real sample is many points, so the sensor records many shifted, scaled webs added together. Given the PSF for each depth, software solves for the sample that would produce the recorded picture. Because the PSF differs by depth, one 2D picture can be decoded into a 3D stack. This is the method of Antipa et al., "DiffuserCam: lensless single-exposure 3D imaging" (Optica, 2018); see section 12.

**Forward model the software should assume** (standard for this method, per the DiffuserCam algorithm guide):

```
b = crop( sum over depths z of ( h_z convolved with v_z ) )
```

- `b`: the raw sensor picture (2D).
- `h_z`: the measured PSF for depth `z` (2D, one per depth).
- `v_z`: the unknown sample slice at depth `z`.
- `crop`: the sensor only records the central part of the full convolution.

Reconstruction minimises the mismatch between `b` and the model, with a non-negativity constraint and usually a sparsity term (total variation or L1). The reference tools use gradient descent / FISTA and ADMM.

**Light path in this build.** One red 5 mm LED does two jobs:

- *Calibration:* a printed cap pushes over the LED and holds one end of a 0.25 mm plastic optical fiber against it. The other end of the fiber is flush with the tip of the calibration rod. The glowing fiber tip is the point source.
- *Imaging:* the cap comes off and the bare LED pushes into a side port of the tower, lighting the sample from the side.

---

## 3. Hardware

| Item | Detail |
| --- | --- |
| Computer | Raspberry Pi Zero 2 W, 40-pin header soldered on. 512 MB RAM: capture only, reconstruct elsewhere. |
| Camera | Arducam 5MP OV5647 board (standard 25 x 24 mm Pi camera v1 layout), lens removed. Board measured 1.7 mm thick. Owner has ordered 2 more of the same. |
| Sensor | OV5647: 2592 x 1944 pixels, 1.4 um pixel, image area 3.6736 x 2.7384 mm, 10-bit raw Bayer, rolling shutter. |
| Diffuser A (v1.2, next) | Drops of super glue (Loctite gel) on a 22 x 22 mm microscope cover glass, 0.13-0.17 mm thick. Built 2026-11-30. Which face of the glass carries the drops is not recorded. |
| Diffuser B (v1.1, current) | Scotch double-sided tape, 12.7 mm wide, over a 10 mm window in a dedicated spacer (`tape-spacer-2mm`). Swappable with A. This is the diffuser in use. |
| Light | One red 5 mm LED + 100 ohm resistor. Red because green/blue are too dim from a 3.3 V pin. |
| Point source | 0.25 mm PMMA end-glow fiber, fed by the same LED through the fiber cap. |
| Sample carrier | Standard 1 x 3 in microscope slide (25.4 x 76.2 mm, 1-1.2 mm thick), cover glass on top of the sample. |
| Fasteners | M3 socket head screws and nuts only (owner's kit: 6/8/10/12/16/20/25/30 mm). |
| Printer | Bambu A1 mini (180 mm cube). Tower printed in black. |
| Reconstruction machines | Owner has a MacBook Pro, Mac mini and iMac. |

Sensor facts are from the Raspberry Pi Camera Module v1 hardware spec and the OV5647 product brief (section 12).

### Wiring

```
Pi pin 11 (GPIO17) --- 100 ohm --- LED long leg (+)
Pi pin 9  (GND)    --------------- LED short leg (-)
```

- Joints covered with heat-shrink. No connector, no holder.
- Hardware test without software: move the pin 11 wire to pin 1 (3.3 V); the LED should light.
- Pi GPIO is 3.3 V, max 16 mA per pin (Raspberry Pi hardware docs).
- The deck has a slot over header pins 1-18, so only those pins are reachable with the case closed.

---

## 4. Geometry the software needs

All distances are design values from CAD. None has been measured on the printed unit.

### Diffuser to sensor

- With the 2 mm spacer fitted (the default), the underside of the cover glass sits **4.4 mm above the top face of the camera PCB**.
- The sensor's light-sensitive surface sits some unmeasured height above the PCB face (the sensor package), so the true diffuser-to-sensor gap is somewhat less than 4.4 mm. **Unknown; measure or infer from PSF scale.**
- Spacers are 1, 2 and 4 mm and stack. Each millimetre of spacer adds 1 mm. A spacer must always be present because the glass sits in a pocket in the spacer.

| Spacers | Glass above PCB face | Optics screws |
| --- | --- | --- |
| 1 mm | 3.4 mm | M3 x 20 |
| 2 mm (default) | 4.4 mm | M3 x 20 |
| 1 + 2 mm | 5.4 mm | M3 x 20 |
| 4 mm | 6.4 mm | M3 x 20 |
| 4 + 1 mm | 7.4 mm | M3 x 25 |
| 4 + 2 mm | 8.4 mm | M3 x 25 |
| 4 + 2 + 1 mm | 9.4 mm | M3 x 25 |

- Openings above the sensor: holder window 14 x 14 mm, spacer window 14 x 14 mm (10 x 10 mm in the tape spacer), lid aperture 8 x 6 mm.

### Sample depths

The tower has four slide slots. The **sample plane is the top face of the slide**.

| Marked level | Sample plane above the cover glass | Calibration rod hole |
| --- | --- | --- |
| 10 | about 9.3 mm | 10 |
| 20 | about 19.3 mm | 20 |
| 30 | about 29.3 mm | 30 |
| 40 | about 39.3 mm | 40 |
| (rod parked) | tip about 48 mm up, clear of all levels | P |

Why 9.3 and not 10: the camera board turned out to be 1.7 mm thick, not the 1.0 mm in the vendor CAD model, so the diffuser holder was reprinted 0.7 mm taller. The tower and rod were not changed, so every level is 0.7 mm closer to the diffuser than its label. The rod and the slots still agree with each other, which is what calibration needs.

- These distances assume the 2 mm spacer. A different spacer stack shifts all of them by the difference.
- **v1.1 (tape), measured in the `diffusercam-v1-tape` assembly:** the tape sits 4.2-4.3 mm above the camera PCB's top face, and the lid aperture is 0.7 mm above the tape. The sample plane is the marked level minus 0.6 mm above the tape: about 9.4, 19.4, 29.4 and 39.4 mm.
- **Calibration depth offset (from the CAD, not yet checked on the real rod):** the CAD puts the centre of each rod pin hole level with the roof. A real M3 pin rests *on* the roof, which lifts the rod by about one pin radius, so the fiber tip is probably about 1.35 mm above the sample plane. Check it with calipers.
- The rod puts the fiber tip on the tower's centre line only. There is no off-axis calibration.
- The slide slots are 26.2 mm wide and 5.0 mm tall, so the slide can sit loosely in height. Expect up to a few millimetres of depth error unless the slide is pressed to the bottom of the slot.
- The LED port axis is 3.0 mm above the sample plane at each level.

---

## 5. Assembly

Full instructions with exploded views and part sheets are in `manuals/DiffuserCam-v1-Assembly-Guide-RevD.pdf` (21 pages). Summary:

| Step | What happens | Picture |
| --- | --- | --- |
| 1. Load the tray | Four M3 nuts slide into slots on the tray's short ends. Pi sits on four pegs, components up. | `images/assembly-steps/step1.png` |
| 2. Close the Pi case | Camera cable into the Pi, out through the end notch. Deck goes on, four M3 x 10 screws. | `step2.png` |
| 3. Mount the camera | Four nuts into the deck's long-edge slots. Sensor base on the deck. Camera board on its four pegs, sensor up. | `step3.png` |
| 4. Build the optics stack | Diffuser holder over the camera, spacer(s) pocket up, cover glass in the pocket, aperture lid ring down. Four M3 x 20 screws from the top. | `step4.png` |
| 5. Fit the shroud tower | Tower lowers over the stack, cable notch toward the cable. Held by gravity and fit, not screwed. | `step5.png` |
| 6. Calibrate with the fiber | Fiber in the rod groove, fiber cap on the LED, M3 x 16 pin through a depth hole, rod down through the roof. | `step6.png` |
| 7. Load the sample and light it | Rod pin to P, LED into the port at the slide's level, plugs in the other three ports, slide through the slot. | `step7.png` |

Two design details worth knowing:

- **Nuts are captive.** Each nut slides sideways into a slot with 2 mm of solid plastic above it, so tightening pulls the nut against the part it holds.
- **The glass is clamped.** It sits in a 22.3 x 22.3 x 0.6 mm pocket in the spacer and a 0.6 mm raised ring under the lid presses on it. Overtightening can crack it.

**The Rev D assembly PDF is slightly stale.** It predates three changes: diffuser holder now 7.7 mm tall (PDF says 7), sensor base pegs now 2.5 mm, tower slide slots now 5.0 mm tall (PDF says 1.8). It also does not cover the tape diffuser. The procedure is unchanged.

### Printed parts

Images of each part are in `images/parts/`.

| Part id | What it is | Size | Version |
| --- | --- | --- | --- |
| `pi-tray` | Bottom of the Pi case | 82 x 43 x 14.6 mm | v3 |
| `deck` | Pi case lid and mount for the optics | 82 x 43 x 5.6 mm plate, 8.9 mm posts | v3 |
| `sensor-base` | Locates the camera board on four pegs | 43 x 37 mm | v5 |
| `diffuser-holder` | Dark housing over the camera, 14 mm window | 43 x 37 x 7.7 mm | v5 |
| `spacer-set` / `spacer-2mm` | 1, 2, 4 mm spacers with the glass pocket | 43 x 37 mm | v3 |
| `tape-spacer-2mm` | 2 mm spacer for the tape diffuser, 10 mm window | 43 x 37 x 2 mm | v2 |
| `aperture-lid` | 8 x 6 mm aperture, clamp ring underneath | 43 x 37 x 2.6 mm | v3 |
| `shroud-tower` | Dark box, 4 slide slots, 4 LED ports, rod guide | 54.6 x 48.6 x 77.5 mm | v5 |
| `cal-rod` | Carries the fiber; pin holes 10/20/30/40/P | 66 x 10 x 10 mm | v2 |
| `led-plug` | Blanks an unused LED port (4 printed) | 8.5 dia x 11.6 mm | v2 |
| `fiber-cap` | Holds the fiber against the LED | 9 dia x 10 mm | v1 |

---

## 6. Where the CAD lives

The parts are not files in this folder. They are build123d 0.13 Python scripts stored in **MerriCAD** (also called Merrivile), the owner's own CAD app at `https://merry.beenex.company`, reached through an MCP connector.

- Project: **"DiffuserCam v1"**, id `9ff0fc1a-448`.
- Assemblies: `diffusercam-v1` (glass diffuser, v13) and `diffusercam-v1-tape` (tape diffuser, v4).
- An agent with the MerriCAD connector can read any part with `read_part(project, part)` and measure with `inspect`. An agent without it cannot see the CAD; the numbers in this file are then the reference.
- Vendor models in the library: `pi-zero-2w`, `arducam-5mp`. The Arducam model is wrong about PCB thickness (1.0 vs the real 1.7 mm).
- Saved CAD preferences: "Prints in PETG; press fits get 0.2 mm clearance." and "Metric only. Prefer M3 hardware wherever it is strong enough."
- Practical notes from this build: export links expire after 1 hour; a full assembly interference check times out because the Pi model has 268 solids, so check specific pairs with `inspect` instead.

If the geometry has to change, change it there, and keep it printable on the A1 mini without supports where possible.

---

## 7. Operating procedure

Full version: `manuals/DiffuserCam-v1-Operating-Manual-RevA.pdf` (10 pages). Short version:

1. **Dark.** Dark room or black cloth. Plugs in every LED port that has no LED. Black tape over unused slide slots. Rod in the roof guide.
2. **Calibrate.** LED out of the tower with the fiber cap on. All four ports plugged, no slide. Pin in rod hole 10, capture; then 20, 30, 40. One dark frame (LED off).
3. **Image.** Rod pin to P. Cap off. Slide into a slot, LED into the port at the same level. Capture. Dark frame at the same shutter value.
4. **Reconstruct** on a computer.

**The rule:** after calibrating, do not open the lid or touch the diffuser. If that happens, calibrate again. Also recalibrate after swapping glass for tape, changing a spacer, changing LED colour, or removing the camera board.

---

## 8. Software: what exists

Two small scripts, both in `software/`. Neither has been run on the real unit.

### `shot.py` (runs on the Pi)

```
python3 shot.py <name> <shutter_microseconds> [dark]
```

- Turns the LED on through `gpiozero` (GPIO17), waits 0.5 s, runs `rpicam-still` with `--raw --immediate --nopreview --shutter <us> --gain 1 --awbgains 1,1 --denoise off`, turns the LED off.
- Writes `<name>.jpg` and `<name>.dng`. The DNG is the raw Bayer frame.
- Adding any third word keeps the LED off (dark frame).
- Why these flags: explicit gain and white-balance gains switch off the camera's auto-exposure and auto-white-balance; `--raw` saves the unprocessed sensor data. Both per the Raspberry Pi camera docs.
- Status: written from the documentation. Not run on a Pi.

### `prep.py` (runs on the computer)

```
python3 prep.py dark.dng sample.dng psf_10.dng psf_20.dng psf_30.dng psf_40.dng
```

- Reads each DNG with `rawpy`, prints its peak value against the sensor white level, sums each 2 x 2 Bayer cell into one grey pixel (2592 x 1944 becomes 1296 x 972, 2.8 um effective pixel), subtracts the dark frame, clips at zero.
- Writes `sample.png` (16-bit), one 16-bit PNG per PSF, and `psf_stack.npy` shaped `(depth, height, width, 1)`.
- Status: logic run once on random fake data with a stand-in for `rawpy`. Never run on a real DNG.
- Known shortcuts: one dark frame is used for every file even if shutters differ; PNGs are each normalised to their own maximum, so relative brightness between files is lost in the PNGs (the `.npy` keeps real values).

### File naming in use

`psf_10`, `psf_20`, `psf_30`, `psf_40` for calibration; `dark` or `dark_<something>` for dark frames; `<sample>_<level>` for samples, for example `leaf_20`. Work folder on the Pi: `~/diffusercam`.

### Planned reconstruction route (not yet tried)

- **Flat image at one depth:** the DiffuserCam tutorial code (`admm.py` / `gd.py` with a YAML config naming the PSF image and the data image).
- **3D over the four depths:** LenslessPiCam, `scripts/recon/gradient_descent.py input.psf=psf_stack.npy input.data=sample.png`. Its documentation says the PSF must be shaped (depth, height, width, channels), supplied as `.npy`/`.npz`, and that 3D is supported by gradient descent and APGD but not ADMM.

---

## 9. What is known, what is guessed, what is unknown

**Known**

- The hardware is assembled and the LED wiring was explained to the owner; they soldered it.
- Camera PCB is 1.7 mm thick (measured by the owner).
- The slide + sample + cover glass stack did not fit the original 1.8 mm slots; the tower was reprinted with 5.0 mm slots.

**Guessed**

- Starting shutter of 20000 us. Pure guess.
- That a 2 mm spacer gives a usable PSF. Chosen as a middle value, not from optics.
- That four depths 10 mm apart are a useful 3D sampling.
- That the fiber tip is small enough to act as a point. 0.25 mm at 9-39 mm away is not obviously small compared with the detail the camera could resolve.

**Unknown**

- Whether the Pi sees the camera at all.
- Whether the glue-drop diffuser produces sharp caustics or a blur. Super glue can dry hazy.
- Real diffuser-to-sensor distance.
- Whether the side-lit sample gives enough signal, and how much LED light reaches the sensor directly without passing the sample.
- Whether the tower is light-tight.
- DNG details for this sensor under `rpicam-still` (black level, white level, Bayer order). `prep.py` prints the white level; check it.

---

## 10. Suggested work for the coding agent

In the order that reduces risk fastest. Keep each piece small.

1. **Get one real frame.** Confirm `rpicam-hello --list-cameras` shows `ov5647`, run `shot.py`, look at the JPG and DNG. Fix `shot.py` if anything is off.
2. **Make brightness measurable.** A tiny check that reads a DNG and prints peak, white level, black level and percent of saturated pixels, so exposure is set by numbers, not by eye.
3. **Capture the four PSFs and judge them.** Sharp thin lines in many directions on black is good. A useful numeric check is the PSF autocorrelation: a narrow, round central peak means good resolving power (DiffuserCam building guide).
4. **Run `prep.py` on real data and fix it.**
5. **2D reconstruction at one depth** with one PSF. Start with a simple sample.
6. **3D reconstruction** with the four-PSF stack.
7. **One command per job.** The end state the owner will like: `calibrate`, `shoot <name> <level>`, `reconstruct <name>`, each prompting for the one physical action needed ("move the pin to 20, press Enter").
8. **Later, if results justify it:** interpolating PSFs between measured depths by scaling; RGB instead of grey; a live preview for alignment.

Constraints: capture on the Pi, reconstruct on a Mac. Pi Zero 2 W has 512 MB RAM. Raspberry Pi OS Bookworm or newer (`rpicam-*` tools; the older `libcamera-*` and `raspistill` names are obsolete). Reconstruction memory grows with image size; the DiffuserCam guide suggests downsampling by 4 on a 4 GB machine.

---

## 11. Decision history

Short, so nobody re-proposes what was already rejected.

| Decision | Reason |
| --- | --- |
| Glue drops on cover glass as the first diffuser | Owner's choice; has 100+ cover glasses. Tape added later as a swappable second option because the DiffuserCam team uses tape. |
| Fiber on a rod for the point source | Owner had tried foil pinholes and found them "frustratingly inconsistent". |
| One LED, not several with a driver chip | A DiffuserCam needs one light. The multi-LED design was over-building and was withdrawn. |
| LED pushes bare into a 5.1 mm port | A printed LED/resistor pod was "way too complex". Heat-shrink only. |
| Four LED ports, one per slide level | The light should skim the sample plane, so the port moves with the slide. |
| Side-slide captive nut slots | Owner spotted that nuts in open pockets would pull out. |
| Glass in a pocket, clamped by a lid ring | Owner asked whether the glass was locked. It was not. |
| Tray 3.6 mm taller, slot in the deck | The Pi has its header soldered on. |
| Holder 0.7 mm taller, pegs 2.5 mm | Real PCB is 1.7 mm, model said 1.0 mm. Only the holder was reprinted. |
| Slide slots 5.0 mm tall | Slide + sample + cover glass did not fit 1.8 mm. |
| Mechanical first, software later | Owner's call on 2026-11-26. |

---

## 12. Sources

**The method**

- Antipa, Kuo, Heckel, Mildenhall, Bostan, Ng, Waller. "DiffuserCam: lensless single-exposure 3D imaging." Optica 5(1), 1-9 (2018). Preprint: https://arxiv.org/abs/1710.02134 (PDF: https://arxiv.org/pdf/1710.02134)
- DiffuserCam "Build your own" tutorial: https://waller-lab.github.io/DiffuserCam/tutorial
- Quick-start (tape diffuser): https://waller-lab.github.io/DiffuserCam/quickstart.html
- "How to Build a (Pi) DiffuserCam", Biscarrat and Parthasarathy, 2018 (PDF): https://waller-lab.github.io/DiffuserCam/tutorial/building_guide.pdf
- "DiffuserCam: Lensless Imaging Algorithms", same authors (PDF): https://waller-lab.github.io/DiffuserCam/tutorial/algorithm_guide.pdf
- Gradient descent notebook: https://waller-lab.github.io/DiffuserCam/tutorial/GD.html
- ADMM notebook: https://waller-lab.github.io/DiffuserCam/tutorial/ADMM.html
- Tutorial code: the building guide names the repository `Waller-Lab/DiffuserCam-Tutorial` on GitHub.

**A maintained toolkit**

- LenslessPiCam code: https://github.com/LCAV/LenslessPiCam
- Documentation: https://lensless.readthedocs.io/en/stable/
- Reconstruction API and the 3D example: https://lensless.readthedocs.io/en/stable/reconstruction.html
- Paper: Bezzam, Kashani, Vetterli, Simeoni. "LenslessPiCam: A Hardware and Software Platform for Lensless Computational Imaging with a Raspberry Pi." https://arxiv.org/abs/2206.01430 (JOSS, doi 10.21105/joss.04747)
- Measuring a PSF and raw data on a Pi (article): https://medium.com/@bezzam/measuring-a-diffusercam-psf-and-raw-data-b01ee29eda4
- Building a tape lensless camera (article): https://medium.com/@bezzam/building-a-diffusercam-with-the-raspberry-hq-camera-cardboard-and-tape-896b6020aff6

**The Pi and the sensor**

- Raspberry Pi camera software (`rpicam-still`, `--raw`, `--shutter`, `--gain`, `--awbgains`, `config.txt` overlay for OV5647): https://www.raspberrypi.com/documentation/computers/camera_software.html
- Raspberry Pi hardware, GPIO voltage and current limits: https://www.raspberrypi.com/documentation/computers/raspberry-pi.html
- OV5647 product brief (PDF): https://static.sparkfun.com/datasheets/Dev/RaspberryPi/OV5647.pdf
- Arducam OV5647 page: https://www.arducam.com/docs/Raspberry-Pi-Camera/Native-camera/5MP-OV5647/

**Facts taken from those sources and used above**

- `--shutter` is in microseconds; `--raw` saves a DNG next to the output image; setting `--awbgains` disables auto white balance; if no camera is detected, `camera_auto_detect=0` plus `dtoverlay=ov5647` in `/boot/firmware/config.txt` is the manual setting for this sensor.
- The DiffuserCam guide's exposure rule is that no pixel should sit at its maximum value, and its sign of a good PSF is sharp thin caustic lines with a narrow autocorrelation peak.
- LenslessPiCam recommends Python 3.11.

---

## 13. Files in this folder

```
HANDOFF.md                                   this file
software/shot.py                             capture script for the Pi (untested)
software/prep.py                             DNG to PNG / NPY conversion (untested on real data)
manuals/DiffuserCam-v1-Assembly-Guide-RevD.pdf     assembly steps + part sheets (slightly stale, see section 5)
manuals/DiffuserCam-v1-Operating-Manual-RevA.pdf   calibrate, capture, reconstruct
images/assembled.png                         the whole unit
images/section-centre-line.png               section through the tower and optics
images/assembly-steps/step1..7.png           exploded view per assembly step
images/parts/*.png                           one view of each printed part
```

Not in this folder: the CAD sources (in MerriCAD, section 6), the papers themselves (links in section 12), and any real captures (none exist yet).
