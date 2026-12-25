// What the module shows and does.
#pragma once
#include "camera.h"
#include "gyro.h"
#include "ui.h"

class Module {
public:
  explicit Module(Gyro &g);
  void tick();                                               // again and again

private:
  enum Act : uint8_t { NOTHING, SHUTTER, MODE, SETUP, BACK, TAB, MAIN, LESS, MORE = LESS + 4, ACTS = MORE + 4 };
  enum Page : uint8_t { SHOOT, SETTINGS };
  struct Choice { int size, rate, view, protune, photo, burst, every; };     // positions in the tables of module.cpp

  // input
  void poll();
  void handle(Act a);
  void turn(int row, int by);

  // the camera
  void look();
  void name_log();
  bool until(uint8_t Status::*field, uint8_t value, int ms, bool settled);
  bool change(const char *code, uint8_t value, uint8_t Status::*field);
  void press();
  void wake();
  bool wait_for(Camera::Answer a, int ms);
  void apply();
  void restart();
  void lapse();
  void show(), no_picture();
  Choice chosen() const;

  // the screen
  void refresh();
  static void page_of(void *who, Canvas &c) { ((Module *)who)->draw(c); }
  void draw(Canvas &c);
  void draw_top(Canvas &c), draw_bottom(Canvas &c), draw_small(Canvas &c), draw_settings(Canvas &c), draw_state(Canvas &c, int w, int h);
  void zone(Canvas &c, Act a, int x, int y, int w, int h);
  void say(const char *text, int ms = 2500);
  int lines(const char *label[4], char value[4][28]) const;
  int main_action() const;

  Camera camera;
  Gyro &gyro;
  Screen screen;
  View view;
  H264 decoder;
  uint8_t *room = nullptr;                                   // for one coded picture

  struct Zone { int16_t x, y, w, h; Act act; } zones[14];
  int zone_count = 0;
  volatile Act event = NOTHING, held = NOTHING;
  bool was_down = false, fired = false;
  uint32_t down_at = 0, up_at = 0, touched = 0;

  Page page = SHOOT;
  int tab = 0, profile = 0;
  Choice want = {};
  uint32_t dirty = 0, looked = 0, preview_asked = 0, last_picture = 0;
  bool live = false, recording = false, helped = false, listed = false;
  char clip[16] = "";                                        // the newest one on the camera's card, if listed
  const char *note = nullptr;
  uint32_t note_until = 0;

  int interval = 0;                                          // position in EVERY_MINUTES
  bool lapsing = false, dim = false;
  uint32_t next_shot = 0;
  int shots = 0;
};
