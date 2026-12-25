#include "gyro.h"
#include <stdio.h>
#include <string.h>
#include "board.h"

static const char HEAD[] =
    "GYROFLOW IMU LOG\n"
    "version,1.3\n"
    "id,hero3_screen\n"
    "orientation,XYZ\n"
    "note,GY-521 on a GoPro HERO3 Black\n"
    "tscale,0.0001\n"
    "gscale,0.000532113\n"                                   // 32.8 steps for 1 degree per second, in radians
    "ascale,0.000244140625\n"                                // 4096 steps for 1 g
    "t,gx,gy,gz,ax,ay,az\n";

bool Gyro::begin() {
  uint8_t who = 0;
  if (!board::sensor_read(0x75, &who, 1) || who == 0 || who == 0xFF) return false;
  static const uint8_t setup[][2] = {
      {0x6B, 0x80}, {0, 0}, {0x6B, 0x01},                    // start afresh, wait, clock from the gyroscope
      {0x19, 4}, {0x1A, 2}, {0x1B, 0x10}, {0x1C, 0x10},      // 200 per second, 98 Hz filter, 1000 degrees per second, 8 g
      {0x38, 0x10}, {0x6A, 0x04}, {0x23, 0x78}, {0x6A, 0x40}};      // empty the sensor's own memory, collect both kinds there
  for (auto &s : setup) {
    if (!s[0]) { board::wait(100); continue; }
    if (!board::sensor_write(s[0], s[1])) return false;
  }
  board::wait(30);
  last = 0;
  return true;
}

void Gyro::service() {
  if (!awake) {
    uint32_t t = board::now();
    if (tried && t - tried < 3000) return;
    tried = t | 1;
    awake = begin();
    if (!awake) { said = NO_SENSOR; return; }
    if (said == NO_SENSOR) said = READY;
  }
  uint8_t c[2], full = 0;
  if (!board::sensor_read(0x3A, &full, 1) || !board::sensor_read(0x72, c, 2)) { awake = false; return; }
  int64_t t = (int64_t)board::micros() * 256;
  int n = (c[0] << 8 | c[1]) / 12;
  if (full & 0x10 || n > 84) {                               // too late: samples were lost, their order is unknown
    board::sensor_write(0x6A, 0x44);
    last = 0;
    return;
  }
  if (n) {
    // The sensor's clock is up to 1 % off. The times follow the exact clock of the ESP32, but smoothly.
    int64_t newest = t - step / 2;
    if (!last) last = newest - (int64_t)n * step;
    int64_t error = newest - (last + (int64_t)n * step);
    if (error > 256 * 50000 || error < -256 * 50000) last = newest - (int64_t)n * step;
    else {
      last += error / 64;
      step += (int32_t)(error / (16384 * n));
      const int32_t least = 4750 * 256, most = 5250 * 256;
      step = step < least ? least : step > most ? most : step;
    }
    take(n);
  }

  // the file starts a little before the clip and ends a little after it; then it gets the name of the clip
  uint32_t now = board::now();
  if (open && !recording && !stopped) stopped = now | 1;
  if (open && stopped && (recording || (now - stopped > 1000 && (named || now - stopped > 40000)))) close();
  if (!recording) refused = false;
  if (recording && !open && !refused) {
    open = board::file_open("recording.tmp") && board::file_write(HEAD, sizeof HEAD - 1);
    said = open ? WRITING : NO_CARD;
    refused = !open;
    named = false;
    written = made > KEPT - RATE / 2 ? made - KEPT + RATE / 2 : 0;
    stopped = 0;
  }
  if (open && (!stopped || now - stopped < 1000)) write();
}

void Gyro::take(int n) {
  while (n) {
    uint8_t d[120];
    int k = n < 10 ? n : 10;
    if (!board::sensor_read(0x74, d, k * 12)) { awake = false; return; }
    for (int i = 0; i < k; i++) {
      last += step;
      Sample &s = ring[made % KEPT];
      s.t = (uint32_t)(last / 25600);
      for (int j = 0; j < 6; j++) {                          // acceleration comes first from the sensor
        const uint8_t *q = d + i * 12 + j * 2;
        s.v[(j + 3) % 6] = (int16_t)(q[0] << 8 | q[1]);
      }
      made++;
    }
    n -= k;
  }
}

void Gyro::write() {
  char text[512];
  int n = 0;
  if (made - written > (uint32_t)KEPT) written = made - KEPT;
  while (written != made) {
    const Sample &s = ring[written++ % KEPT];
    n += snprintf(text + n, sizeof text - n, "%lu,%d,%d,%d,%d,%d,%d\n", (unsigned long)s.t, s.v[0], s.v[1], s.v[2], s.v[3], s.v[4], s.v[5]);
    if (n < (int)sizeof text - 56 && written != made) continue;
    if (!board::file_write(text, n)) {
      close();
      said = NO_CARD, refused = true;
      return;
    }
    n = 0;
  }
}

void Gyro::close() {
  board::file_close(named ? clip : "");
  open = named = false;
  said = READY;
}

void Gyro::name(const char *c) {
  snprintf(clip, sizeof clip, "%s", c);
  named = true;
}
