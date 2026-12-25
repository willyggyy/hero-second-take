#include "ui.h"
#include <initializer_list>
#include "board.h"
#include "font.h"
#include "h264.h"

static uint32_t letter(const char *&s) {                     // UTF-8
  uint8_t c = *s++;
  if (c < 0x80) return c;
  int more = c >= 0xE0 ? 2 : 1;
  uint32_t v = c & (more == 2 ? 15 : 31);
  while (more-- && (*s & 0xC0) == 0x80) v = v << 6 | (*s++ & 63);
  return v;
}

static const Glyph *glyph(const Font &f, uint32_t code) {
  int a = 0, b = f.count - 1;
  while (a <= b) {
    int m = (a + b) / 2;
    if (f.glyphs[m].code == code) return f.glyphs + m;
    if (f.glyphs[m].code < code) a = m + 1;
    else b = m - 1;
  }
  return nullptr;
}

int width(const Font &f, const char *s) {
  int w = 0;
  while (*s) if (const Glyph *g = glyph(f, letter(s))) w += g->step;
  return w;
}
int width7(const Font &f, const char *s) {
  int w = 0;
  for (; *s; s++) w += glyph(f, *s == ' ' ? '8' : *s)->step;
  return w;
}

static inline Colour mix(Colour under, Colour over, int a) { // a: 0 to 32
  uint32_t u = (under | (uint32_t)under << 16) & 0x07E0F81F, o = (over | (uint32_t)over << 16) & 0x07E0F81F;
  u = (u + ((o - u) * a >> 5)) & 0x07E0F81F;
  return u | u >> 16;
}

void Canvas::fill(int x, int y, int fw, int fh, Colour c) {
  int x1 = x + fw < w ? x + fw : w, b = y + fh < y1 ? y + fh : y1;
  if (x < 0) x = 0;
  for (int j = y > y0 ? y : y0; j < b; j++)
    for (int i = x; i < x1; i++) px[(j - y0) * w + i] = c;
}

static uint32_t root(uint32_t v) {
  uint32_t r = 0;
  for (uint32_t b = 1u << 30; b; b >>= 2) {
    if (v >= r + b) v -= r + b, r = (r >> 1) + b;
    else r >>= 1;
  }
  return r;
}

void Canvas::round(int x, int y, int fw, int fh, int r, Colour c) {
  for (int j = y > y0 ? y : y0; j < y + fh && j < y1; j++) {
    int d = j < y + r ? y + r - j : j >= y + fh - r ? j - (y + fh - r) + 1 : 0, in = 0;
    if (d) {                                                 // how far the edge moves in, in 1/32 pixels, from the middle of the line
      int v = 32 * d - 16;
      in = 32 * r - root(1024 * r * r - v * v);
    }
    int whole = (in + 31) >> 5, part = whole * 32 - in;
    fill(x + whole, j, fw - 2 * whole, 1, c);
    if (part)
      for (int i : {x + whole - 1, x + fw - whole})
        if (i >= 0 && i < w) {
          Colour &p = px[(j - y0) * w + i];
          p = mix(p, c, part);
        }
  }
}

void Canvas::dots(const Font &f, const Glyph &g, int x, int y, Colour c) {
  x += g.x, y += g.y;
  if (y >= y1 || y + g.h <= y0) return;
  for (int j = y > y0 ? y : y0; j < y + g.h && j < y1; j++) {
    uint32_t at = (uint32_t)(j - y) * g.w;
    uint16_t *to = px + (j - y0) * w;
    for (int i = x; i < x + g.w; i++, at++) {
      int a = f.dots[g.at + (at >> 1)] >> (at & 1 ? 0 : 4) & 15;
      if (a && i >= 0 && i < w) to[i] = a == 15 ? c : mix(to[i], c, 2 * a + 2);
    }
  }
}

int Canvas::text(const Font &f, int x, int y, const char *s, Colour c) {
  while (*s)
    if (const Glyph *g = glyph(f, letter(s))) dots(f, *g, x, y, c), x += g->step;
  return x;
}

int Canvas::digits(const Font &f, int x, int y, const char *s, Colour c, Colour off) {
  const Glyph *all = glyph(f, '8');
  for (; *s; s++) {
    const Glyph *g = *s == ' ' ? all : glyph(f, *s);
    if (!g) continue;
    if (g->step == all->step) dots(f, *all, x, y, off);      // unlit segments shine through a little
    if (*s != ' ') dots(f, *g, x, y, c);
    x += g->step;
  }
  return x;
}

void Canvas::battery(int x, int y, int bars, Colour c, Colour off) {
  fill(x, y, 30, 2, c), fill(x, y + 16, 30, 2, c), fill(x, y, 2, 18, c), fill(x + 28, y, 2, 18, c), fill(x + 30, y + 5, 4, 8, c);
  if (bars == 4) text(ICONS, x + 7, y + 2, "c", c);          // charging
  else for (int i = 0; i < 3; i++) fill(x + 4 + i * 8, y + 4, 6, 10, bars > i ? c : off);
}

void Screen::draw(int from, int to, Page page, void *who) {
  static uint16_t px[320 * Canvas::SLICE];
  Canvas c;
  c.px = px, c.w = board::width;
  for (int y = from; y < to; y += Canvas::SLICE) {
    c.y0 = y, c.y1 = y + Canvas::SLICE, c.first = y == from;
    page(who, c);
    uint32_t sum = 0x811C9DC5;
    const uint32_t *p = (const uint32_t *)px;
    for (int n = c.w * Canvas::SLICE / 2; n--;) sum = (sum ^ *p++) * 0x01000193, sum ^= sum >> 15;
    sum |= 1;
    if (sum == sent[y / Canvas::SLICE]) continue;
    sent[y / Canvas::SLICE] = sum;
    board::window(0, y, c.w, Canvas::SLICE);
    board::pixels(px, c.w * Canvas::SLICE);
  }
}

void Screen::forget(int from, int to) {
  for (int i = from / Canvas::SLICE; i < (to + Canvas::SLICE - 1) / Canvas::SLICE; i++) sent[i] = 0;
}

// ---- live view

void View::source(int width, int height) {
  if (width == sw && height == sh) return;
  sw = width, sh = height;
  uint32_t sx = ((uint32_t)sw << 16) / bw, sy = ((uint32_t)sh << 16) / bh;
  step = sx > sy ? sx : sy;
  w = ((uint32_t)sw << 16) / step, h = ((uint32_t)sh << 16) / step;
  w = w > bw ? bw : w, h = h > bh ? bh : h;
  static uint16_t black[320];
  for (int y = 0; y < bh; y++) board::window(0, y, bw, 1), board::pixels(black, bw);
}

void View::rows(void *who, int y, const uint8_t *luma, const uint8_t *cb, const uint8_t *cr, int stride, int half) {
  View &v = *(View *)who;
  if (y == 0) {
    v.source(v.from->width, v.from->height);
    v.out = 0;
    board::window((v.bw - v.w) / 2, (v.bh - v.h) / 2, v.w, v.h);
  }
  for (; v.out < v.h; v.out++) {
    int32_t at = (uint32_t)v.out * v.step + v.step / 2 - 32768;              // position between two lines, 1/65536
    if (at < 0) at = 0;
    int line = (at >> 16) - y;
    if (line > 14 && y + 16 < v.sh) return;                  // needs the next 16 lines; the last one of these stays readable
    if (line > 15) line = 15;
    const uint8_t *a = luma + line * stride, *b = line < 15 && y + line + 1 < v.sh ? a + stride : a;
    int c = line < 0 ? 0 : line >> 1;
    v.line(a, b, at >> 8 & 255, cb + c * half, cr + c * half);
  }
}

static inline int clip(int v) { return v < 0 ? 0 : v > 255 ? 255 : v; }

void View::line(const uint8_t *a, const uint8_t *b, int f, const uint8_t *cb, const uint8_t *cr) {
  static uint16_t px[320];
  bool full = from->full;
  int gain = full ? 256 : 298, black = full ? 0 : 16, k = full ? 220 : 256;
  uint32_t at = step / 2 > 32768 ? step / 2 - 32768 : 0;
  for (int i = 0; i < w; i++, at += step) {
    int x = at >> 16, g = at >> 8 & 255, n = x + 1 < sw ? x + 1 : x;
    int l = ((a[x] * (256 - g) + a[n] * g) * (256 - f) + (b[x] * (256 - g) + b[n] * g) * f) >> 16;
    int u = (cb[x >> 1] - 128) * k >> 8, v = (cr[x >> 1] - 128) * k >> 8;
    l = (l - black) * gain + 128;
    int r = clip((l + 409 * v) >> 8), gr = clip((l - 100 * u - 208 * v) >> 8), bl = clip((l + 516 * u) >> 8);
    px[i] = (r & 0xF8) << 8 | (gr & 0xFC) << 3 | bl >> 3;
  }
  board::pixels(px, w);
}
