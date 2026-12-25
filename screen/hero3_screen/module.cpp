#include "module.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "board.h"

namespace {

// what the camera can do, read from firmware HD3.03.03.00; the same tables as in the app
struct Format { uint8_t size; const char *digits, *unit, *name; uint8_t rates[4]; };
const uint8_t X = 255;                                       // end of a list
const Format FORMATS[] = {
    {4, "1440", "", "1440 4:3", {5, 4, 2, X}}, {3, "1080", "", "1080", {7, 5, 4, 2}}, {1, "720", "", "720", {9, 7, X, X}},
    {5, "2.7", "K", "2.7K", {4, X, X, X}}, {7, "2.7", "K", "2.7K 17:9", {2, X, X, X}}, {2, "960", "", "960 4:3", {8, 5, X, X}},
    {6, "4", "K", "4K", {1, X, X, X}}, {8, "4", "K", "4K 17:9", {0, X, X, X}}, {0, "480", "", "480", {10, X, X, X}}};
const char *const RATE[] = {"12", "15", "24", "25", "30", "48", "50", "60", "100", "120", "240", "12.5"};
const char *const VIEW[] = {"寬", "中", "窄"};
const struct { uint8_t code; const char *digits, *view, *name; } PHOTO[] = {{5, "12", "寬", "1200 萬 寬"}, {4, "7", "寬", "700 萬 寬"}, {6, "7", "中", "700 萬 中"}, {3, "5", "中", "500 萬 中"}};
const uint8_t BURST[][2] = {{3, 1}, {5, 1}, {10, 1}, {10, 2}, {30, 1}, {30, 2}, {30, 3}};
const struct { uint8_t code; const char *digits; } EVERY[] = {{0, "0.5"}, {1, "1"}, {2, "2"}, {5, "5"}, {10, "10"}, {30, "30"}, {60, "60"}};
const char *const MODE_NAME[] = {"影片", "照片", "連拍", "縮時"}, *const MODE_ICON[] = {"v", "p", "b", "l"};
// picture profiles on the card, firmware/src/sdcard.py
const struct { const char *id, *name; } PROFILE[] = {{"", "原廠畫質"}, {"std", "標準防抖"}, {"clean", "乾淨畫面"}, {"crisp", "Protune 直出"}, {"max", "極限位元率"}, {"night2", "夜景 2 秒"}, {"night8", "夜景 8 秒"}, {"wide", "SuperView"}};
const uint8_t MINUTES[] = {0, 1, 2, 5, 10, 30, 60};
template <class T, int N> constexpr int many(T (&)[N]) { return N; }

const int ROOM = 40000;                                      // the largest coded picture; usual ones have 5 to 15 KB
const int TOP = 176, SMALL_TOP = 88;                         // height of the picture area

int rates(const Format &f) { int n = 0; while (n < 4 && f.rates[n] != X) n++; return n; }
uint8_t pal(uint8_t rate, bool on) {                         // PAL: other frame rates under the same names
  if (!on) return rate;
  return rate == 7 ? 6 : rate == 4 ? 3 : rate == 9 ? 8 : rate == 1 ? 11 : rate;
}
bool has_view(const Format &f, uint8_t rate, int view) { return !view || f.size == 3 || (f.size == 1 && (rate == 7 || view == 2)); }
bool has_protune(const Format &f, uint8_t rate) { return f.size != 0 && !(f.size == 2 && rate == 5); }

}  // namespace

Module::Module(Gyro &g) : gyro(g), view(board::width, board::touch ? TOP : SMALL_TOP), decoder(View::rows, &view) { view.from = &decoder; }

// ---- fingers and button

void Module::poll() {
  uint32_t t = board::now();
  int x = 0, y = 0;
  bool finger = board::touch && board::finger(&x, &y), down = finger || board::button();
  if (down && !was_down) {
    if (t - up_at < 60) return;                              // still the end of the last touch
    down_at = touched = t;
    fired = finger;                                          // a touch acts at once, the button when it is let go
    for (int i = 0; finger && !dim && i < zone_count; i++) {
      const Zone &z = zones[i];
      if (x >= z.x && x < z.x + z.w && y >= z.y && y < z.y + z.h) event = held = z.act;
    }
  }
  if (down && !fired && t - down_at > 700) event = MODE, fired = true;
  if (!down && was_down) {
    if (!fired) event = SHUTTER;
    held = NOTHING, up_at = t;
  }
  was_down = down;
}

void Module::zone(Canvas &c, Act a, int x, int y, int w, int h) {
  if (c.first && zone_count < many(zones)) zones[zone_count++] = {(int16_t)x, (int16_t)y, (int16_t)w, (int16_t)h, a};
}

void Module::handle(Act a) {
  bool ready = camera.state == Camera::OK;
  if (lapsing) {
    if (a == SHUTTER) lapsing = false, say("定時拍照結束");
    return;
  }
  switch (a) {
    case SHUTTER: press(); break;
    case MODE:
      if (camera.state == Camera::ASLEEP) wake();
      else if (ready && camera.now.recording) say("錄影中不能換模式");
      else if (ready) change("CM", (camera.now.mode + 1) & 3, &Status::mode);
      break;
    case SETUP:
      page = SETTINGS, tab = 0, want = chosen();
      no_picture();
      break;
    case BACK:
      if (dirty) apply();
      page = SHOOT;
      break;
    case TAB:
      if (dirty) apply();
      tab = !tab;
      if (tab && ready && !helped) {                         // which profile is on the card?
        say("讀取中", 20000), refresh();
        helped = camera.helper();
        for (int i = 0; helped && i < many(PROFILE); i++) if (!strcmp(PROFILE[i].id, camera.profile)) profile = i;
        note = nullptr;
      }
      break;
    case MAIN:
      switch (main_action()) {
        case 1: restart(); break;
        case 2: lapsing = true, shots = 0, next_shot = touched = board::now(), page = SHOOT; break;
        case 3: camera.power(false), page = SHOOT, wait_for(Camera::ASLEEP, 12000); break;
      }
      break;
    default:
      if (a >= MORE) turn(a - MORE, 1);
      else if (a >= LESS) turn(a - LESS, -1);
  }
}

// ---- the camera

void Module::look() {
  looked = board::now();
  if (camera.look() == Camera::NONE) return;                 // no news is no change
  if (camera.state != Camera::OK) helped = listed = false;
  bool on = camera.state == Camera::OK && camera.now.recording && camera.now.mode == 0;
  if (on == recording) return;
  recording = on;
  if (on) return gyro.start();
  gyro.stop();
  if (gyro.state() == Gyro::WRITING) name_log();
}

// the movement log gets the name of its clip: the one that was not there before
void Module::name_log() {
  char now[16] = "";
  bool found = false;
  for (int i = 0; i < 8 && !found; i++) {
    refresh();
    board::wait(700);
    found = camera.newest(now) && now[0] && listed && strcmp(now, clip);
  }
  gyro.name(found ? now : "");
  if (found) strcpy(clip, now);
}

bool Module::until(uint8_t Status::*field, uint8_t value, int ms, bool settled) {
  uint32_t end = board::now() + ms;
  for (;;) {
    look();
    refresh();
    if (camera.state == Camera::OK && camera.now.*field == value && !(settled && camera.now.busy)) return true;
    if ((int32_t)(board::now() - end) > 0) return false;
    board::wait(150);
  }
}

bool Module::wait_for(Camera::Answer a, int ms) {
  uint32_t end = board::now() + ms;
  for (;;) {
    look();
    refresh();
    if (camera.state == a) return true;
    if ((int32_t)(board::now() - end) > 0) return false;
    board::wait(400);
  }
}

// sends a setting, then believes only what the camera reports back
bool Module::change(const char *code, uint8_t value, uint8_t Status::*field) {
  if (camera.now.*field == value) return true;
  if (camera.set(code, value) == Camera::OK && until(field, value, 5000, true)) return true;
  say("相機沒有接受這個設定");
  return false;
}

void Module::press() {
  if (camera.state == Camera::ASLEEP) return wake();
  if (camera.state != Camera::OK) return;
  if (camera.now.no_card) return say("相機裡沒有記憶卡");
  uint8_t rec = camera.now.recording, mode = camera.now.mode;
  uint16_t before = camera.now.photos;
  if (camera.shutter(!rec) != Camera::OK) return say("相機正在忙，等一下再按");
  if (rec || mode == 0 || mode == 3) {
    if (!until(&Status::recording, !rec, 6000, false)) say(rec ? "還在錄，再按一次" : "沒有開始，看一下記憶卡");
    return;
  }
  say("拍照中", 9000);
  for (uint32_t end = board::now() + 9000; (int32_t)(board::now() - end) < 0; board::wait(200)) {
    look();
    if (camera.state == Camera::OK && camera.now.photos != before) return say("拍好了", 1200);
  }
}

void Module::wake() {
  say("叫醒相機中", 30000);
  camera.power(true);
  bool ok = wait_for(Camera::OK, 30000);
  note = nullptr;
  if (!ok) say("叫不醒，看一下相機的電池");
}

Module::Choice Module::chosen() const {
  const Status &s = camera.now;
  Choice c = {1, 0, s.view < 3 ? s.view : 0, s.protune, 0, s.burst < many(BURST) ? s.burst : 0, 0};
  for (int i = 0; i < many(FORMATS); i++) if (FORMATS[i].size == s.size) c.size = i;
  for (int i = 0; i < rates(FORMATS[c.size]); i++) if (pal(FORMATS[c.size].rates[i], s.pal) == s.rate) c.rate = i;
  for (int i = 0; i < many(PHOTO); i++) if (PHOTO[i].code == s.photo) c.photo = i;
  for (int i = 0; i < many(EVERY); i++) if (EVERY[i].code == s.every) c.every = i;
  return c;
}

void Module::turn(int row, int by) {
  auto step = [&](int &v, int n) { v = (v + by + n) % n; };
  if (tab) {
    if (row == 0) step(profile, many(PROFILE));
    else step(interval, many(MINUTES));
    return;
  }
  if (camera.state != Camera::OK) return;
  if (camera.now.recording) return say("錄影中不能改設定");
  const Format *f = FORMATS + want.size;
  uint8_t rate = f->rates[want.rate];
  switch (camera.now.mode) {
    case 0:
      if (row == 0) {
        step(want.size, many(FORMATS));
        f = FORMATS + want.size;
        want.rate = 0;
        for (int i = 0; i < rates(*f); i++) if (f->rates[i] == rate) want.rate = i;
      } else if (row == 1) step(want.rate, rates(*f));
      else if (row == 2) do step(want.view, 3); while (!has_view(*f, rate, want.view));
      else if (!has_protune(*f, rate)) return say("這個設定沒有 Protune");
      else want.protune = !want.protune;
      rate = f->rates[want.rate];
      if (!has_view(*f, rate, want.view)) want.view = 0;
      if (!has_protune(*f, rate)) want.protune = 0;
      break;
    case 1: step(want.photo, many(PHOTO)); break;
    case 2: step(want.burst, many(BURST)); break;
    default: step(want.every, many(EVERY));
  }
  dirty = board::now() | 1;
}

void Module::apply() {
  dirty = 0;
  const Status &s = camera.now;
  if (camera.state != Camera::OK || s.recording) return;
  const Format &f = FORMATS[want.size];
  uint8_t rate = f.rates[want.rate];
  switch (s.mode) {
    case 0:
      (want.protune || change("PT", 0, &Status::protune)) && change("VV", f.size, &Status::size) && change("FS", pal(rate, s.pal), &Status::rate) &&
          (!has_view(f, rate, 2) || change("FV", want.view, &Status::view)) && change("PT", want.protune, &Status::protune);
      break;
    case 1: change("PR", PHOTO[want.photo].code, &Status::photo); break;
    case 2: change("BU", want.burst, &Status::burst); break;
    case 3: change("TI", EVERY[want.every].code, &Status::every);
  }
  if (!dirty) want = chosen();
}

// a profile is read by the camera when it starts
void Module::restart() {
  say("套用中，相機會重開", 60000), refresh();
  bool ok = camera.use(PROFILE[profile].id) && camera.power(false) == Camera::OK && wait_for(Camera::ASLEEP, 15000);
  if (ok) board::wait(2000), ok = camera.power(true) == Camera::OK && wait_for(Camera::OK, 30000);
  note = nullptr;
  say(ok ? "已套用" : "沒有套用，記憶卡裡有 H3B 嗎？", ok ? 2500 : 5000);
  if (ok) page = SHOOT;
}

// photos with long pauses: the camera sleeps in between, only its Wi-Fi stays on
void Module::lapse() {
  uint32_t t = board::now(), pause = MINUTES[interval] * 60000u;
  bool rest = t - touched > 15000;
  if (rest != dim) dim = rest, board::light(dim ? 6 : 100);
  if ((int32_t)(t - next_shot) < 0) return board::wait(60);
  next_shot = t + pause;
  look();
  if (camera.state == Camera::ASLEEP) camera.power(true), wait_for(Camera::OK, 30000);
  if (camera.state == Camera::OK && change("CM", 1, &Status::mode)) {
    uint16_t before = camera.now.photos;
    camera.shutter(true);
    for (uint32_t end = board::now() + 12000; camera.now.photos == before && (int32_t)(board::now() - end) < 0; board::wait(200)) look();
    shots += camera.now.photos != before;
  }
  if (pause >= 120000) camera.power(false);
}

void Module::no_picture() {
  if (!live) return;
  live = false;
  screen.forget(0, board::height);
  view.clear();
}

void Module::show() {
  const Status &s = camera.now;
  bool can = camera.state == Camera::OK && page == SHOOT && !s.recording && s.mode < 4;
  uint32_t t = board::now();
  if (can && !s.preview && t - last_picture > 3000 && t - preview_asked > 4000) {
    preview_asked = t;
    camera.set("PV", 2);
    camera.rest();
  }
  if (can && !room) room = (uint8_t *)malloc(ROOM);
  if (can && room && (s.preview || t - preview_asked > 1500) && camera.live(decoder, room, ROOM)) live = true, last_picture = t;
  else {
    if (live && (!can || t - last_picture > 3000)) no_picture();
    board::wait(30);
  }
}

void Module::tick() {
  if (!camera.idle) {
    static Module *me;
    me = this;
    camera.idle = [] { me->poll(); };
  }
  poll();
  if (Act a = event) event = NOTHING, handle(a);
  uint32_t t = board::now();
  if (note && (int32_t)(t - note_until) > 0) note = nullptr;
  if (board::radio() != board::JOINED) {
    camera.state = Camera::NONE;
    no_picture();
    board::wait(30);
  } else if (lapsing) lapse();
  else {
    if (dim) dim = false, board::light(100);
    if (t - looked > (camera.state == Camera::ASLEEP ? 2500u : camera.now.recording ? 500u : 1000u)) look();
    if (dirty && t - dirty > 700) apply();
    if (!listed && camera.state == Camera::OK && !camera.now.recording && gyro.state() == Gyro::READY) listed = camera.newest(clip);
    show();
  }
  refresh();
}

void Module::say(const char *text, int ms) {
  note = text, note_until = board::now() + ms;
  refresh();
}

// ---- pages

void Module::refresh() { screen.draw(live ? view.height() : 0, board::height, page_of, this); }

void Module::draw(Canvas &c) {
  if (c.first) zone_count = 0;
  c.fill(0, 0, board::width, board::height, SHELL);
  if (!board::touch) draw_small(c);
  else if (page == SETTINGS) draw_settings(c);
  else draw_top(c), draw_bottom(c);
}

static void clock_text(char *to, uint32_t s) {
  if (s >= 3600) snprintf(to, 12, "%u:%02u:%02u", (unsigned)(s / 3600 % 100), (unsigned)(s / 60 % 60), (unsigned)(s % 60));
  else snprintf(to, 12, "%02u:%02u", (unsigned)(s / 60), (unsigned)(s % 60));
}

// the large area: what is going on, in two lines or as a clock
void Module::draw_state(Canvas &c, int w, int h) {
  const Font &title = board::touch ? LARGE : TEXT, &clock = board::touch ? SEG80 : SEG44;
  const Status &s = camera.now;
  int mid = h / 2;
  char t[48];
  const char *a = note, *b = "";
  if (board::radio() == board::SEARCHING) a = "找相機的 Wi-Fi", b = board::wifi_name;
  else if (board::radio() == board::WRONG_PASSWORD) a = "Wi-Fi 密碼不對", b = "改 config.h 再上傳";
  else if (lapsing) {
    int32_t left = next_shot - board::now();
    bool busy = left <= 0 || left > (MINUTES[interval] * 60 - 3) * 1000;
    clock_text(t, left > 0 ? (left + 999) / 1000 : 0);
    c.centre(TEXT, 0, w, mid - clock.height / 2 - 26, busy ? "拍照中" : "下一張", QUIET);
    c.digits(clock, (w - width7(clock, t)) / 2, mid - clock.height / 2, t);
    snprintf(t, sizeof t, "已拍 %d 張，按快門結束", shots);
    return c.centre(TEXT, 0, w, mid + clock.height / 2 + 10, t, INK);
  } else if (camera.state == Camera::OK && s.recording) {
    const Font &f = !board::touch && s.hours ? SEG28 : clock;
    clock_text(t, s.hours * 3600 + s.minutes * 60 + s.seconds);
    c.digits(f, (w - width7(f, t)) / 2, mid - f.height / 2, t);
    const char *g = gyro.state() == Gyro::WRITING ? "錄影中，陀螺儀記錄中" : "錄影中";
    int at = (w - width(TEXT, g)) / 2 + 8;
    c.round(at - 18, mid + f.height / 2 + 13, 12, 12, 6, s.seconds & 1 ? REC : LCD_OFF);
    c.text(TEXT, at, mid + f.height / 2 + 10, g, INK);
    return;
  } else if (note) b = "";
  else if (camera.state == Camera::ASLEEP) a = "相機睡著了", b = "按快門叫醒它";
  else if (camera.state != Camera::OK) a = "等相機回應";
  else if (s.no_card) a = "相機裡沒有記憶卡";
  else a = s.mode < 4 ? "等即時畫面" : "相機開著選單";
  c.centre(title, 0, w, mid - (*b ? 24 : title.height / 2), a, LCD_INK);
  if (*b) c.centre(TEXT, 0, w, mid + 8, b, QUIET);
}

void Module::draw_top(Canvas &c) {
  c.round(6, 6, board::width - 12, TOP - 10, 8, LCD);
  draw_state(c, board::width, TOP);
}

// mode button, the camera's little front screen (touch: settings), shutter
void Module::draw_bottom(Canvas &c) {
  const Status &s = camera.now;
  bool ready = camera.state == Camera::OK && !lapsing, idle = ready && !s.recording;
  int y = TOP;
  if (ready && s.mode < 4) {
    if (held == MODE) c.round(6, y + 4, 66, 56, 8, LINE);
    c.text(ICONS, 39 - width(ICONS, MODE_ICON[s.mode]) / 2, y + 7, MODE_ICON[s.mode], idle ? INK : QUIET);
    c.centre(TEXT, 0, 78, y + 38, MODE_NAME[s.mode], idle ? INK : QUIET);
    zone(c, MODE, 0, y, 78, 64);
  }

  c.round(80, y + 4, 158, 56, 7, held == SETUP ? LCD_OFF : LCD);
  if (note && (live || (ready && s.recording))) c.centre(TEXT, 80, 158, y + 23, note, LCD_INK);
  else if (ready) {
    const Choice now = chosen();
    int x = 88;
    char t[24];
    if (s.mode == 0) {
      const Format &f = FORMATS[now.size];
      x = c.digits(SEG28, x, y + 7, f.digits) + 1;
      x = c.text(TEXT, x, y + 18, f.unit, LCD_INK) + 7;
      x = c.digits(SEG28, x, y + 7, s.rate < many(RATE) ? RATE[s.rate] : "--") + 4;
      c.text(TEXT, x, y + 18, VIEW[now.view], LCD_INK);
    } else if (s.mode == 1) {
      x = c.digits(SEG28, x, y + 7, PHOTO[now.photo].digits) + 3;
      x = c.text(TEXT, x, y + 18, "MP", LCD_INK) + 10;
      c.text(TEXT, x, y + 18, PHOTO[now.photo].view, LCD_INK);
    } else if (s.mode == 2) {
      snprintf(t, sizeof t, "%d", BURST[now.burst][0]);
      x = c.digits(SEG28, x, y + 7, t) + 3;
      x = c.text(TEXT, x, y + 18, "張", LCD_INK) + 10;
      snprintf(t, sizeof t, "%d", BURST[now.burst][1]);
      x = c.digits(SEG28, x, y + 7, t) + 3;
      c.text(TEXT, x, y + 18, "秒", LCD_INK);
    } else if (s.mode == 3) {
      x = c.digits(SEG28, x, y + 7, EVERY[now.every].digits) + 3;
      c.text(TEXT, x, y + 18, "秒", LCD_INK);
    }
    c.battery(88, y + 39, s.battery, LCD_INK, LCD_OFF);
    if (s.no_card) snprintf(t, sizeof t, "沒有記憶卡");
    else snprintf(t, sizeof t, s.mode ? "剩 %d 張" : "剩 %d 分", s.mode ? s.photos_left : s.minutes_left);
    x = c.text(TEXT, 130, y + 39, t, LCD_INK);
    if (s.protune && s.mode == 0) c.text(TEXT, 226 - width(TEXT, "PT"), y + 39, "PT", LCD_INK);
    if (idle) zone(c, SETUP, 80, y, 158, 64);
  }

  bool asleep = camera.state == Camera::ASLEEP && !lapsing, on = lapsing || (ready && s.recording);
  int r = held == SHUTTER ? 24 : 26, x = 280, m = y + 32;
  Colour look = asleep ? LINK : ready || on ? REC : LINE;
  c.round(x - 29, m - 29, 58, 58, 29, look), c.round(x - 27, m - 27, 54, 54, 27, SHELL);
  if (on) c.round(x - r / 2, m - r / 2, r / 2 * 2, r / 2 * 2, 4, REC);         // a square: stop
  else c.round(x - r + 2, m - r + 2, 2 * r - 4, 2 * r - 4, r - 2, look);
  if (asleep) c.text(ICONS, x - width(ICONS, "o") / 2, m - 14, "o", WHITE);
  zone(c, SHUTTER, 240, y, 80, 64);
}

int Module::lines(const char *label[4], char value[4][28]) const {
  int n = 0;
  auto add = [&](const char *l, const char *v) { label[n] = l, snprintf(value[n++], 28, "%s", v); };
  if (tab) {
    char t[28];
    add("設定檔", helped ? PROFILE[profile].name : "讀不到");
    snprintf(t, sizeof t, interval ? "%d 分鐘一張" : "關", MINUTES[interval]);
    add("定時拍照", t);
    Gyro::State g = gyro.state();
    add("陀螺儀", g == Gyro::NO_SENSOR ? "沒有接上" : g == Gyro::NO_CARD ? "沒有記憶卡" : "錄影時自動記錄");
    return n;
  }
  const Format &f = FORMATS[want.size];
  uint8_t rate = f.rates[want.rate];
  char t[28];
  switch (camera.now.mode) {
    case 0:
      add("解析度", f.name);
      add("張／秒", RATE[pal(rate, camera.now.pal)]);
      add("視角", VIEW[want.view]);
      add("Protune", want.protune ? "開" : "關");
      break;
    case 1: add("照片", PHOTO[want.photo].name); break;
    case 2: snprintf(t, sizeof t, "%d 秒 %d 張", BURST[want.burst][1], BURST[want.burst][0]), add("連拍", t); break;
    case 3: snprintf(t, sizeof t, "%s 秒一張", EVERY[want.every].digits), add("縮時", t);
  }
  return n;
}

int Module::main_action() const {
  if (!tab || camera.state != Camera::OK) return 0;
  return helped && strcmp(PROFILE[profile].id, camera.profile) ? 1 : interval ? 2 : 3;
}

void Module::draw_settings(Canvas &c) {
  c.text(ICONS, 10, 10, "<", held == BACK ? QUIET : LINK), c.text(TEXT, 28, 15, "返回", held == BACK ? QUIET : LINK);
  zone(c, BACK, 0, 0, 84, 46);
  static const char *const NAME[] = {"拍攝", "其他"};
  c.round(100, 6, 210, 34, 8, LINE);
  c.round(tab ? 206 : 102, 8, 102, 30, 7, PANEL);
  for (int i = 0; i < 2; i++) c.centre(TEXT, 102 + 104 * i, 102, 15, NAME[i], i == tab ? INK : QUIET);
  zone(c, TAB, tab ? 100 : 206, 0, 106, 46);

  const char *label[4];
  char value[4][28];
  int n = lines(label, value);
  if (note) c.centre(LARGE, 0, 320, 128, note, INK), n = 0;
  else if (camera.state != Camera::OK) c.centre(LARGE, 0, 320, 128, camera.state == Camera::ASLEEP ? "相機睡著了" : "等相機回應", INK), n = 0;
  for (int i = 0; i < n; i++) {
    int y = 46 + 48 * i;
    c.fill(10, y, 300, 1, LINE);
    c.text(TEXT, 12, y + 16, label[i], QUIET);
    bool fixed = tab && i == 2;
    if (fixed) { c.centre(TEXT, 84, 226, y + 16, value[i], INK); continue; }
    c.centre(LARGE, 128, 138, y + 12, value[i], INK);
    for (int k = 0; k < 2; k++) {
      Act a = (Act)((k ? MORE : LESS) + i);
      int x = k ? 268 : 82;
      if (held == a) c.round(x + 2, y + 4, 44, 41, 8, LINE);
      c.text(ICONS, x + 17, y + 13, k ? ">" : "<", LINK);
      zone(c, a, x, y, 50, 48);
    }
  }
  static const char *const DO[] = {"", "套用，相機會重開", "開始定時拍照", "關閉相機"};
  int todo = n ? main_action() : 0;
  if (todo) {
    c.round(10, 196, 300, 38, 8, held == MAIN ? QUIET : LINK);
    c.centre(TEXT, 10, 300, 206, DO[todo], WHITE);
    zone(c, MAIN, 0, 192, 320, 48);
  }
}

// 160 x 128 without touch: the button takes a picture, held down it changes the mode
void Module::draw_small(Canvas &c) {
  const Status &s = camera.now;
  c.round(3, 3, board::width - 6, SMALL_TOP - 5, 6, LCD), draw_state(c, board::width, SMALL_TOP);
  if (camera.state != Camera::OK || lapsing) return;
  int y = SMALL_TOP;
  if (note && live) return c.centre(TEXT, 0, board::width, y + 12, note, INK);
  const Choice now = chosen();
  char t[28], u[24];
  if (s.mode < 4) c.text(ICONS, 4, y + 6, MODE_ICON[s.mode], INK);
  if (s.mode == 0) snprintf(t, sizeof t, "%s%s %s %s", FORMATS[now.size].digits, FORMATS[now.size].unit, s.rate < many(RATE) ? RATE[s.rate] : "", VIEW[now.view]);
  else if (s.mode == 1) snprintf(t, sizeof t, "%s", PHOTO[now.photo].name);
  else if (s.mode == 2) snprintf(t, sizeof t, "%d 秒 %d 張", BURST[now.burst][1], BURST[now.burst][0]);
  else snprintf(t, sizeof t, "%s 秒一張", EVERY[now.every].digits);
  if (s.no_card) snprintf(u, sizeof u, "沒有卡");
  else snprintf(u, sizeof u, s.mode ? "剩 %d 張" : "剩 %d 分", s.mode ? s.photos_left : s.minutes_left);
  c.text(TEXT, 42, y + 3, t, INK), c.text(TEXT, 42, y + 21, u, QUIET);
  c.battery(121, y + 20, s.battery, INK, LINE);
}
