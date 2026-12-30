# HERO+ LCD: stabilisation in the camera, a new menu, filters

[繁體中文](README.md) | **English**

**Other models:** [GoPro HERO3 Black](../README.en.md)

For the **GoPro HERO+ LCD with firmware HD3.21.02.00 (version 2.00) only**. Do not mix these files with the HERO3 files and do not put them into any other camera.

Everything lives on the memory card. Nothing is flashed and the camera's firmware is not changed. Delete the files from the card, switch the camera on, and it is stock again.

**This is not made by GoPro** and has no connection to GoPro, Inc. Use it at your own risk.

![Mode menu with the stabiliser switch and the filters](images/mode-menu.png)

| Feature | On a real camera |
|---|---|
| Stabilisation | Version 4 filmed four clips; 61% of the walking shake was left. The current version 6 has filmed one clip: it recorded normally and was correcting, but the effect has not been measured |
| Touch menu with swipe gestures (in Traditional Chinese) | Used, works |
| Stabiliser switch in the menu | The camera recorded normally with it installed. Switching, and remembering the choice, are not confirmed yet |
| Filters | **Not tried yet**, only tested in an emulator |

## What the stabilisation does

![Curves of real footage before and after stabilisation](images/stabilise-before-after.en.png)

This is footage that version 4 corrected inside the camera while recording (1080p at 30 fps, walking indoors). The closer the orange line is to 0, the steadier the picture.

- Shake left while walking: 53% sideways, 73% up and down, 61% together.
- Version 4 has a weakness: tiny jitters got about twice as strong as without stabilisation. Version 6 is softer. Calculated on a computer with real footage, it has far fewer visible jumps and leaves about the same amount of shake.
- It does not help with fast turns and cannot correct rotation. This camera has no motion sensor and each correction arrives two frames late, so it **does not reach the level of newer GoPros**.
- The picture is enlarged about 1.1 times while it is on.

| Video mode | Stabilisation |
|---|---|
| 1080p at 30 fps | Yes |
| 1080p at 25 fps | Should work, never filmed |
| 1080p at 60 or 50 fps | It will try, never filmed, smaller effect. Film something unimportant first |
| 720p, 720p SuperView, photos, time lapse | No, same as stock |

## Read this first

- **Do not take the card out or connect USB while the camera is on** (with the new menu). The menu's pictures are read from the card, and the camera stops if it cannot find them.
- The battery cannot be removed. If the camera does not react at all, [hold the power button for 8 seconds](https://www.ifixit.com/Wiki/GoPro_HeroPlus_LCD_Troubleshooting) to reset it, then take the card out and delete the files.
- Back up the card first, and try it at home before you rely on it.

## Stabilisation only

Download the whole project (Code → Download ZIP on the [project page](https://github.com/willyggyy/gopro_hero3_black_custom_firmware)). Copy the three files in `hero-plus-lcd/stabiliser-card/card/` to the top level of the memory card, put it back and switch the camera on.

Then record as usual; every clip is stabilised. Without the new menu there is no switch: to turn it off, delete the three files.

## Stabilisation, new menu and filters

The menu files contain pictures that belong to GoPro, so they cannot be offered here. You make them on your own Windows computer in about half a minute. The menu is in Traditional Chinese only.

1. Install [Python](https://www.python.org/downloads/) and [Node.js](https://nodejs.org/), then run `python -m pip install numpy pillow pycparser llvmlite`.
2. Download the [official firmware UPDATE.zip](https://device-firmware.gp-static.com/15/HD3.21/camera_fw/02.00/UPDATE.zip) (20 MB) from GoPro's server. Do not unpack it. Put it into `firmware-stock/hero-plus-lcd/download/` in the project folder and create that folder if it is missing.
3. In the project folder run `python hero-plus-lcd\build.py`. It checks the download first.
4. Copy **everything inside** `hero-plus-lcd/card/` to the top level of the memory card, put it back and switch the camera on. The stock screen shows briefly before the new one appears.

The font is Noto Sans TC, which comes with Windows 11 (`C:/Windows/Fonts/NotoSansTC-VF.ttf`). If you do not have it, get it from [Google Fonts](https://fonts.google.com/noto/specimen/Noto+Sans+TC) and change `FONT` in `menu/letters.py`.

`hero-plus-lcd/card-arrows/` is a spare version: arrows to turn pages, no gestures, no stabiliser switch and no filters. Stabilisation is always on there.

### Gestures

![Gestures, recorded in the emulator](images/gestures.gif)

| Where | Swipe | What it does |
|---|---|---|
| Main screen | Left | Settings of the current mode |
| Main screen | Right | Modes, stabiliser switch, filters |
| Main screen | Up | Last shot |
| Main screen | Down | Camera settings |
| Settings page | Up, down | Turn the page |
| Settings page | Right | Back or leave |
| Mode menu | Left | Close |

There are no gestures while recording; touch works as stock.

### Stabiliser switch and filters

- **防抖 (stabilisation)** is at the lower left of the mode menu. Tap to switch. It counts from the next clip on.
- **濾鏡 (filter)** is to the right of it. Tap for the next one, hold for about a second to go back to stock colours. In order: 原色 stock, 鮮明 vivid, 清透 clear, 萊卡 Leica style, 電影 cinema, 底片 film, 黑白 black and white, 水下 underwater, 平光 flat. The recipes are those of the [HERO3 filters](../README.en.md#filters-and-colour). "Leica style" is our own mix, not an official colour profile.
- A filter is recorded into videos and photos and cannot be removed later.
- Both choices are kept on the card (`stab.set`, `look.set`) for the next start.

## If the picture freezes

Press stop, **do not switch the camera off**, and record again. The program changes to another method by itself and remembers it. After three freezes it turns stabilisation off. To start over, delete `stab.set` from the card.

## Back to stock

Switch the camera off and delete `autoexec.ash`, `stab1.bin`, `stab2.bin`, `menu1.bin` to `menu3.bin`, `look0.bin` to `look8.bin` and `resource` from the top level of the card. You can also delete `stab.set`, `look.set` and `stab?.log`, which the camera wrote.

## Reporting problems

Write to [Issues](https://github.com/willyggyy/gopro_hero3_black_custom_firmware/issues) with the video mode and, if they are on the card, `stab?.log`, `dsp1.log` and `dsp2.log`. **`stab?.log` contains one very small black and white picture taken while recording, in which the outline of the scene can be seen.** Leave it out if you do not want that public. The logs are rewritten at every start, so copy them to a computer first.

## Development

| Folder | Contents |
|---|---|
| `build.py`, `check.py`, `tests.py` | Make the card files, check the joined card, run all tests |
| `stabiliser-card/` | Stabilisation: `src/stab.c` runs in the camera, `card/` holds the finished files |
| `menu/` | Menu, gestures and filters: `src/follow.c` runs in the camera |
| `tools/`, `reading-tools/` | Emulator and tools for reading the firmware |
| [`firmware-notes.md`](firmware-notes.md) | Features found in the firmware but not built yet, such as time-lapse video and a linear view (in Chinese) |

- Tests: run `build.py`, then `python hero-plus-lcd\tests.py`, two to three minutes. They run the camera's own firmware in an emulator, so no camera is needed. They also need `python -m pip install opencv-python`.
- After changing `stab.c`, make the three files again with `python hero-plus-lcd\stabiliser-card\src\build.py hero-plus-lcd\stabiliser-card\card`, then run `build.py`.
- The `shake*.npy` files in `stabiliser-card/src/` hold shake measured from real footage, used to tune the stabiliser. They are numbers only and contain no pictures.
