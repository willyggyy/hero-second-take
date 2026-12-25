// Writes down every movement while the camera records, because the HERO3 has no gyroscope of its own.
// The result is a .gcsv file, which pc/gopro.py and the free program Gyroflow understand.
#pragma once
#include <stdint.h>

class Gyro {
public:
  enum State { NO_SENSOR, READY, WRITING, NO_CARD };

  // for the task that does nothing else: call every 20 ms or so
  void service();

  // for the main program
  void start() { recording = true; }                         // the camera began to record
  void stop() { recording = false; }                         // it stopped; the name of the clip follows
  void name(const char *of_clip);                            // "": not known
  State state() const { return said; }

private:
  static const int RATE = 200, KEPT = 3 * RATE;              // samples per second; what is remembered from before
  struct Sample { uint32_t t; int16_t v[6]; };               // 1/10000 s; turning x y z, acceleration x y z

  bool begin();
  void take(int n);
  void write();
  void close();

  volatile bool recording = false, named = false;
  volatile State said = NO_SENSOR;
  char clip[16] = "";
  bool open = false, refused = false, awake = false;
  uint32_t tried = 0, stopped = 0;
  Sample ring[KEPT];
  uint32_t made = 0, written = 0;                            // counters, ring index = counter % KEPT
  int64_t last = 0;                                          // time of the newest sample and distance of two, 1/256 us
  int32_t step = 5000 * 256;
};
