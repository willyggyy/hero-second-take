# HERO3 Black 翻新

讓 2012 年的 GoPro HERO3 Black 拍得更清楚、更好操作：放進記憶卡就能套用的畫質調校、手機遙控 App、電腦防抖。

只適用 **GoPro HERO3 Black、韌體 HD3.03.03.00**。
記憶卡版已經在真的相機上錄影確認（2026-12-25，960p 48 張/秒，室內晚上）：位元率 30 → 35 Mb/s，實際快門約 1/48 → 1/98 秒，動態模糊減半。
細節和雜訊是用同一台相機連拍六種設定比較後選的：靜止時的細紋比原廠清楚約二成，畫面顆粒比原廠多約二成，這是快門變快的代價。
**還沒在真的相機上試過：** 白天、更暗的地方、其他錄影模式、App 和刷機檔。請先試記憶卡，再考慮刷機。
App 只在電腦上對著模擬相機測過（模擬相機用的是官方韌體自己的程式碼），Android 版還沒在真的手機上跑過。

**記憶卡：** 測試用的一張 64 GB 卡在這台相機上會卡在 logo，錄影中途重開，影片也沒存下來；換成 8 GB 和 128 GB 的卡就正常。

**這不是 GoPro 官方的東西**，和 GoPro, Inc. 沒有關係，GoPro 和 HERO 是他們的商標。使用風險自負，尤其是第 4 步的刷機。

**下載：** 按[專案頁面](https://github.com/willyggyy/gopro_hero3_black_custom_firmware)上方的 Code → Download ZIP，解壓縮後照下面的步驟做。

**幫忙測試：** 你也有 HERO3 Black 的話，最需要的就是上面「還沒在真的相機上試過」的那些。結果請寫到 [Issues](https://github.com/willyggyy/gopro_hero3_black_custom_firmware/issues)，附上錄影模式、光線，和卡片裡的 `h3b/log.txt`。

## 1. 先試記憶卡（不刷機，拿掉卡片就還原）

1. 用相機把記憶卡格式化。
2. 把 `sdcard/` 裡面的**所有東西**複製到卡片最外層（`autoexec.ash`、`app`、`h3b`）。
3. 卡片放回相機，開機。約 30 秒內前後紅燈會輪流快閃幾秒，代表設定已套用，**閃完再開始錄影**。如果一直停在 logo，先換一張記憶卡試試。
4. 相機選單和數字不會改變，差別在錄出來的影片。卡片裡的 `h3b/log.txt` 也會留下紀錄。

有裝 LCD 背屏的話，紅燈快閃後要先切換一次模式再切回錄影，新的銳度和細節設定才會生效。

**想看差別：** 把 `h3b/compare.ash` 複製成卡片最外層的 `autoexec.ash`（或在 App 的「畫面調校」選「對照錄影」）。第一次開機是原廠畫質，紅燈不會輪流閃，先錄一段。關機再開，等前後紅燈輪流閃完，再錄一次同樣的畫面，這段就是新設定。之後開機都是標準防抖。

要還原，刪掉卡片上的 `autoexec.ash` 就好。

預設的「標準防抖」做了這些事：

| 項目 | 改變 |
|---|---|
| 防抖 | 最慢快門快一級（30 張/秒時由 1/30 變 1/60 秒），動態模糊減半，後製防抖才乾淨。代價是暗處會多一級雜訊 |
| 位元率 | 例如 1080p60 由 30 變 45 Mb/s，1080p30 由 20 變 35 Mb/s |
| 細節 | 原廠在暗處會把細紋抹掉。ISO 400 以上改用低兩級的平滑強度，多張畫面之間的降噪不變 |
| 銳度 | ISO 400 以上用低兩級的銳度。Protune 原本完全不銳化，改成標準的一半 |

## 2. 手機 App

![操控畫面](app/preview.jpg)

### Android

1. 用手機下載 [HERO3.apk](https://github.com/willyggyy/gopro_hero3_black_custom_firmware/raw/main/HERO3.apk)，打開安裝。手機問能不能安裝不明來源的 App，選允許；Play 安全防護說不認識這個開發者，選仍要安裝。
2. 打開相機，按一下側邊的 Wi-Fi 鍵，正面的藍燈會閃。
3. 打開 App，按「找相機」，在跳出的視窗選 `GOPRO-BP` 開頭的網路。只有第一次要選。

之後打開 App 就會自己連上。相機關著但 Wi-Fi 還開著時，App 會把它叫醒。

| 想做什麼 | 怎麼做 |
|---|---|
| 拍攝 | 按畫面上的快門、手機音量鍵，或藍牙自拍鈕 |
| 馬上開始錄 | 長按手機桌面上的 App 圖示，選「直接錄影」 |
| 改設定 | 直接點畫面上的數字；下面那排是常用組合；其他的在「更多」 |
| 存到手機 | 相簿裡長按可以一次選好幾個，按「存到手機」，檔案在手機相簿的 HERO3 資料夾。斷線或錄影時會等一下，再接著傳 |
| 不拍了 | 設定裡按「收工」，相機和它的 Wi-Fi 都會關。下次先按相機側邊的 Wi-Fi 鍵 |

- 自動連線需要 Android 10 以上。Android 8、9 要自己到手機的 Wi-Fi 設定選相機的網路，密碼 `goprohero`。
- 用官方 App 改過相機的 Wi-Fi 名稱或密碼：在連接畫面按「改過相機的 Wi-Fi 名稱或密碼？」填進去。
- 錄影中沒有即時畫面，這是相機的限制。
- 即時畫面和拍攝不需要記憶卡裡的檔案。「畫面調校」和「定時錄影」要有第 1 步的卡片。
- 有問題時，把連線紀錄拿來看：設定 → 分享連線紀錄（連著相機時才進得了設定），或記憶卡裡的 `h3b/app.txt`。

### iPhone、平板

照第 1 步準備卡片，打開相機的 Wi-Fi，連上去，用瀏覽器開 `http://10.5.5.9:8080/videos/app/`，可以加到主畫面。畫面和 Android 版一樣，只是要自己連 Wi-Fi，也不能用音量鍵。

## 3. 電腦防抖

雙擊 `HERO3.bat`，畫面和 App 一樣，多一個「後製」分頁。也可以用指令：

```powershell
python pc\gopro.py steady GOPR0001.MP4
```

- **拍攝建議：1440p 48 張/秒、寬。** 上下多出來的畫面留給防抖，輸出成 1080p。
- 還能做水平校正、去魚眼、SuperView、慢動作、直式影片、降噪、縮時、夜景合成。說明：`python pc\gopro.py --help`
- 晃得很厲害時加 `--strength boost`，裁切較多，但更穩。
- 防抖以遠處的景物為準。貼近鏡頭的東西（例如手邊的筆電）還是會隨手的移動而晃，這是正常的。
- 不會覆蓋原檔。

## 4. 刷機（確定記憶卡版沒問題才做）

刷機可能讓相機開不了機。電池要充滿，過程中不要碰相機。

刷機檔裡面有 GoPro 的韌體，不能放在這裡給人下載，要在自己的電腦上產生（需要 [Python](https://www.python.org/downloads/)）：

1. 從 GoPro 的伺服器下載[官方韌體 UPDATE.zip](https://device-firmware.gp-static.com/4/HD3.03/camera_fw/02.39/UPDATE.zip)（15 MB。網址寫 02.39，內容就是 HD3.03.03.00），不要解壓縮，放到專案資料夾的 `firmware-stock/download/` 裡。沒有這個資料夾就自己建。
2. 在專案資料夾執行 `python firmware\build.py`。它會先核對下載的檔案，再把兩個刷機檔放進 `flash/`。

產生好了再刷：

1. 把 `flash/` 裡的兩個檔案複製到卡片最外層，並移除 `autoexec.ash`。
2. 關機狀態放入卡片，再開機。畫面會顯示更新中，可能重開，完成後自己關機。
3. 刪掉卡片上這兩個檔案。

- **刷回官方版：** 把 `UPDATE.zip` 解壓縮，改用裡面的三個檔案，做法相同。
- **開不了機：** 用 [gopro-usb-tools](https://github.com/evilwombat/gopro-usb-tools) 從 USB 救援，需要 Linux 電腦。

## 5. 自製螢幕（還沒完成，先不要買零件）

一塊 ESP32 觸控螢幕，可看即時畫面、控制相機，並用陀螺儀記錄晃動給後製防抖用。

| 零件 | 參考價（2026-12-25 查） |
|---|---|
| [2.8 吋 ESP32 觸控螢幕板 ESP32-2432S028R](https://www.taiwaniot.com.tw/product/esp32-resistive-touch-screen-development-board-with-stylus/) | NT$693 |
| [GY-521 陀螺儀模組](https://www.tenlong.com.tw/products/10241852870) | NT$180 |

程式在 `screen/`，目前只在電腦模擬器上執行過。還缺：

- 燒到板子用的主程式（螢幕、觸控、Wi-Fi、記憶卡的驅動），所以現在還不能燒錄
- 電腦防抖讀取陀螺儀紀錄的功能
- 接線圖

不花錢的替代做法：拿一支舊手機裝第 2 步的 App。

## 做不到的事

4K60、10-bit、GPS、相機內即時防抖。這台沒有陀螺儀，晶片算出修正時已經晚了一到兩格畫面，反而更晃，所以防抖改在電腦上做。

## 資料夾

| 資料夾 | 內容 |
|---|---|
| `sdcard/` | 複製到記憶卡的檔案 |
| `flash/` | 刷機檔。不在 GitHub 上，照第 4 步自己產生 |
| `firmware-stock/` | 官方韌體。不在 GitHub 上，照第 4 步自己下載 |
| `firmware/` | 修改內容與測試；`python firmware\build.py` 重新產生 `sdcard/` 和 `flash/` |
| `HERO3.apk` | Android App |
| `app/`、`pc/`、`screen/` | App、電腦工具、螢幕模組的原始碼與測試；`python app\android\build_app.py` 重新產生 `HERO3.apk` |

## 參與開發

改完程式，先跑對應的測試：

| 資料夾 | 測試 | 需要 |
|---|---|---|
| `firmware/` | `python firmware\tests\run_all.py` | 第 4 步的 `UPDATE.zip` |
| `app/` | `python app\tests\run_all.py` | `UPDATE.zip`、ffmpeg、Git for Windows、Node.js、JDK 17、Android SDK |
| `pc/` | `python pc\tests\run_all.py` | `UPDATE.zip`、ffmpeg、Git for Windows |
| `screen/` | `python screen\tests\test_decoder.py` | ffmpeg、Arduino IDE 的 ESP32 開發板套件 |

- Python 套件：`python -m pip install aiohttp opencv-python numpy scipy numba`
- `pc/` 的測試很吃效能，電腦太忙時可能因為等太久而失敗。單獨重跑沒過的那一項就知道，例如 `python pc\tests\test_bridge.py Alone.test_cancel`。
- 改了 `app/index.html`，要重跑 `python app\android\build_app.py` 和 `python firmware\build.py`，`HERO3.apk` 和 `sdcard/` 才會跟著更新。
- 自己做的 `HERO3.apk` 簽章和這裡的不同，手機要先移除原本的 App 才裝得上。
