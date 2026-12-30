# cynove-usbcam

*[Lire en français](README.md)*

A small Python driver to reuse **Cynove USBCAM MIC 2M** USB cameras (`MICV3-9131`, USB `17db:9195`, Micron MT9D131 sensor) on a modern computer.

In the Windows Device Manager, the hardware ID reads **`USB\VID_17DB&PID_9195`**.

These cameras are found in old equipment such as opticians' measuring mirrors. They advertise themselves as webcams but do not follow the UVC standard, so Windows, macOS and Linux detect them and show nothing. This project talks to the camera directly over USB: no old system, no kernel module.

A picture taken with the camera and the viewer, at 800 × 600, unedited:

![White model car on its stand](docs/images/exemple.jpg)

## Quick start

Python 3.9 or later.

**Windows**: plug the camera in, open [Zadig](https://zadig.akeo.ie/), tick *Options → List All Devices*, select **MICV3-9131**, **check that the USB ID reads `17DB 9195`**, choose **WinUSB** and install. Picking the wrong line would replace another device's driver. Then:

```
python -m pip install -r requirements.txt
python visionneuse.py
```

**Linux**: `sudo python3 visionneuse.py`

The live picture opens at <http://127.0.0.1:8765>. Add `1280` or `1600` to the command for a larger picture.

## In your own program

Copy `cynove.py` into your project:

```python
import cynove

with cynove.Camera(800) as cam:     # 800, 1280 or 1600 pixels wide
    cam.regler("exposition", 80)    # change a setting
    image = cam.lire()              # next frame, UYVY bytes, 2 per pixel
```

| Setting | Values | Effect |
|---|---|---|
| `exposition` | 10–150 | brightness targeted by auto exposure |
| `pose` | 0–80 | exposure time in ms, 0 = automatic |
| `antistries` | 0, 50, 60 | mains frequency, removes bands caused by lighting (use 60 in North America) |

`webcam.py` forwards the picture to a virtual camera (OBS Studio, v4l2loopback) for use in Teams, Zoom and others.

## Status

Tested on a real camera at 800 × 600 on Windows 11 (over an hour, with one automatic recovery) and Linux Mint 27, at about 11 frames per second. The larger sizes were only tested against a simulated camera. macOS is untested. Reports and pull requests are welcome.

The code comments, the [step-by-step guide](docs/GUIDE.md) and the [protocol notes](docs/PROTOCOLE.md) are in French.

## Licence

**GPL v2**. The USB sequences come from studying Cynove's GPL Linux driver `ovcynove` (version 215) by Jean-Philippe François and Damien Lebrun. This project is independent and is neither affiliated with nor endorsed by Cynove.
