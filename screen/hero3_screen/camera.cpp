#include "camera.h"
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "board.h"

static uint8_t part[1400];

// -> status of the answer, 0 when there was none; the body goes to sink piece by piece
int Camera::http(int port, const char *path, Sink sink, void *who, int ms) {
  uint32_t end = board::now() + ms;
  auto left = [&] { int32_t t = end - board::now(); return t > 0 ? (int)t : 0; };
  char ask[260];
  int len = snprintf(ask, sizeof ask, "GET %s HTTP/1.1\r\nHost: 10.5.5.9\r\nConnection: close\r\n\r\n", path);
  if (len >= (int)sizeof ask || !board::open(port, ms)) return 0;
  struct Shut { ~Shut() { board::close(); } } shut;
  if (!board::write(ask, len)) return 0;

  char line[120];
  int have = 0, at = 0, status = 0;
  auto next = [&]() -> int {                                 // the next byte, -1 at the end
    if (at == have) {
      if (idle) idle();
      have = board::read(part, sizeof part, left());
      at = 0;
      if (have <= 0) return have = 0, -1;
    }
    return part[at++];
  };
  auto read_line = [&]() -> bool {
    int n = 0, c;
    while ((c = next()) >= 0 && c != '\n')
      if (c != '\r' && n < (int)sizeof line - 1) line[n++] = c;
    line[n] = 0;
    return c >= 0;
  };
  if (!read_line() || strncmp(line, "HTTP/1.", 7)) return 0;
  status = atoi(line + 8);
  long size = -1;
  bool pieces = false;                                       // "chunked": every piece has its length in front
  while (read_line() && line[0]) {
    for (char *c = line; *c; c++) *c = tolower(*c);
    if (!strncmp(line, "content-length:", 15)) size = atol(line + 15);
    if (!strncmp(line, "transfer-encoding:", 18) && strstr(line, "chunked")) pieces = true;
  }
  if (line[0]) return 0;
  for (;;) {
    if (pieces) {
      if (!read_line()) return 0;
      size = strtol(line, nullptr, 16);
      if (!size) return status;
    }
    while (size) {
      if (at == have) {
        int c = next();
        if (c < 0) return size < 0 ? status : 0;             // without a length the end of the connection is the end
        at--;
      }
      int n = have - at;
      if (size > 0 && n > size) n = size;
      if (sink && !sink(who, part + at, n)) return status;
      at += n;
      if (size > 0) size -= n;
    }
    if (!pieces) return status;
    read_line();
  }
}

namespace {
struct Text { char *to; int n, room; };
bool collect(void *who, const uint8_t *d, int n) {
  Text &t = *(Text *)who;
  if (n > t.room - t.n) n = t.room - t.n;
  memcpy(t.to + t.n, d, n);
  t.n += n;
  return true;
}
}  // namespace

int Camera::text(const char *path, char *to, int room, int ms) {
  Text t = {to, 0, room - 1};
  int status = http(8080, path, collect, &t, ms);
  to[t.n] = 0;
  return status;
}

bool Camera::login() {
  if (password[0]) return true;
  char raw[34] = "";
  const char *p = board::camera_password;
  if (!*p) {                                                 // the Wi-Fi module tells it: 0, length, password
    Text t = {raw, 0, 33};
    if (http(80, "/bacpac/sd", collect, &t, 3000) != 200 || t.n < 3) return false;
    int n = raw[1] < t.n - 2 ? raw[1] : t.n - 2;
    memmove(raw, raw + 2, n);
    raw[n] = 0;
    p = raw;
  }
  char *q = password;
  for (; *p && q < password + sizeof password - 4; p++) {
    if (strchr("%&+#", *p) || *p <= ' ') q += sprintf(q, "%%%02X", *p & 255);
    else *q++ = *p;
  }
  *q = 0;
  return password[0];
}

Camera::Answer Camera::command(const char *path, int value, uint8_t *answer, int *n) {
  if (!login()) return NONE;
  char url[130];
  int len = snprintf(url, sizeof url, "/%s?t=%s", path, password);
  if (value >= 0) snprintf(url + len, sizeof url - len, "&p=%%%02x", value);
  Text t = {(char *)answer, 0, *n};
  int status = http(80, url, collect, &t, 5000);
  *n = t.n;
  if (status == 410) return ASLEEP;
  if (status == 403 || status == 401) password[0] = 0;       // it was changed: ask again next time
  if (!status) return NONE;
  return status == 200 && t.n && !answer[0] ? OK : REFUSED;
}

Camera::Answer Camera::set(const char *code, int value) {
  char path[12];
  uint8_t a[8];
  int n = sizeof a;
  snprintf(path, sizeof path, "camera/%s", code);
  return command(path, value, a, &n);
}

Camera::Answer Camera::power(bool on) {
  uint8_t a[8];
  int n = sizeof a;
  return command("bacpac/PW", on, a, &n);
}

Camera::Answer Camera::shutter(bool on) { return set("SH", on); }

Camera::Answer Camera::look() {
  uint8_t b[64];
  int n = sizeof b;
  Answer a = command("camera/sx", -1, b, &n);
  if (a == OK && n >= 52) {
    auto two = [&](int i) { return (uint16_t)(b[i] << 8 | b[i + 1]); };
    now.mode = b[1], now.every = b[5], now.view = b[7], now.photo = b[8];
    now.hours = b[12], now.minutes = b[13], now.seconds = b[14];
    now.preview = b[18] & 1, now.pal = b[18] >> 5 & 1;
    now.battery = b[19];
    now.photos_left = two(21), now.photos = two(23), now.minutes_left = two(25), now.videos = two(27);
    now.no_card = now.photos_left == 65535 && now.minutes_left == 65535;
    now.recording = b[29] == 1, now.busy = b[30] & 1, now.protune = b[30] >> 1 & 1;
    now.burst = b[32], now.loop = b[37], now.size = b[50], now.rate = b[51];
  } else if (a == OK) a = REFUSED;
  return state = a;
}

// ---- the list of files: only the largest number of a GOPRnnnn.MP4 is wanted

namespace {
struct Finder { char seen[13]; int n, best; };
bool find(void *who, const uint8_t *d, int len) {
  Finder &f = *(Finder *)who;
  for (; len--; d++) {
    if (f.n == 12) memmove(f.seen, f.seen + 1, 11), f.n = 11;
    f.seen[f.n++] = toupper(*d);
    if (f.n == 12 && !memcmp(f.seen, "GOPR", 4) && !memcmp(f.seen + 8, ".MP4", 4)) {
      int v = atoi(f.seen + 4);
      if (v > f.best) f.best = v;
    }
  }
  return true;
}
}  // namespace

bool Camera::newest(char name[16]) {
  Finder f = {{0}, 0, -1};
  if (http(8080, "/gp/gpMediaList", find, &f, 15000) != 200) return false;
  name[0] = 0;
  if (f.best >= 0) snprintf(name, 16, "GOPR%04d", f.best);
  return true;
}

// ---- the helper that also serves the app

static bool field(const char *json, const char *name, char *to, int room) {
  char want[16];
  snprintf(want, sizeof want, "\"%s\":\"", name);
  const char *p = strstr(json, want), *e;
  if (!p || !(e = strchr(p += strlen(want), '"')) || e - p >= room) return false;
  memcpy(to, p, e - p);
  to[e - p] = 0;
  return true;
}

bool Camera::helper() {
  char answer[200];
  for (int turn = 0; turn < 2; turn++) {
    if (text("/gp/hd2medialist?h3b", answer, sizeof answer, 8000) == 200 && field(answer, "key", key, sizeof key)) {
      if (!field(answer, "use", profile, sizeof profile)) profile[0] = 0;
      return true;
    }
    key[0] = 0;
    if (turn || text("/gp/gpExec?p=../../../../bin/sh&a=%22/tmp/fuse_d/app/start.sh%22&c=run", answer, sizeof answer, 8000) != 200) break;
    board::wait(300);
  }
  return false;
}

bool Camera::use(const char *name) {
  if (!key[0] && !helper()) return false;
  char url[80], answer[40];
  snprintf(url, sizeof url, "/gp/hd2medialist?h3b=%s&use=%s", key, *name ? name : "none");
  int status = text(url, answer, sizeof answer, 8000);
  if (status == 403) key[0] = 0;                             // the camera was started again
  if (status != 200 || strncmp(answer, "ok", 2)) return false;
  snprintf(profile, sizeof profile, "%s", name);
  return true;
}

// ---- live view

namespace {
struct Feed { Stream *stream; H264 *decoder; bool shown; };
void unit(void *who, uint8_t *d, size_t n) {
  Feed &f = *(Feed *)who;
  if (!f.shown) f.shown = f.decoder->nal(d, n);
}
bool feed(void *who, const uint8_t *d, int n) {
  Feed &f = *(Feed *)who;
  f.stream->feed(d, n);
  return !f.shown;                                           // the rest of the segment is not needed
}
// the newest segment is the last line of the list that is not a comment
struct Newest {
  char line[48];
  int n;
  char name[48];
  void line_end() {
    line[n] = 0;
    const char *slash = strrchr(line, '/');
    if (line[0] != '#' && strstr(line, ".ts")) strcpy(name, slash ? slash + 1 : line);
    n = 0;
  }
};
bool entries(void *who, const uint8_t *d, int n) {
  Newest &l = *(Newest *)who;
  for (; n--; d++) {
    if (*d == '\n') l.line_end();
    else if (*d != '\r' && l.n < (int)sizeof l.line - 1) l.line[l.n++] = *d;
  }
  return true;
}
}  // namespace

bool Camera::live(H264 &decoder, uint8_t *buffer, size_t room) {
  Newest list = {{0}, 0, ""};
  if (http(8080, "/live/amba.m3u8", entries, &list, 3000) != 200) return false;
  list.line_end();
  int32_t number = atol(list.name + strcspn(list.name, "0123456789"));
  if (!list.name[0] || number == last) return false;
  Feed f = {nullptr, &decoder, false};
  Stream stream(buffer, room, unit, &f);
  f.stream = &stream;
  stream.start();
  char path[60];
  snprintf(path, sizeof path, "/live/%s", list.name);
  if (http(8080, path, feed, &f, 3000) == 200 && !f.shown) stream.end();
  last = number;
  return f.shown;
}
