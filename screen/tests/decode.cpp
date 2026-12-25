// decodes all I pictures of a transport stream: the PC gives the data and gets the finished lines
#include "runtime.h"
#include "../hero3_screen/h264.h"
#include "../hero3_screen/stream.h"

enum { READ = 10, ROW = 11, PICTURE = 12, NOTE = 13 };
static uint8_t room[400000], in[1000];                    // large, for the test with noise
static H264 *dec;

static void rows(void *, int y, const uint8_t *l, const uint8_t *cb, const uint8_t *cr, int s, int h) { pc_call(ROW, y, num(l), num(cb), num(cr), s, h); }
static void nal(void *, uint8_t *d, size_t n) {
  if (dec->nal(d, n)) pc_call(PICTURE, dec->width, dec->height);
  else if (dec->trouble) pc_call(NOTE, num(dec->trouble));
}

int main() {
  H264 d(rows, nullptr);
  dec = &d;
  Stream s(room, sizeof room, nal, nullptr);
  s.start();
  for (int n; (n = pc_call(READ, num(in), sizeof in));) s.feed(in, n);
  s.end();
  return 0;
}
