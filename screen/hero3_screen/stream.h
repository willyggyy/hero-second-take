// Takes the video out of the camera's live segments (MPEG transport stream) and hands it on as NAL units.
#pragma once
#include <stdint.h>
#include <string.h>

class Stream {
public:
  typedef void (*Nal)(void *who, uint8_t *d, size_t n);      // may change the data; 8 bytes behind it are free

  Stream(uint8_t *buffer, size_t room, Nal nal, void *who) : buf(buffer), room(room - 8), nal(nal), who(who) {}

  // forget the unfinished rest, for a new segment
  void start() { have = 0, n = 0, zeros = 0, pid = -1, inside = false, lost = false; }

  void feed(const uint8_t *d, size_t len) {
    while (len) {
      if (!have) {                                           // packets start with 0x47 and are 188 bytes long
        const uint8_t *s = (const uint8_t *)memchr(d, 0x47, len);
        if (!s) return;
        len -= s - d, d = s;
      }
      size_t take = sizeof pack - have;
      if (take > len) take = len;
      memcpy(pack + have, d, take);
      have += take, d += take, len -= take;
      if (have < sizeof pack) return;
      have = 0;
      packet();
    }
  }

  // the segment is over: what was collected last is complete
  void end() { finish(); }

private:
  void packet() {
    bool first = pack[1] & 0x40;
    int id = (pack[1] & 31) << 8 | pack[2], at = 4;
    if (pack[3] & 0x20) at += 1 + pack[4];                   // adaptation field
    if (!(pack[3] & 0x10) || at >= 188 || pack[1] & 0x80) return;
    if (first && at + 9 <= 188 && !pack[at] && !pack[at + 1] && pack[at + 2] == 1 && (pack[at + 3] & 0xF0) == 0xE0) {
      pid = id;                                              // a video packet begins
      at += 9 + pack[at + 8];
    }
    if (id != pid) return;
    for (; at < 188; at++) {
      uint8_t b = pack[at];
      if (zeros >= 2 && b == 1) {                            // 00 00 01: a unit ends, the next one begins
        finish();
        inside = true, zeros = 0;
        continue;
      }
      zeros = b ? 0 : zeros + 1;
      if (!inside) continue;
      if (n < room) buf[n++] = b;
      else lost = true;
    }
  }

  void finish() {
    while (n && !buf[n - 1]) n--;                            // zeros in front of the start code
    if (inside && n && !lost) nal(who, buf, n);
    n = 0, inside = false, lost = false;
  }

  uint8_t *buf, pack[188];
  size_t room, n = 0, have = 0;
  Nal nal;
  void *who;
  int pid = -1, zeros = 0;
  bool inside = false, lost = false;
};
