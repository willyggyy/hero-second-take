# Hero: Second Take

**Old GoPros, take two!** Unofficial upgrades for the HERO3 Black and HERO+ LCD: picture quality, filters, stabilisation.

[繁體中文](README.md) | **English**

**Other models:** [GoPro HERO+ LCD](hero-plus-lcd/README.en.md) (stabilisation inside the camera, a new touch menu, filters)

Makes the GoPro HERO3 Black from 2012 film more clearly and handle more easily: picture tuning and filters that work straight from the memory card, a remote control app for your phone, and stabilisation on your computer.

This page is for the **GoPro HERO3 Black with firmware HD3.03.03.00** only. Files for different models must not be mixed. The app and the computer program are in Traditional Chinese; this page gives the Chinese labels with their meaning.

The memory card version has been confirmed by filming with a real camera (2026-12-25, 960p at 48 fps, indoors at night): bit rate 30 → 35 Mb/s, real shutter time about 1/48 → 1/98 s, half the motion blur.
Detail and noise were chosen by comparing six settings filmed with the same camera: fine texture in a still picture is about 20% clearer than stock, and grain is about 20% stronger, which is the price of the faster shutter.
Version 1.6 of the app and card was tested with a real camera and phone (2026-12-27, indoors, Galaxy S24+):

| | Stock | 1.6 |
|---|---|---|
| Live picture | 30 fps, about 0.25 s late | 60 fps, about 0.15 s late; 120 fps and about 0.12 s with 極速 (fastest) |
| Smoothness on the phone | – | Nearly every frame is shown at 60 and 120 fps; the longest pauses are mostly under 0.06 s |
| Changing the filter | No filters | About 0.3 s, no restart |
| Opening the album | – | About 3 s with 300 files on the card |
| Live picture while recording | No | At 1080p and 720p |
| When the whole camera hangs | Camera and Wi-Fi switch off after a good minute | Back to standby after a good minute; the phone can wake it again, no need to pull the battery |

(The delay is measured from the lens to a computer screen and includes about 0.03 s of that screen itself.)

**Not tried yet:** daylight, darker places, iPhones and other makes of phone, the time-lapse folder that is new in 1.7, whether a camera switched on with its button restarts by itself after a hang, and the flash files. Please try the memory card before you think about flashing.

**If you used version 1.2 or older, download again and replace both the app and the files on the card with 1.7.** With the old versions the whole camera can hang when recording 480p at 240 fps, even without the app. With 1.2 the camera also restarts by itself a few seconds after the app connects. If you flashed your camera with an old flash file, make it again with 1.7 and flash once more.

**Memory cards:** one 64 GB card used for testing stopped at the logo in this camera, restarted in the middle of recording and lost the video. Cards of 8 GB and 128 GB worked.

**This is not made by GoPro** and has no connection to GoPro, Inc.; GoPro and HERO are their trademarks. Use it at your own risk, above all the flashing in step 4.

**Download:** press Code → Download ZIP at the top of the [project page](https://github.com/willyggyy/hero-second-take), unpack it and follow the steps below.

**Help testing:** if you have a HERO3 Black too, the items under "Not tried yet" are what is needed most. Please write to [Issues](https://github.com/willyggyy/hero-second-take/issues) with the recording mode, the light, and `h3b/log.txt` from the card.

## 1. Try the memory card first (no flashing, take the card out to undo)

1. Format the memory card in the camera.
2. Copy **everything inside** `sdcard/` to the top level of the card (`autoexec.ash`, `app`, `h3b`).
3. Put the card back and switch the camera on. Within about 30 seconds the front and back red lights flash quickly in turn for a few seconds: the settings are in place. **Start recording after the flashing has stopped.** If the camera stays at the logo, try another card.
4. The camera's menu and numbers do not change; the difference is in the videos. `h3b/log.txt` on the card also keeps a record.

If an LCD back is attached, switch to another mode and back to video after the red lights have flashed, otherwise the new sharpness and detail settings do not take effect.

**To see the difference:** copy `h3b/compare.ash` to the top level of the card as `autoexec.ash` (or choose 對照錄影, comparison recording, under 畫面調校, picture tuning, in the app). The first start is stock quality and the red lights do not flash in turn: record a clip. Switch off and on, wait until the lights have flashed in turn, and record the same scene again: this clip has the new settings. Later starts all use the standard profile.

To undo everything, delete `autoexec.ash` from the card.

What the default profile (標準防抖, standard stabilisation) does:

| Item | Change |
|---|---|
| Stabilisation | The slowest shutter is one step faster (1/60 s instead of 1/30 s at 30 fps). Half the motion blur makes later stabilisation clean. The price is one step more noise in the dark |
| Bit rate | For example 1080p60 from 30 to 45 Mb/s, 1080p30 from 20 to 35 Mb/s. 480p at 240 fps stays at the stock 30: with more, the camera cannot keep up and hangs |
| Detail | Stock smooths fine texture away in the dark. From ISO 400 on, smoothing is two steps weaker; noise reduction across frames is unchanged |
| Sharpness | From ISO 400 on, the sharpness of an ISO two steps lower is used, clearer than stock. Protune, which was not sharpened at all, gets half of the standard amount |

## 2. Phone app

![The control screen](app/preview.jpg)

### Android

1. Download [HERO3.apk](https://github.com/willyggyy/hero-second-take/raw/main/HERO3.apk) with your phone, open it and install. If the phone asks about apps from unknown sources, allow it; if Play Protect does not know the developer, choose to install anyway.
2. Switch the camera on and press the Wi-Fi button on its side once. The blue light on the front flashes.
3. Open the app, press 找相機 (find camera) and choose the network that starts with GoPro in the window that opens (`GOPRO-BP…` if it was never renamed). You only choose the first time.

After that the app connects by itself. If the camera is off but its Wi-Fi is still on, the app wakes it up.

| What you want | How |
|---|---|
| Shoot | Shutter on the screen, the phone's volume keys, or a Bluetooth selfie button |
| Start recording at once | Hold the app's icon on the home screen and choose 直接錄影 (record now) |
| Change settings | The three fields of the large panel: tap the one to change. Presets and other settings are under 更多 (more) |
| Change the colours | 濾鏡 (filter) to the right of the shutter, see "Filters and colour" below |
| See what you shot | The thumbnail to the left of the shutter. The album is grouped by date; time-lapse photos are in their own folder 縮時 |
| Save to the phone | Hold a picture in the album to select several, then 存到手機 (save to phone). The files go to the gallery album HERO3, time-lapse photos to 「HERO3 縮時」. It waits when the connection drops or the camera records, then goes on |
| Finish | 收工 (done) in the settings switches off the camera and its Wi-Fi. Next time press the Wi-Fi button on the camera first |

- Connecting by itself needs Android 10 or newer. On Android 8 and 9, choose the camera's network in the phone's Wi-Fi settings; the password is `goprohero`.
- If you changed the camera's Wi-Fi name or password with the official app, press 改過相機的 Wi-Fi 名稱或密碼？ on the connection screen and enter them.
- The live picture also shows while recording 1080p and 720p (up to 60 fps), a little smaller. 2.7K, 4K, 1440p, 100 fps and above, and time lapse have none; the app shows the recording time instead.
- Shooting and the stock live picture work without the files on the card. The clear, smooth live picture, the battery percentage, album dates, filters, picture tuning and timed recording (定時錄影) need the card from step 1.
- The live picture can be changed in the settings at once and never affects the recording: 清晰 (clear) for everyday use, 極速 (fastest) with 120 fps, the shortest delay and a warmer camera, 最清晰 (clearest) with 720 lines, 省訊號 (save signal) for longer distances, 原廠 (stock) as it was. When the Wi-Fi gets slow the app goes down one level by itself and comes back later.
- **Do not hold the phone right next to the camera.** If the signal is too strong, the camera sends at its slowest speed and the preview stutters: 80 KB per second side by side, 240 KB further away. About 1 metre is best. The app tells you when it is too close and stutters, and switches to a lighter picture first.
- If the camera restarts by itself twice in a row, the live picture goes back to stock.
- Dates come from the camera's clock. The app sets it at every connection; anything shot before that may have a wrong date.
- When you update the app, copy the `sdcard/` files to the card again so that both have the same version.
- If something goes wrong, look at the connection log: 設定 → 分享連線紀錄 (settings, share connection log; only while connected) or `h3b/app.txt` on the card.

### iPhone and tablets

Prepare the card as in step 1, switch on the camera's Wi-Fi, join it and open `http://10.5.5.9:8080/videos/app/` in the browser. You can add it to the home screen. It looks like the Android version, but you join the Wi-Fi yourself and the volume keys do not work.

### Filters and colour

![Twelve filters on the same picture](images/filters.png)

(Calculated on a computer from a drawing, not filmed.)

Press 濾鏡 to the right of the shutter and choose one. The camera changes at once: the live picture, videos and photos all have these colours, also after the next start. Hold the picture to see the camera's original colours.

Tap the name to the left of the slider (for example 對比, contrast) to open the dial with all 12 controls. Swipe left and right to change the value while you watch the picture. Red is the one you are changing, white ones have been changed.

| Filter | Character |
|---|---|
| 預設 Default | A better version of the stock colours: clean whites, blue sky, green leaves and skin retuned, a little sharper |
| 萊卡 Leica style | Clear tonal steps, full reds, calm greens and blues. Our own mix after the Leica look of the Insta360 Ace Pro, not an official colour profile |
| 自然 Natural | True colours, soft highlights, fits everything |
| 鮮明 Vivid | Bluer sky and stronger colours, skin untouched. Travel, sport |
| 清透 Clear | Bright, slightly cool, clean skin. Portraits, snow |
| 電影 Cinema | Calm contrast, reduced greens. Landscape, street |
| 底片 Film | Slightly faded blacks, warm. Everyday, parties |
| 街頭 Street | Strong contrast, pale colours, keeps only reds and skin |
| 黑白 Black and white | Bright skin, dark sky |
| 夜色 Night | Suppresses coloured noise in the dark. Night scenes, lights |
| 水下 Underwater | Brings back the red that water takes away. Snorkelling, diving (not tried with real underwater footage) |
| 平光 Flat | Low contrast and saturation, for editing on a computer |

- For each one you can still set strength, brightness, contrast, highlights, shadows, fade, saturation, warmth and tint, plus the camera's own sharpness, noise reduction and shadow lift. Sharpness only affects videos.
- Photos taken in very dark places (high ISO) keep the camera's original colours; videos are not affected.
- The colours are recorded into the file and cannot be removed later. With Protune on, the result is paler.
- To go back to the stock colours, set 濾鏡強度 (filter strength) to 0. Deleting `autoexec.ash` from the card removes every change.

## 3. Stabilisation on the computer

![Curves of real footage before and after stabilisation](images/stabilise-before-after.en.png)

The chart shows the shake measured in one handheld HERO3 Black clip (indoors, 960p at 48 fps) before and after this program with its default settings. In the first 7 seconds, held normally, about 90% of it is gone. The part close to a laptop hardly improves; the reason is below.

Double-click `HERO3.bat`. It looks like the app, with an extra tab 後製 (editing). Or use the command line:

```powershell
python pc\gopro.py steady GOPR0001.MP4
```

- **Recommended for filming: 1440p at 48 fps, wide.** The extra picture at the top and bottom is room for stabilisation; the output is 1080p.
- It can also level the horizon, remove the fisheye, and make SuperView, slow motion, vertical video, noise reduction, time lapse and night composites. Help (in Chinese): `python pc\gopro.py --help`
- For very strong shake add `--strength boost`: more cropping, but steadier.
- It follows distant objects. Things close to the lens (a laptop at hand, for example) still move with your hand; that is normal.
- The original file is never overwritten.

## 4. Flashing (only when the card version works for you)

Flashing can leave the camera unable to start. The battery must be full, and the camera must not be touched meanwhile.

The flash files contain GoPro's firmware, so they cannot be offered here. You make them on your own computer (needs [Python](https://www.python.org/downloads/)):

1. Download the [official firmware UPDATE.zip](https://device-firmware.gp-static.com/4/HD3.03/camera_fw/02.39/UPDATE.zip) from GoPro's server (15 MB; the address says 02.39, the content is HD3.03.03.00). Do not unpack it. Put it into `firmware-stock/download/` in the project folder and create that folder if it is missing.
2. In the project folder run `python firmware\build.py`. It checks the download first and then puts the two flash files into `flash/`.

Then flash:

1. Copy the two files in `flash/` to the top level of the card and remove `autoexec.ash`.
2. Put the card in with the camera off, then switch it on. The screen shows that it is updating; it may restart, and it switches off when it is done.
3. Delete the two files from the card.

- **Back to the official version:** unpack `UPDATE.zip` and do the same with the three files inside.
- **The camera does not start:** rescue it over USB with [gopro-usb-tools](https://github.com/evilwombat/gopro-usb-tools), which needs a Linux computer.

## 5. A home-made screen (unfinished, do not buy parts yet)

An ESP32 touch screen that shows the live picture, controls the camera and records movement with a gyroscope for later stabilisation.

| Part | Price (seen on 2026-12-25) |
|---|---|
| [2.8 inch ESP32 touch screen board ESP32-2432S028R](https://www.taiwaniot.com.tw/product/esp32-resistive-touch-screen-development-board-with-stylus/) | NT$693 |
| [GY-521 gyroscope module](https://www.tenlong.com.tw/products/10241852870) | NT$180 |

The program is in `screen/` and has only run in a simulator on a computer. Still missing:

- the main program for the board (drivers for screen, touch, Wi-Fi and memory card), so it cannot be flashed yet
- reading the gyroscope recording in the computer stabilisation
- a wiring diagram

A free alternative: the app from step 2 on an old phone.

## What cannot be done

4K60, 10-bit, GPS, and stabilisation inside the camera while filming. This camera has no gyroscope, and by the time the chip has worked out a correction it is one or two frames late, which makes the shake worse. So stabilisation is done on the computer. (The [HERO+ LCD](hero-plus-lcd/README.en.md) can do it in the camera, with limited effect.)

## Folders

| Folder | Contents |
|---|---|
| `sdcard/` | Files to copy to the memory card |
| `flash/` | Flash files. Not on GitHub, make them as in step 4 |
| `firmware-stock/` | Official firmware. Not on GitHub, download it as in step 4 |
| `firmware/` | The changes and their tests; `python firmware\build.py` makes `sdcard/` and `flash/` again |
| `HERO3.apk` | Android app |
| `hero-plus-lcd/` | Stabilisation, menu and filters for the HERO+ LCD, with its own README |
| `images/` | Pictures for the documentation |
| `app/`, `pc/`, `screen/` | Source and tests of the app, the computer tools and the screen; `python app\android\build_app.py` makes `HERO3.apk` again |

## Development

After a change, run the tests of that part:

| Folder | Tests | Needs |
|---|---|---|
| `firmware/` | `python firmware\tests\run_all.py` | `UPDATE.zip` from step 4 |
| `app/` | `python app\tests\run_all.py` | `UPDATE.zip`, ffmpeg, Git for Windows, Node.js, JDK 17, Android SDK |
| `pc/` | `python pc\tests\run_all.py` | `UPDATE.zip`, ffmpeg, Git for Windows |
| `screen/` | `python screen\tests\test_decoder.py` | ffmpeg, the ESP32 board package of the Arduino IDE |
| `hero-plus-lcd/` | `python hero-plus-lcd\tests.py` | See [its README](hero-plus-lcd/README.en.md#development) |

- Python packages: `python -m pip install aiohttp opencv-python numpy scipy numba pycparser`
- The tests of `pc/` and `app/` need a lot of computing power and may fail on a busy computer. Run the failed one again alone to find out, for example `python pc\tests\test_bridge.py Alone.test_cancel`.
- After changing `app/index.html`, run `python app\android\build_app.py` and `python firmware\build.py` again so that `HERO3.apk` and `sdcard/` follow.
- After changing `firmware/src/live.c`, run `python firmware\src\cc.py firmware\src\live.c app\live` and then `python firmware\build.py` again.
- A `HERO3.apk` that you build has a different signature from the one here. Remove the installed app from the phone first, or yours will not install.
