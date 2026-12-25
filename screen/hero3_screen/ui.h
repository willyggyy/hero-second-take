// Drawing without a copy of the whole screen: a page is drawn slice by slice, and only slices that changed are sent.
#pragma once
#include <stdint.h>

struct Glyph { uint16_t code; int8_t x, y; uint8_t w, h, step; uint32_t at; };
struct Font { const Glyph *glyphs; int count, height; const uint8_t *dots; };
extern const Font TEXT, LARGE, ICONS, SEG28, SEG44, SEG80;   // font.h, made by tests/make_font.py

typedef uint16_t Colour;
constexpr Colour rgb(uint32_t c) { return (c >> 8 & 0xF800) | (c >> 5 & 0x07E0) | (c >> 3 & 0x1F); }
// the same colours as in the app
constexpr Colour SHELL = rgb(0xDBE1E2), PANEL = rgb(0xF4F7F7), INK = rgb(0x1A2022), QUIET = rgb(0x535E62), LINE = rgb(0xC3CBCD),
                 LCD = rgb(0xC8D1C4), LCD_INK = rgb(0x17211B), LCD_OFF = rgb(0xBBC5B7), REC = rgb(0xD3281D), LINK = rgb(0x1560B8), WHITE = 0xFFFF;

int width(const Font &f, const char *s);
int width7(const Font &f, const char *s);

class Canvas {
public:
  static const int SLICE = 8;
  void fill(int x, int y, int w, int h, Colour c);
  void round(int x, int y, int w, int h, int r, Colour c);   // rounded corners; r = w / 2 gives a disc
  int text(const Font &f, int x, int y, const char *s, Colour c);          // y: top of the line; returns where it ends
  void centre(const Font &f, int x, int w, int y, const char *s, Colour c) { text(f, x + (w - width(f, s)) / 2, y, s, c); }
  int digits(const Font &f, int x, int y, const char *s, Colour c = LCD_INK, Colour off = LCD_OFF);  // seven segments
  void battery(int x, int y, int bars, Colour c, Colour off);
  bool first;                                                // the first slice of the page

private:
  friend class Screen;
  void dots(const Font &f, const Glyph &g, int x, int y, Colour c);
  uint16_t *px;
  int w, y0, y1;
};

class Screen {
public:
  typedef void (*Page)(void *who, Canvas &c);
  void draw(int y0, int y1, Page page, void *who);           // y0 and y1 are multiples of 8
  void forget(int y0, int y1);                               // something else was drawn there

private:
  uint32_t sent[40] = {0};
};

// shows the pictures of the live view, reduced to fit the box
class View {
public:
  View(int width, int height) : bw(width), bh(height) {}
  static void rows(void *who, int y, const uint8_t *luma, const uint8_t *cb, const uint8_t *cr, int stride, int half);
  void clear() { sw = 0; }                                   // the box was used for something else
  int height() const { return bh; }
  const class H264 *from = nullptr;                          // knows the size of the pictures

private:
  void source(int width, int height);
  void line(const uint8_t *a, const uint8_t *b, int f, const uint8_t *cb, const uint8_t *cr);
  int bw, bh, sw = 0, sh = 0, w = 0, h = 0, out = 0;
  uint32_t step = 0;
};
