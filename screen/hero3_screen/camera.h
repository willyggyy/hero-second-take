// Talks to the camera: its Wi-Fi commands on port 80, live view and helper on port 8080.
#pragma once
#include <stdint.h>
#include "h264.h"
#include "stream.h"

struct Status {                                              // what camera/sx tells
  uint8_t mode, view, photo, every, hours, minutes, seconds, battery, burst, loop, size, rate;
  uint8_t recording, busy, protune, pal, preview, no_card;   // 0 or 1
  uint16_t photos_left, photos, minutes_left, videos;
};

class Camera {
public:
  enum Answer { NONE, ASLEEP, REFUSED, OK };                 // NONE: no connection

  Status now = {};
  Answer state = NONE;                                       // result of the last question about the status

  Answer look();                                             // reads the status
  Answer set(const char *code, int value);                   // camera/CC with one value
  Answer power(bool on);
  Answer shutter(bool on);
  bool newest(char name[16]);                                // name of the newest clip without ending

  // picture profiles on the card; they need the helper of the app
  bool helper();
  bool use(const char *profile);
  char profile[8] = "";                                      // in use from the next start of the camera, "" none

  // one picture of the live view -> true when a new one was shown
  bool live(H264 &decoder, uint8_t *buffer, size_t room);
  void rest() { last = -1; }                                 // the preview was off in between

  // called while waiting for the network, so that a touch is not missed
  void (*idle)() = nullptr;

private:
  typedef bool (*Sink)(void *who, const uint8_t *d, int n);  // false: enough
  int http(int port, const char *path, Sink sink, void *who, int ms);
  Answer command(const char *path, int value, uint8_t *answer, int *n);
  int text(const char *path, char *to, int room, int ms);
  bool login();

  char password[70] = "", key[20] = "";
  int32_t last = -1;                                         // number of the segment shown last
};
