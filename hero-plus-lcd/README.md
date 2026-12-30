# HERO+ LCD：相機內防抖、新選單、濾鏡

**繁體中文** | [English](README.en.md)

**其他機型：** [GoPro HERO3 Black](../README.md)

只適用 **GoPro HERO+ LCD、韌體 HD3.21.02.00（2.00 版）**。不要和 HERO3 的檔案混用，也不要放進其他相機。

所有東西都放在記憶卡裡，不刷機、不改相機的韌體。刪掉卡片上的檔案再開機，就是原廠的樣子。

**這不是 GoPro 官方的東西**，和 GoPro, Inc. 沒有關係。使用風險自負。

![模式選單：防抖開關和濾鏡](images/mode-menu.png)

| 功能 | 在真的相機上 |
|---|---|
| 防抖 | 第 4 版拍過四段，走路的晃動剩 61%。現在的第 6 版拍過一段，正常錄完、有在修正，效果還沒有量 |
| 中文觸控選單、滑動手勢 | 用過，正常 |
| 選單裡的防抖開關 | 裝上後正常錄過影，切換和關機後記住還沒有確認 |
| 濾鏡 | **還沒試過**，只在模擬器裡測過 |

## 防抖效果

![實拍影片防抖前後的曲線](images/stabilise-before-after.png)

這是第 4 版在相機裡修正後直接錄下來的影片（1080p 30 張/秒，室內走路）。橘線越靠近 0，畫面越穩。

- 走路時剩下的晃動：左右 53%，上下 73%，合起來 61%。
- 第 4 版的缺點是細小的抖動變多，約是沒有防抖時的兩倍。第 6 版改得比較柔，在電腦上用真實影片算，明顯的跳動少很多，剩下的晃動差不多。
- 快速轉身幫不上忙，也不能修正旋轉。這台沒有動作感測器，修正會慢兩張畫面，所以**達不到新款 GoPro 的程度**。
- 開著時畫面會放大約 1.1 倍。

| 影片模式 | 防抖 |
|---|---|
| 1080p 30 張/秒 | 有 |
| 1080p 25 張/秒 | 應該有，沒拍過 |
| 1080p 60、50 張/秒 | 會試，沒拍過，效果比較小。第一次請拍不重要的東西 |
| 720p、720p SuperView、照片、縮時 | 沒有，和原廠一樣 |

## 使用前先看

- **開著相機時不要拔卡，也不要接 USB**（用新選單時）。選單的圖要從卡片讀，讀不到時相機會停住。
- 這台的電池拆不下來。整台沒反應時，[按住電源鍵 8 秒](https://www.ifixit.com/Wiki/GoPro_HeroPlus_LCD_Troubleshooting)重設，再拿出卡片刪掉檔案。
- 先備份卡片裡的影片，第一次在家裡試，不要用在重要的場合。

## 只要防抖

下載整個專案（[專案頁面](https://github.com/willyggyy/gopro_hero3_black_custom_firmware)的 Code → Download ZIP），把 `hero-plus-lcd/stabiliser-card/card/` 裡的三個檔案複製到記憶卡最外層，插回相機開機。

照平常錄影就好，每一段都會防抖。沒有新選單時不能從相機關掉，要關就刪掉那三個檔案。

## 防抖＋新選單＋濾鏡

選單檔案裡有 GoPro 的圖，不能放在這裡給人下載，要在自己的 Windows 電腦上產生，約半分鐘：

1. 安裝 [Python](https://www.python.org/downloads/) 和 [Node.js](https://nodejs.org/)，再執行 `python -m pip install numpy pillow pycparser llvmlite`。
2. 從 GoPro 的伺服器下載[官方韌體 UPDATE.zip](https://device-firmware.gp-static.com/15/HD3.21/camera_fw/02.00/UPDATE.zip)（20 MB），不要解壓縮，放到專案資料夾的 `firmware-stock/hero-plus-lcd/download/` 裡。沒有這個資料夾就自己建。
3. 在專案資料夾執行 `python hero-plus-lcd\build.py`。它會先核對下載的檔案。
4. 把 `hero-plus-lcd/card/` 裡面的**全部東西**複製到記憶卡最外層，插回相機開機。剛開機時會先看到原廠畫面，接著才換成新的。

字型用 Windows 11 內建的 Noto Sans TC（`C:/Windows/Fonts/NotoSansTC-VF.ttf`）。電腦上沒有的話，到 [Google Fonts](https://fonts.google.com/noto/specimen/Noto+Sans+TC) 下載，再改 `menu/letters.py` 裡的 `FONT`。

`hero-plus-lcd/card-arrows/` 是備用版：用箭頭換頁，沒有手勢、防抖開關和濾鏡，防抖一直開著。

### 手勢

![手勢示範（模擬器畫面）](images/gestures.gif)

| 在哪裡 | 怎麼滑 | 做什麼 |
|---|---|---|
| 主畫面 | 往左 | 目前模式的設定 |
| 主畫面 | 往右 | 選模式、防抖開關、濾鏡 |
| 主畫面 | 往上 | 看剛拍的 |
| 主畫面 | 往下 | 相機設定 |
| 設定頁 | 往上、往下 | 換頁 |
| 設定頁 | 往右 | 上一層或離開 |
| 模式選單 | 往左 | 關掉 |

錄影中沒有手勢，觸控照原廠。

### 防抖開關和濾鏡

- **防抖**：在模式選單左下角，點一下切換，從下一段影片開始算。
- **濾鏡**：在防抖右邊。點一下換下一種，長按約一秒回到原色。有原色、鮮明、清透、萊卡、電影、底片、黑白、水下、平光。配方和 [HERO3 的濾鏡](../README.md#濾鏡和調色)一樣，「萊卡」是自己調的，不是官方的色彩檔。
- 濾鏡直接拍進影片和照片，事後拿不掉。
- 兩個選擇都會記在卡片上（`stab.set`、`look.set`），下次開機還在。

## 畫面停住時

先按停止，**不要關機**，再錄一次。程式會自動換一種做法，並且記住。停住三次後它會把防抖關掉。想從頭試，刪掉卡片上的 `stab.set`。

## 恢復原廠

關機，刪掉卡片最外層的 `autoexec.ash`、`stab1.bin`、`stab2.bin`、`menu1.bin` 到 `menu3.bin`、`look0.bin` 到 `look8.bin` 和 `resource`。相機自己寫的 `stab.set`、`look.set`、`stab?.log` 也可以刪。

## 回報問題

結果請寫到 [Issues](https://github.com/willyggyy/gopro_hero3_black_custom_firmware/issues)，附上影片模式和卡片上的 `stab?.log`、`dsp1.log`、`dsp2.log`（有的話）。**`stab?.log` 裡有一張很小的黑白畫面，是錄影時拍到的，會看得出場景輪廓。** 不想公開就不要附。紀錄每次開機都會重寫，出問題後先存到電腦。

## 參與開發

| 資料夾 | 內容 |
|---|---|
| `build.py`、`check.py`、`tests.py` | 產生記憶卡檔案、檢查合起來的卡片、跑全部測試 |
| `stabiliser-card/` | 防抖：`src/stab.c` 是在相機裡跑的程式，`card/` 是做好的檔案 |
| `menu/` | 選單、手勢和濾鏡：`src/follow.c` 是在相機裡跑的程式 |
| `tools/`、`reading-tools/` | 模擬器和讀韌體的工具 |
| [`firmware-notes.md`](firmware-notes.md) | 韌體裡找到、還沒做的功能，例如縮時影片和線性視角 |

- 測試：先跑 `build.py`，再跑 `python hero-plus-lcd\tests.py`，約兩三分鐘。用相機自己的韌體在模擬器裡跑，不需要相機。還要 `python -m pip install opencv-python`。
- 改了 `stab.c`，用 `python hero-plus-lcd\stabiliser-card\src\build.py hero-plus-lcd\stabiliser-card\card` 重做三個檔案，再跑 `build.py`。
- `stabiliser-card/src/` 裡的 `shake*.npy` 是從實拍影片量出來的晃動數字，用來調整防抖，裡面沒有畫面。
