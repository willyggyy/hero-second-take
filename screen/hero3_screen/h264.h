// Decodes the I pictures of the HERO3's live view with very little memory: only one row of macroblocks is
// kept, and finished rows are handed on at once.
// The camera sends H.264 with CAVLC, 4:2:0, progressive, and an I picture every 8 frames (read from its firmware).
#pragma once
#include <stddef.h>
#include <stdint.h>

class H264 {
public:
  // 16 finished lines starting at line y; chroma lines are half as wide and half as many
  typedef void (*Rows)(void *who, int y, const uint8_t *luma, const uint8_t *cb, const uint8_t *cr, int stride, int half);

  H264(Rows rows, void *who);
  ~H264();
  // One NAL unit without its start code. It is changed in place, and 8 bytes behind it must be writable.
  // Returns true when a picture is complete.
  bool nal(uint8_t *d, size_t n);

  int width = 0, height = 0;                                 // 0 until the first parameter set
  bool full = false;                                         // brightness 0-255 instead of 16-235
  const char *trouble = nullptr;                             // why the last picture was not decoded

private:
  struct Bits {
    const uint8_t *p;
    uint32_t pos, end;
    uint32_t peek(int n) const {                             // 1 to 25 bits; zeros behind the end
      if (pos > end) return 0;
      const uint8_t *q = p + (pos >> 3);
      return ((uint32_t)q[0] << 24 | q[1] << 16 | q[2] << 8 | q[3]) << (pos & 7) >> (32 - n);
    }
    uint32_t get(int n) { uint32_t v = peek(n); pos += n; return v; }
    uint32_t ue();
    int32_t se() { uint32_t v = ue(); return v & 1 ? (int32_t)(v >> 1) + 1 : -(int32_t)(v >> 1); }
    bool more() const { return pos < end; }
    int fail() { pos = end + 1; return 0; }
  } b;

  bool sps(), pps(), slice(int type, int ref);
  void lists(bool pic, bool eight);
  void scales();
  bool macroblock();
  int residual(int nc, int most, const uint8_t *scan, int step, int32_t *out);
  void intra4(int blk, int mode), intra8(int blk, int mode), intra16(int mode), chroma(uint8_t *c, int mode);
  void add4(uint8_t *d, int stride, int32_t *c), add8(uint8_t *d, int32_t *c);
  bool room(int w, int h);

  Rows rows;
  void *who;
  bool have_sps = false, have_pps = false;
  // from the parameter sets
  int mbw = 0, mbh = 0, frame_bits = 4, poc_type = 0, poc_bits = 4, qp0 = 26, cqp[2] = {0, 0};
  bool poc_zero = false, frame_only = true, bottom_poc = false, deblock = false, redundant = false, t8 = false, seq_lists = false, cabac = false;
  uint8_t seq4[6][16], seq8[2][64], w4[6][16], w8[2][64];    // scaling lists
  uint16_t ls4[3][6][16], ls8[6][64];
  // the picture being decoded
  int mbx = 0, mby = 0, first = 0, qp = 26, stride = 0, half = 0;
  uint8_t *mem = nullptr, *Y = nullptr, *C[2] = {nullptr, nullptr};      // the first line is the one above the row
  uint8_t *top_n = nullptr, *top_mode = nullptr;             // coefficient counts and prediction modes above
  uint8_t left_n[8], left_mode[4];
  bool L, T, TL, TR;                                         // neighbours that may be used
};
