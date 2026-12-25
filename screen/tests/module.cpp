// the whole module without its hardware: screen, touch, Wi-Fi, sensor and card are played by bench.py
#include "runtime.h"
#include "../hero3_screen/board.h"
#include "../hero3_screen/module.h"

enum { NOW = 20, WAIT, WINDOW, PIXELS, LIGHT, FINGER, BUTTON, RADIO, OPEN, WRITE, READ, CLOSE, SENSOR_WRITE, SENSOR_READ, FILE_OPEN, FILE_WRITE, FILE_CLOSE, SETUP };

static Gyro gyro;
static bool busy;
static uint32_t last;
static void other_task(uint32_t t) {                         // on the ESP32 this is a task of its own
  if (busy || t - last < 20) return;
  busy = true, last = t;
  gyro.service();
  busy = false;
}

namespace board {
const int width = pc_call(SETUP, 0), height = pc_call(SETUP, 1);
const bool touch = pc_call(SETUP, 2);
const char *wifi_name = "GOPRO-BP-TEST", *camera_password = "";
void window(int x, int y, int w, int h) { pc_call(WINDOW, x, y, w, h); }
void pixels(const uint16_t *p, int n) { pc_call(PIXELS, num(p), n); }
void light(int percent) { pc_call(LIGHT, percent); }
bool finger(int *x, int *y) { return pc_call(FINGER, num(x), num(y)); }
bool button() { return pc_call(BUTTON); }
uint32_t now() {
  uint32_t t = pc_call(NOW);
  other_task(t);
  return t;
}
uint64_t micros() { return (uint64_t)(uint32_t)pc_call(NOW, 1) * 10; }
void wait(int ms) { do { int k = ms < 20 ? ms : 20; pc_call(WAIT, k), ms -= k, now(); } while (ms > 0); }
Radio radio() { return (Radio)pc_call(RADIO); }
bool open(int port, int ms) { return pc_call(OPEN, port, ms); }
bool write(const char *text, int n) { return pc_call(WRITE, num(text), n); }
int read(uint8_t *to, int n, int ms) { now(); return pc_call(READ, num(to), n, ms); }
void close() { pc_call(CLOSE); }
bool sensor_write(uint8_t reg, uint8_t value) { return pc_call(SENSOR_WRITE, reg, value); }
bool sensor_read(uint8_t reg, uint8_t *to, int n) { return pc_call(SENSOR_READ, reg, num(to), n); }
bool file_open(const char *name) { return pc_call(FILE_OPEN, num(name)); }
bool file_write(const char *text, int n) { return pc_call(FILE_WRITE, num(text), n); }
void file_close(const char *name) { pc_call(FILE_CLOSE, num(name)); }
}  // namespace board

int main() {
  Module *m = new Module(gyro);
  for (;;) m->tick();
}
