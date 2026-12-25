#include "h264.h"
#include <stdlib.h>
#include <string.h>

namespace {

const uint8_t zig4[16] = {0, 1, 4, 8, 5, 2, 3, 6, 9, 12, 13, 10, 7, 11, 14, 15};
const uint8_t zig8[64] = {0,  1,  8,  16, 9,  2,  3,  10, 17, 24, 32, 25, 18, 11, 4,  5,  12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6,  7,  14, 21, 28,
                          35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61, 54, 47, 55, 62, 63};
const uint8_t blk_x[16] = {0, 1, 0, 1, 2, 3, 2, 3, 0, 1, 0, 1, 2, 3, 2, 3}, blk_y[16] = {0, 0, 1, 1, 0, 0, 1, 1, 2, 2, 3, 3, 2, 2, 3, 3};
const uint8_t cbp_intra[48] = {47, 31, 15, 0,  23, 27, 29, 30, 7,  11, 13, 14, 39, 43, 45, 46, 16, 3,  5,  10, 12, 19, 21, 26,
                               28, 35, 37, 42, 44, 1,  2,  4,  8,  17, 18, 20, 24, 6,  9,  22, 25, 32, 33, 34, 36, 40, 38, 41};
const uint8_t chroma_qp[52] = {0,  1,  2,  3,  4,  5,  6,  7,  8,  9,  10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25,
                               26, 27, 28, 29, 29, 30, 31, 32, 32, 33, 34, 34, 35, 35, 36, 36, 37, 37, 37, 38, 38, 38, 39, 39, 39, 39};
const uint8_t norm4[6][3] = {{10, 16, 13}, {11, 18, 14}, {13, 20, 16}, {14, 23, 18}, {16, 25, 20}, {18, 29, 23}};
const uint8_t norm8[6][6] = {{20, 18, 32, 19, 25, 24}, {22, 19, 35, 21, 28, 26}, {26, 23, 42, 24, 33, 31}, {28, 25, 45, 26, 35, 33}, {32, 28, 51, 30, 40, 38}, {36, 32, 58, 34, 46, 43}};
// default scaling lists, in zigzag order
const uint8_t dflt4[2][16] = {{6, 13, 13, 20, 20, 20, 28, 28, 28, 28, 32, 32, 32, 37, 37, 42}, {10, 14, 14, 20, 20, 20, 24, 24, 24, 24, 27, 27, 27, 30, 30, 34}};
const uint8_t dflt8[2][64] = {
    {6,  10, 10, 13, 11, 13, 16, 16, 16, 16, 18, 18, 18, 18, 18, 23, 23, 23, 23, 23, 23, 25, 25, 25, 25, 25, 25, 25, 27, 27, 27, 27,
     27, 27, 27, 27, 29, 29, 29, 29, 29, 29, 29, 31, 31, 31, 31, 31, 31, 33, 33, 33, 33, 33, 36, 36, 36, 36, 38, 38, 38, 40, 40, 42},
    {9,  13, 13, 15, 13, 15, 17, 17, 17, 17, 19, 19, 19, 19, 19, 21, 21, 21, 21, 21, 21, 22, 22, 22, 22, 22, 22, 22, 24, 24, 24, 24,
     24, 24, 24, 24, 25, 25, 25, 25, 25, 25, 25, 27, 27, 27, 27, 27, 27, 28, 28, 28, 28, 28, 30, 30, 30, 30, 32, 32, 32, 33, 33, 35}};

// coeff_token: length and code for 4 * coefficients + trailing ones
const uint8_t tok_len[3][68] = {
    {1,  0,  0,  0,  6,  2,  0,  0,  8,  6,  3,  0,  9,  8,  7,  5,  10, 9,  8,  6,  11, 10, 9,  7,  13, 11, 10, 8,  13, 13, 11, 9,  13, 13,
     13, 10, 14, 14, 13, 11, 14, 14, 14, 13, 15, 15, 14, 14, 15, 15, 15, 14, 16, 15, 15, 15, 16, 16, 16, 15, 16, 16, 16, 16, 16, 16, 16, 16},
    {2,  0,  0,  0,  6,  2,  0,  0,  6,  5,  3,  0,  7,  6,  6,  4,  8,  6,  6,  4,  8,  7,  7,  5,  9,  8,  8,  6,  11, 9,  9,  6,  11, 11,
     11, 7,  12, 11, 11, 9,  12, 12, 12, 11, 12, 12, 12, 11, 13, 13, 13, 12, 13, 13, 13, 13, 13, 14, 13, 13, 14, 14, 14, 13, 14, 14, 14, 14},
    {4, 0, 0, 0, 6, 4, 0, 0, 6, 5, 4, 0, 6, 5, 5, 4, 7, 5, 5, 4, 7, 5, 5, 4, 7, 6, 6, 4, 7, 6, 6, 4,  8,  7,
     7, 5, 8, 8, 7, 6, 9, 8, 8, 7, 9, 9, 8, 8, 9, 9, 9, 8, 10, 9, 9, 9, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10}};
const uint8_t tok_code[3][68] = {
    {1,  0, 0,  0, 5,  1,  0,  0,  7,  4,  1, 0,  7,  6,  5,  3, 7,  6, 5, 3,  7,  6,  5,  4, 15, 6,  5, 4,  11, 14, 5, 4, 8, 10,
     13, 4, 15, 14, 9, 4, 11, 10, 13, 12, 15, 14, 9, 12, 11, 10, 13, 8, 15, 1, 9, 12, 11, 14, 13, 8, 7, 10, 9, 12, 4, 6, 5, 8},
    {3,  0, 0,  0,  11, 2, 0,  0,  7,  7, 3, 0,  7, 10, 9,  5,  7,  6,  5,  4,  4, 6,  5, 6, 7, 6, 5, 8, 15, 6, 5, 4, 11, 14,
     13, 4, 15, 10, 9, 4, 11, 14, 13, 12, 8, 10, 9, 8, 15, 14, 13, 12, 11, 10, 9, 12, 7, 11, 6, 8, 9, 8, 10, 1, 7, 6, 5, 4},
    {15, 0,  0,  0,  15, 14, 0,  0,  11, 15, 13, 0,  8, 12, 14, 12, 15, 10, 11, 11, 11, 8, 9, 10, 9,  14, 13, 9,  8, 10, 9, 8, 15, 14,
     13, 13, 11, 14, 10, 12, 15, 10, 13, 12, 11, 14, 9, 12, 8,  10, 13, 8,  13, 7,  9,  12, 9, 12, 11, 10, 5, 8, 7, 6, 1, 4, 3, 2}};
const uint8_t dc_len[20] = {2, 0, 0, 0, 6, 1, 0, 0, 6, 6, 3, 0, 6, 7, 7, 6, 6, 8, 8, 7}, dc_code[20] = {1, 0, 0, 0, 7, 1, 0, 0, 4, 6, 1, 0, 3, 3, 2, 5, 2, 3, 2, 0};
// total_zeros for 2 to 15 coefficients
const uint8_t tz_len[14][15] = {{3, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 6, 6, 6, 6}, {4, 3, 3, 3, 4, 4, 3, 3, 4, 5, 5, 6, 5, 6}, {5, 3, 4, 4, 3, 3, 3, 4, 3, 4, 5, 5, 5},
                                {4, 4, 4, 3, 3, 3, 3, 3, 4, 5, 4, 5}, {6, 5, 3, 3, 3, 3, 3, 3, 4, 3, 6}, {6, 5, 3, 3, 3, 2, 3, 4, 3, 6}, {6, 4, 5, 3, 2, 2, 3, 3, 6},
                                {6, 6, 4, 2, 2, 3, 2, 5}, {5, 5, 3, 2, 2, 2, 4}, {4, 4, 3, 3, 1, 3}, {4, 4, 2, 1, 3}, {3, 3, 1, 2}, {2, 2, 1}, {1, 1}};
const uint8_t tz_code[14][15] = {{7, 6, 5, 4, 3, 5, 4, 3, 2, 3, 2, 3, 2, 1, 0}, {5, 7, 6, 5, 4, 3, 4, 3, 2, 3, 2, 1, 1, 0}, {3, 7, 5, 4, 6, 5, 4, 3, 3, 2, 2, 1, 0},
                                 {5, 4, 3, 7, 6, 5, 4, 3, 2, 1, 1, 0}, {1, 1, 7, 6, 5, 4, 3, 2, 1, 1, 0}, {1, 1, 5, 4, 3, 3, 2, 1, 1, 0}, {1, 1, 1, 3, 3, 2, 2, 1, 0},
                                 {1, 0, 1, 3, 2, 1, 1, 1}, {1, 0, 1, 3, 2, 1, 1}, {0, 1, 1, 2, 1, 3}, {0, 1, 1, 1, 1}, {0, 1, 1, 1}, {0, 1, 1}, {0, 1}};
const uint8_t dcz_len[3][4] = {{1, 2, 3, 3}, {1, 2, 2, 0}, {1, 1, 0, 0}}, dcz_code[3][4] = {{1, 1, 1, 0}, {1, 1, 0, 0}, {1, 0, 0, 0}};
const uint8_t run_len[6][7] = {{1, 1}, {1, 2, 2}, {2, 2, 2, 2}, {2, 2, 2, 3, 3}, {2, 2, 3, 3, 3, 3}, {2, 3, 3, 3, 3, 3, 3}};
const uint8_t run_code[6][7] = {{1, 0}, {1, 1, 0}, {3, 2, 1, 0}, {3, 2, 1, 1, 0}, {3, 2, 3, 2, 1, 0}, {3, 0, 1, 3, 2, 5, 4}};

// the codes above, ready to look up: value << 5 | length, in the small tables value << 4 | length
uint16_t tok_short[3][256], tok_long0[1024], tok_long1[256], tok_long2[32], dc_tok[256];
uint8_t tz_fast[14][64], dcz_fast[3][8], run_fast[6][8];

template <class E> void spread(E *t, int bits, uint32_t code, int len, int value, uint32_t size) {
  for (uint32_t i = code << (bits - len), n = 1u << (bits - len); n--; i++)
    if (i < size) t[i] = value << (sizeof(E) == 1 ? 4 : 5) | len;
}

void prepare() {
  static bool done;
  if (done) return;
  done = true;
  uint16_t *far[3] = {tok_long0, tok_long1, tok_long2};
  const int far_bits[3] = {16, 14, 10}, far_size[3] = {1024, 256, 32};
  for (int k = 0; k < 3; k++)
    for (int i = 0; i < 68; i++) {
      int n = tok_len[k][i];
      if (!n) continue;
      if (n <= 8) spread(tok_short[k], 8, tok_code[k][i], n, i, 256);
      else spread(far[k], far_bits[k], tok_code[k][i], n, i, far_size[k]);
    }
  for (int i = 0; i < 20; i++) if (dc_len[i]) spread(dc_tok, 8, dc_code[i], dc_len[i], i, 256);
  for (int k = 0; k < 14; k++) for (int i = 0; i < 15 - k; i++) spread(tz_fast[k], 6, tz_code[k][i], tz_len[k][i], i, 64);
  for (int k = 0; k < 3; k++) for (int i = 0; i < 4 - k; i++) spread(dcz_fast[k], 3, dcz_code[k][i], dcz_len[k][i], i, 8);
  for (int k = 0; k < 6; k++) for (int i = 0; i < k + 2; i++) spread(run_fast[k], 3, run_code[k][i], run_len[k][i], i, 8);
}

inline uint8_t clip(int v) { return v & ~255 ? (v < 0 ? 0 : 255) : v; }

}  // namespace

uint32_t H264::Bits::ue() {
  uint32_t v = peek(25);
  if (!v) return fail();                                     // longer than anything in these streams: damaged data
  int zeros = __builtin_clz(v) - 7;
  pos += zeros;
  return (zeros > 24 ? 0 : get(zeros + 1)) - 1;
}

H264::H264(Rows r, void *w) : rows(r), who(w) { prepare(); }
H264::~H264() { free(mem); }

bool H264::nal(uint8_t *d, size_t n) {
  if (n < 2) return false;
  int ref = d[0] >> 5 & 3, type = d[0] & 31;
  if (type != 1 && type != 5 && type != 7 && type != 8) return false;
  size_t out = 0;                                            // 00 00 03 -> 00 00
  for (size_t i = 1, zeros = 0; i < n; i++) {
    if (zeros >= 2 && d[i] == 3) { zeros = 0; continue; }
    zeros = d[i] ? 0 : zeros + 1;
    d[out++] = d[i];
  }
  while (out && !d[out - 1]) out--;
  if (!out) return false;
  memset(d + out, 0, 8);
  b.p = d;
  b.pos = 0;
  b.end = out * 8 - 1 - __builtin_ctz(d[out - 1]);           // the last 1 bit closes the data
  trouble = nullptr;
  if (type == 7) { have_sps = sps(); return false; }
  if (type == 8) { have_pps = have_sps && pps(); return false; }
  return slice(type, ref);
}

bool H264::room(int w, int h) {
  if (mem && w == mbw && h == mbh) return true;
  free(mem);
  mbw = w, mbh = h, stride = w * 16 + 16, half = w * 8 + 16;
  size_t luma = stride * 17, c = half * 9;
  mem = (uint8_t *)calloc(luma + 2 * c + w * 12, 1);
  if (!mem) { trouble = "memory"; mbw = 0; return false; }
  Y = mem + 8, C[0] = mem + luma + 8, C[1] = C[0] + c;       // room to look at the pixel left of the picture
  top_n = mem + luma + 2 * c, top_mode = top_n + w * 8;
  return true;
}

// ---- parameter sets

void H264::lists(bool pic, bool eight) {
  for (int i = 0; i < (eight ? 8 : 6); i++) {
    int size = i < 6 ? 16 : 64;
    uint8_t *to = i < 6 ? (pic ? w4 : seq4)[i] : (pic ? w8 : seq8)[i - 6];
    const uint8_t *plain = i < 6 ? dflt4[i / 3] : dflt8[i - 6];
    if (!b.get(1)) {                                         // not sent: like the one before, or the standard list
      const uint8_t *from = i < 6 && i % 3 ? to - 16 : pic && seq_lists ? (i < 6 ? seq4[i] : seq8[i - 6]) : plain;
      memcpy(to, from, size);
      continue;
    }
    int last = 8, next = 8;
    for (int k = 0; k < size; k++) {
      if (next) {
        next = (last + b.se() + 256) & 255;
        if (!k && !next) { memcpy(to, plain, size); break; }
      }
      to[k] = last = next ? next : last;
    }
  }
}

void H264::scales() {
  for (int m = 0; m < 6; m++) {
    for (int k = 0; k < 16; k++) {
      int at = zig4[k], x = at & 3, y = at >> 2, n = norm4[m][(x & 1) + (y & 1) == 1 ? 2 : x & 1];
      for (int c = 0; c < 3; c++) ls4[c][m][at] = w4[c][k] * n;
    }
    for (int k = 0; k < 64; k++) {
      int at = zig8[k], x = at & 7, y = at >> 3, n;
      if (!(x & 3) && !(y & 3)) n = 0;
      else if (x & 1 && y & 1) n = 1;
      else if ((x & 3) == 2 && (y & 3) == 2) n = 2;
      else if ((!(x & 3) && y & 1) || (x & 1 && !(y & 3))) n = 3;
      else if ((!(x & 3) && (y & 3) == 2) || ((x & 3) == 2 && !(y & 3))) n = 4;
      else n = 5;
      ls8[m][at] = w8[0][k] * norm8[m][n];
    }
  }
}

bool H264::sps() {
  int profile = b.get(8);
  b.get(16);
  b.ue();
  memset(seq4, 16, sizeof seq4);
  memset(seq8, 16, sizeof seq8);
  seq_lists = false;
  if (profile == 100 || profile == 110 || profile == 122 || profile == 244 || profile == 44 || profile == 83 || profile == 86 || profile == 118 || profile == 128) {
    if (b.ue() != 1 || b.ue() || b.ue()) { trouble = "colour format"; return false; }
    b.get(1);
    if ((seq_lists = b.get(1))) lists(false, true);
  }
  frame_bits = b.ue() + 4;
  poc_type = b.ue();
  if (poc_type == 0) poc_bits = b.ue() + 4;
  else if (poc_type == 1) {
    poc_zero = b.get(1);
    b.se(), b.se();
    for (uint32_t n = b.ue(); n-- && b.more();) b.se();
  }
  b.ue();
  b.get(1);
  int w = b.ue() + 1, h = b.ue() + 1;
  frame_only = b.get(1);
  if (!frame_only) h *= 2, b.get(1);
  b.get(1);
  int cut[4] = {0, 0, 0, 0};
  if (b.get(1)) for (int i = 0; i < 4; i++) cut[i] = b.ue();
  full = false;
  if (b.get(1)) {                                            // of the extra information only the brightness range matters
    if (b.get(1) && b.get(8) == 255) b.get(16), b.get(16);
    if (b.get(1)) b.get(1);
    if (b.get(1)) b.get(3), full = b.get(1);
  }
  if (b.pos > b.end || w > 120 || h > 80) { trouble = "parameters"; return false; }
  if (!room(w, h)) return false;
  width = w * 16 - 2 * cut[1], height = h * 16 - 2 * (frame_only ? 1 : 2) * cut[3];
  return true;
}

bool H264::pps() {
  b.ue(), b.ue();
  cabac = b.get(1);
  bottom_poc = b.get(1);
  if (b.ue()) { trouble = "slice groups"; return false; }
  b.ue(), b.ue();
  b.get(3);
  qp0 = 26 + b.se();
  b.se();
  cqp[0] = cqp[1] = b.se();
  deblock = b.get(1);
  b.get(1);
  redundant = b.get(1);
  memcpy(w4, seq4, sizeof w4);
  memcpy(w8, seq8, sizeof w8);
  t8 = false;
  if (b.more()) {
    t8 = b.get(1);
    if (b.get(1)) lists(true, t8);
    cqp[1] = b.se();
  }
  scales();
  return true;
}

// ---- pictures

bool H264::slice(int type, int ref) {
  if (!have_pps) { trouble = "no parameters yet"; return false; }
  first = b.ue();
  int kind = b.ue() % 5;
  if (kind != 2) return false;                               // only I pictures
  if (cabac) { trouble = "CABAC"; return false; }
  b.ue();
  b.get(frame_bits);
  if (!frame_only && b.get(1)) { trouble = "fields"; return false; }
  if (type == 5) b.ue();
  if (poc_type == 0) {
    b.get(poc_bits);
    if (bottom_poc) b.se();
  } else if (poc_type == 1 && !poc_zero) {
    b.se();
    if (bottom_poc) b.se();
  }
  if (redundant) b.ue();
  if (ref) {
    if (type == 5) b.get(2);
    else if (b.get(1))
      for (uint32_t op; (op = b.ue()) && b.more();) {
        b.ue();
        if (op == 3) b.ue();
      }
  }
  qp = qp0 + b.se();
  if (deblock && b.ue() != 1) b.se(), b.se();
  if (first >= mbw * mbh || qp < 0 || qp > 51) { trouble = "damaged"; return false; }
  mbx = first % mbw, mby = first / mbw;
  while (mby < mbh) {
    if (!b.more()) return false;                             // the picture goes on in the next slice
    if (!macroblock() || b.pos > b.end) { trouble = trouble ? trouble : "damaged"; return false; }
    if (++mbx < mbw) continue;
    rows(who, mby * 16, Y + stride, C[0] + half, C[1] + half, stride, half);
    memcpy(Y - 8, Y - 8 + 16 * stride, stride);
    for (auto c : C) memcpy(c - 8, c - 8 + 8 * half, half);
    mbx = 0, mby++;
  }
  return true;
}

// reads one block of coefficients: out[scan[k * step]] = level; returns how many there were
int H264::residual(int nc, int most, const uint8_t *scan, int step, int32_t *out) {
  uint32_t e;                                                // 4 * coefficients + trailing ones
  if (nc >= 8) {
    e = b.get(6);
    e = e == 3 ? 0 : e + 4;
  } else {
    int k = nc < 2 ? 0 : nc < 4 ? 1 : 2;
    e = nc < 0 ? dc_tok[b.peek(8)] : tok_short[k][b.peek(8)];
    if (!e && nc >= 0) {
      static const uint16_t *const far[3] = {tok_long0, tok_long1, tok_long2};
      static const uint8_t bits[3] = {16, 14, 10};
      static const uint16_t size[3] = {1024, 256, 32};
      uint32_t v = b.peek(bits[k]);
      if (v < size[k]) e = far[k][v];
    }
    if (!e) return b.fail();
    b.pos += e & 31;
    e >>= 5;
  }
  int total = e >> 2, ones = e & 3;
  if (!total) return 0;
  if (total > most) return b.fail();
  int32_t level[16];
  int more = total > 10 && ones < 3;
  for (int i = 0; i < total; i++) {
    if (i < ones) { level[i] = 1 - 2 * (int)b.get(1); continue; }
    uint32_t v = b.peek(25);
    if (!v) return b.fail();
    int prefix = __builtin_clz(v) - 7;
    b.pos += prefix + 1;
    int code = (prefix < 15 ? prefix : 15) << more, extra = prefix == 14 && !more ? 4 : prefix >= 15 ? prefix - 3 : more;
    if (extra) code += b.get(extra);
    if (prefix >= 15 && !more) code += 15;
    if (prefix >= 16) code += (1 << (prefix - 3)) - 4096;
    if (i == ones && ones < 3) code += 2;
    int l = (code >> 1) + 1;                                 // size of the level
    level[i] = code & 1 ? -l : l;
    if (!more) more = 1;
    if (l > (3 << (more - 1)) && more < 6) more++;
  }
  int zeros = 0;
  if (total < most) {
    if (nc < 0) { e = dcz_fast[total - 1][b.peek(3)]; b.pos += e & 15; zeros = e >> 4; }
    else if (total == 1) {
      uint32_t v = b.peek(9);
      int z = v ? __builtin_clz(v) - 23 : 9;
      if (z > 8) return b.fail();
      if (!z) b.pos += 1;
      else if (z == 8) b.pos += 9, zeros = 15;
      else b.pos += z + 1, zeros = 2 * z - b.get(1);
    } else { e = tz_fast[total - 2][b.peek(6)]; b.pos += e & 15; zeros = e >> 4; }
  }
  int at = total + zeros - 1;
  if (at >= most) return b.fail();
  for (int i = 0;; ) {
    out[scan[at * step]] = level[i];
    if (++i == total) break;
    if (zeros) {
      int run;
      if (zeros <= 6) { e = run_fast[zeros - 1][b.peek(3)]; b.pos += e & 15; run = e >> 4; }
      else {
        uint32_t v = b.peek(11);
        if (v >> 8) run = 7 - (v >> 8), b.pos += 3;
        else {
          int z = v ? __builtin_clz(v) - 21 : 11;
          run = z + 4;
          b.pos += z + 1;
        }
      }
      if (run > zeros) return b.fail();
      zeros -= run;
      at -= run;
    }
    at--;
  }
  return total;
}

void H264::add4(uint8_t *d, int s, int32_t *c) {
  for (int i = 0; i < 4; i++) {
    int32_t *r = c + i * 4, e = r[0] + r[2], f = r[0] - r[2], g = (r[1] >> 1) - r[3], h = r[1] + (r[3] >> 1);
    r[0] = e + h, r[1] = f + g, r[2] = f - g, r[3] = e - h;
  }
  for (int i = 0; i < 4; i++) {
    int32_t e = c[i] + c[8 + i] + 32, f = c[i] - c[8 + i] + 32, g = (c[4 + i] >> 1) - c[12 + i], h = c[4 + i] + (c[12 + i] >> 1);
    d[i] = clip(d[i] + ((e + h) >> 6));
    d[i + s] = clip(d[i + s] + ((f + g) >> 6));
    d[i + 2 * s] = clip(d[i + 2 * s] + ((f - g) >> 6));
    d[i + 3 * s] = clip(d[i + 3 * s] + ((e - h) >> 6));
  }
  memset(c, 0, 16 * sizeof *c);
}

static void line8(int32_t *c, int s) {
  int32_t a0 = c[0] + c[4 * s], a2 = c[0] - c[4 * s], a4 = (c[2 * s] >> 1) - c[6 * s], a6 = c[2 * s] + (c[6 * s] >> 1);
  int32_t b0 = a0 + a6, b2 = a2 + a4, b4 = a2 - a4, b6 = a0 - a6;
  int32_t a1 = -c[3 * s] + c[5 * s] - c[7 * s] - (c[7 * s] >> 1), a3 = c[s] + c[7 * s] - c[3 * s] - (c[3 * s] >> 1);
  int32_t a5 = -c[s] + c[7 * s] + c[5 * s] + (c[5 * s] >> 1), a7 = c[3 * s] + c[5 * s] + c[s] + (c[s] >> 1);
  int32_t b1 = a1 + (a7 >> 2), b7 = a7 - (a1 >> 2), b3 = a3 + (a5 >> 2), b5 = (a3 >> 2) - a5;
  c[0] = b0 + b7, c[7 * s] = b0 - b7, c[s] = b2 + b5, c[6 * s] = b2 - b5;
  c[2 * s] = b4 + b3, c[5 * s] = b4 - b3, c[3 * s] = b6 + b1, c[4 * s] = b6 - b1;
}

void H264::add8(uint8_t *d, int32_t *c) {
  for (int i = 0; i < 8; i++) line8(c + i * 8, 1);
  for (int i = 0; i < 8; i++) line8(c + i, 8);
  for (int y = 0; y < 8; y++, d += stride)
    for (int x = 0; x < 8; x++) d[x] = clip(d[x] + ((c[y * 8 + x] + 32) >> 6));
  memset(c, 0, 64 * sizeof *c);
}

// ---- prediction from the neighbours

void H264::intra4(int blk, int mode) {
  int x = blk_x[blk], y = blk_y[blk], s = stride;
  uint8_t *d = Y + s + mbx * 16 + x * 4 + y * 4 * s;
  const uint8_t *up = d - s;
  bool l = x || L, t = y || T;
  int e[13], *p = e + 4;                                     // p[-4..-1]: left from below, p[0]: corner, p[1..8]: above
  if (t) {
    bool r = y ? !(x == 3 || (x == 1 && y & 1)) : x == 3 ? TR : true;
    for (int i = 0; i < 4; i++) p[1 + i] = up[i], p[5 + i] = r ? up[4 + i] : up[3];
  }
  if (l) for (int i = 0; i < 4; i++) p[-1 - i] = d[i * s - 1];
  if (mode > 3 && mode < 7) p[0] = up[-1];
#define F(i) ((p[(i) - 1] + 2 * p[i] + p[(i) + 1] + 2) >> 2)
#define G(i) ((p[i] + p[(i) + 1] + 1) >> 1)
#define AT(x, y) d[(x) + (y) * s]
  switch (mode) {
    case 0: for (int i = 0; i < 4; i++) memcpy(d + i * s, up, 4); break;
    case 1: for (int i = 0; i < 4; i++) memset(d + i * s, d[i * s - 1], 4); break;
    case 2: {
      int v = 128;
      if (l && t) v = (p[1] + p[2] + p[3] + p[4] + p[-1] + p[-2] + p[-3] + p[-4] + 4) >> 3;
      else if (l) v = (p[-1] + p[-2] + p[-3] + p[-4] + 2) >> 2;
      else if (t) v = (p[1] + p[2] + p[3] + p[4] + 2) >> 2;
      for (int i = 0; i < 4; i++) memset(d + i * s, v, 4);
      break;
    }
    case 3:                                                  // down left
      for (int i = 0; i < 7; i++) {
        int v = i < 6 ? F(i + 2) : (p[7] + 3 * p[8] + 2) >> 2;
        for (int j = i < 4 ? 0 : i - 3; j <= (i < 4 ? i : 3); j++) AT(i - j, j) = v;
      }
      break;
    case 4:                                                  // down right
      for (int i = -3; i < 4; i++) {
        int v = F(i);
        for (int j = i < 0 ? -i : 0; j < 4 && i + j < 4; j++) AT(i + j, j) = v;
      }
      break;
    case 5:                                                  // vertical right
      AT(0, 0) = AT(1, 2) = G(0), AT(1, 0) = AT(2, 2) = G(1), AT(2, 0) = AT(3, 2) = G(2), AT(3, 0) = G(3);
      AT(0, 1) = AT(1, 3) = F(0), AT(1, 1) = AT(2, 3) = F(1), AT(2, 1) = AT(3, 3) = F(2), AT(3, 1) = F(3);
      AT(0, 2) = F(-1), AT(0, 3) = F(-2);
      break;
    case 6:                                                  // horizontal down
      AT(0, 0) = AT(2, 1) = G(-1), AT(1, 0) = AT(3, 1) = F(0), AT(2, 0) = F(1), AT(3, 0) = F(2);
      AT(0, 1) = AT(2, 2) = G(-2), AT(1, 1) = AT(3, 2) = F(-1), AT(0, 2) = AT(2, 3) = G(-3), AT(1, 2) = AT(3, 3) = F(-2);
      AT(0, 3) = G(-4), AT(1, 3) = F(-3);
      break;
    case 7:                                                  // vertical left
      AT(0, 0) = G(1), AT(1, 0) = AT(0, 2) = G(2), AT(2, 0) = AT(1, 2) = G(3), AT(3, 0) = AT(2, 2) = G(4), AT(3, 2) = G(5);
      AT(0, 1) = F(2), AT(1, 1) = AT(0, 3) = F(3), AT(2, 1) = AT(1, 3) = F(4), AT(3, 1) = AT(2, 3) = F(5), AT(3, 3) = F(6);
      break;
    default:                                                 // horizontal up
      AT(0, 0) = G(-2), AT(1, 0) = F(-2), AT(2, 0) = AT(0, 1) = G(-3), AT(3, 0) = AT(1, 1) = F(-3);
      AT(2, 1) = AT(0, 2) = G(-4), AT(3, 1) = AT(1, 2) = (p[-3] + 3 * p[-4] + 2) >> 2;
      AT(2, 2) = AT(3, 2) = AT(0, 3) = AT(1, 3) = AT(2, 3) = AT(3, 3) = p[-4];
  }
}

void H264::intra8(int blk, int mode) {
  int x = blk & 1, y = blk >> 1, s = stride;
  uint8_t *d = Y + s + mbx * 16 + x * 8 + y * 8 * s;
  const uint8_t *up = d - s;
  bool l = x || L, t = y || T, r = blk == 0 ? T : blk == 1 ? TR : blk == 2, c = x ? t : y ? L : TL;
  int raw[25], e[25], *q = raw + 8, *p = e + 8;              // p[-8..-1]: left from below, p[0]: corner, p[1..16]: above
  if (t) for (int i = 0; i < 8; i++) q[1 + i] = up[i], q[9 + i] = r ? up[8 + i] : up[7];
  if (l) for (int i = 0; i < 8; i++) q[-1 - i] = d[i * s - 1];
  if (c) q[0] = up[-1];
  if (t) {                                                   // the neighbours are smoothed first
    p[1] = ((c ? q[0] : q[1]) + 2 * q[1] + q[2] + 2) >> 2;
    for (int i = 2; i < 16; i++) p[i] = (q[i - 1] + 2 * q[i] + q[i + 1] + 2) >> 2;
    p[16] = (q[15] + 3 * q[16] + 2) >> 2;
  }
  if (c) p[0] = l && t ? (q[-1] + 2 * q[0] + q[1] + 2) >> 2 : t ? (3 * q[0] + q[1] + 2) >> 2 : l ? (3 * q[0] + q[-1] + 2) >> 2 : q[0];
  if (l) {
    p[-1] = ((c ? q[0] : q[-1]) + 2 * q[-1] + q[-2] + 2) >> 2;
    for (int i = 2; i < 8; i++) p[-i] = (q[1 - i] + 2 * q[-i] + q[-1 - i] + 2) >> 2;
    p[-8] = (q[-7] + 3 * q[-8] + 2) >> 2;
  }
  int v = 0;
  for (int j = 0; j < 8; j++)
    for (int i = 0; i < 8; i++) {
      int z;
      switch (mode) {
        case 0: v = p[1 + i]; break;
        case 1: v = p[-1 - j]; break;
        case 2:
          if (!i && !j) {
            int a = 0;
            for (int k = 1; k < 9; k++) a += (t ? p[k] : 0) + (l ? p[-k] : 0);
            v = l && t ? (a + 8) >> 4 : l || t ? (a + 4) >> 3 : 128;
          }
          break;
        case 3: z = i + j; v = z == 14 ? (p[15] + 3 * p[16] + 2) >> 2 : F(z + 2); break;
        case 4: v = F(i - j); break;
        case 5: z = 2 * i - j; v = z >= 0 ? (z & 1 ? F(i - (j >> 1)) : G(i - (j >> 1))) : z == -1 ? F(0) : F(2 * i - j + 1); break;
        case 6: z = 2 * j - i; v = z >= 0 ? (z & 1 ? F(-(j - (i >> 1))) : G(-1 - (j - (i >> 1)))) : z == -1 ? F(0) : F(i - 2 * j - 1); break;
        case 7: z = i + (j >> 1); v = j & 1 ? F(z + 2) : G(z + 1); break;
        default: z = i + 2 * j; v = z > 13 ? p[-8] : z == 13 ? (p[-7] + 3 * p[-8] + 2) >> 2 : z & 1 ? F(-2 - (z >> 1)) : G(-2 - (z >> 1));
      }
      d[i + j * s] = v;
    }
}
#undef F
#undef G
#undef AT

static void plane(uint8_t *d, int s, int n, int a, int h, int v) {
  int k = n / 2 - 1;
  for (int y = 0; y < n; y++, d += s)
    for (int x = 0, e = a - k * h + (y - k) * v + 16; x < n; x++, e += h) d[x] = clip(e >> 5);
}

void H264::intra16(int mode) {
  int s = stride;
  uint8_t *d = Y + s + mbx * 16, *up = d - s;
  if (mode == 0) for (int y = 0; y < 16; y++) memcpy(d + y * s, up, 16);
  else if (mode == 1) for (int y = 0; y < 16; y++) memset(d + y * s, d[y * s - 1], 16);
  else if (mode == 2) {
    int a = 0;
    for (int i = 0; i < 16; i++) a += (T ? up[i] : 0) + (L ? d[i * s - 1] : 0);
    a = T && L ? (a + 16) >> 5 : T || L ? (a + 8) >> 4 : 128;
    for (int y = 0; y < 16; y++) memset(d + y * s, a, 16);
  } else {
    int h = 0, v = 0;
    for (int i = 1; i <= 8; i++) h += i * (up[7 + i] - up[7 - i]), v += i * (d[(7 + i) * s - 1] - d[(7 - i) * s - 1]);
    plane(d, s, 16, 16 * (d[15 * s - 1] + up[15]), (5 * h + 32) >> 6, (5 * v + 32) >> 6);
  }
}

void H264::chroma(uint8_t *c, int mode) {
  int s = half;
  uint8_t *d = c + s + mbx * 8, *up = d - s;
  if (mode == 0) {
    for (int k = 0; k < 4; k++) {
      int x = (k & 1) * 4, y = (k >> 1) * 4, t = 0, l = 0, v;
      for (int i = 0; i < 4; i++) t += T ? up[x + i] : 0, l += L ? d[(y + i) * s - 1] : 0;
      bool ut = T, ul = L;
      if (k == 1 && T) ul = false;                           // these two prefer one side
      if (k == 2 && L) ut = false;
      v = ut && ul ? (t + l + 4) >> 3 : ut ? (t + 2) >> 2 : ul ? (l + 2) >> 2 : 128;
      for (int i = 0; i < 4; i++) memset(d + x + (y + i) * s, v, 4);
    }
  } else if (mode == 1) for (int y = 0; y < 8; y++) memset(d + y * s, d[y * s - 1], 8);
  else if (mode == 2) for (int y = 0; y < 8; y++) memcpy(d + y * s, up, 8);
  else {
    int h = 0, v = 0;
    for (int i = 1; i <= 4; i++) h += i * (up[3 + i] - up[3 - i]), v += i * (d[(3 + i) * s - 1] - d[(3 - i) * s - 1]);
    plane(d, s, 8, 16 * (d[7 * s - 1] + up[7]), (34 * h + 32) >> 6, (34 * v + 32) >> 6);
  }
}

// ---- one macroblock

bool H264::macroblock() {
  int at = mby * mbw + mbx;
  L = mbx && at > first, T = at - mbw >= first, TR = mbx < mbw - 1 && at - mbw + 1 >= first, TL = mbx && at - mbw > first;
  uint8_t *tn = top_n + mbx * 8, *tm = top_mode + mbx * 4;   // counts above and to the left: 4 luma, 2 Cb, 2 Cr
  uint8_t *y0 = Y + stride + mbx * 16, n4[16], mode4[16];
  uint32_t type = b.ue();
  if (type > 25) return false;
  if (type) memset(left_mode, 2, 4), memset(tm, 2, 4);       // counts as average prediction for the neighbours
  if (type == 25) {                                          // plain samples
    b.pos = (b.pos + 7) & ~7u;
    if (b.pos + 384 * 8 > b.end) return false;
    const uint8_t *q = b.p + (b.pos >> 3);
    for (int y = 0; y < 16; y++, q += 16) memcpy(y0 + y * stride, q, 16);
    for (auto c : C) for (int y = 0; y < 8; y++, q += 8) memcpy(c + half + mbx * 8 + y * half, q, 8);
    b.pos += 384 * 8;
    memset(left_n, 16, 8), memset(tn, 16, 8);
    return true;
  }
  bool big = type, eight = false;                            // one prediction for all 16x16
  int cbp = 0, mode16 = (type - 1) & 3;
  if (big) {
    cbp = (type > 12 ? 15 : 0) | ((type - 1) >> 2) % 3 << 4;
    if ((mode16 == 0 && !T) || (mode16 == 1 && !L) || (mode16 == 3 && !(T && L && TL))) return false;
  } else {
    if (t8) eight = b.get(1);
    for (int k = 0; k < 16; k += eight ? 4 : 1) {
      int x = blk_x[k], y = blk_y[k], m = 2;
      bool l = x || L, t = y || T, c = x && y ? true : x ? T : y ? L : TL;
      if (l && t) {
        int p = x ? mode4[y * 4 + x - 1] : left_mode[y], q = y ? mode4[y * 4 - 4 + x] : tm[x];
        m = p < q ? p : q;
      }
      if (!b.get(1)) {
        int r = b.get(3);
        m = r < m ? r : r + 1;
      }
      if (((m == 0 || m == 3 || m == 7) && !t) || ((m == 1 || m == 8) && !l) || (m > 3 && m < 7 && !(l && t && c))) return false;
      mode4[y * 4 + x] = m;
      if (eight) mode4[y * 4 + x + 1] = mode4[y * 4 + x + 4] = mode4[y * 4 + x + 5] = m;
    }
    for (int i = 0; i < 4; i++) left_mode[i] = mode4[i * 4 + 3], tm[i] = mode4[12 + i];
  }
  uint32_t colour = b.ue();
  if (colour > 3 || (colour == 1 && !L) || (colour == 2 && !T) || (colour == 3 && !(L && T && TL))) return false;
  if (!big) {
    uint32_t v = b.ue();
    if (v > 47) return false;
    cbp = cbp_intra[v];
  }
  if (cbp || big) {
    int d = b.se();
    if (d < -26 || d > 25) return false;
    qp = (qp + d + 52) % 52;
  }
  // how many coefficients the neighbours have decides which code table is used
  auto near = [&](const uint8_t *n, int wide, int x, int y, const uint8_t *left, const uint8_t *top) {
    bool l = x || L, t = y || T;
    int p = l ? (x ? n[y * wide + x - 1] : left[y]) : 0, q = t ? (y ? n[(y - 1) * wide + x] : top[x]) : 0;
    return l && t ? (p + q + 1) >> 1 : p + q;
  };
  int32_t c[64], dc[16];
  memset(c, 0, sizeof c);
  memset(n4, 0, sizeof n4);
  int e = qp / 6;
  const uint16_t *w = ls4[0][qp % 6], *w64 = ls8[qp % 6];
  auto scale4 = [&](const uint16_t *w, int e) {
    if (e >= 4) for (int i = 0; i < 16; i++) c[i] = c[i] * w[i] * (1 << (e - 4));
    else for (int i = 0; i < 16; i++) c[i] = (c[i] * w[i] + (8 >> e)) >> (4 - e);
  };
  if (big) {
    intra16(mode16);
    memset(dc, 0, sizeof dc);
    residual(near(n4, 4, 0, 0, left_n, tn), 16, zig4, 1, dc);
    for (int i = 0; i < 4; i++) {
      int32_t *r = dc + i * 4, p = r[0] + r[1], q = r[0] - r[1], u = r[2] + r[3], v = r[2] - r[3];
      r[0] = p + u, r[1] = p - u, r[2] = q - v, r[3] = q + v;
    }
    for (int i = 0; i < 4; i++) {
      int32_t p = dc[i] + dc[4 + i], q = dc[i] - dc[4 + i], u = dc[8 + i] + dc[12 + i], v = dc[8 + i] - dc[12 + i], f = w[0];
      int32_t r[4] = {p + u, p - u, q - v, q + v};
      for (int j = 0; j < 4; j++) dc[4 * j + i] = e >= 6 ? r[j] * f * (1 << (e - 6)) : (r[j] * f + (32 >> e)) >> (6 - e);
    }
  }
  for (int k = 0; k < 16; k++) {
    int x = blk_x[k], y = blk_y[k];
    bool coded = cbp >> (k >> 2) & 1;
    if (eight) {
      if (!(k & 3)) intra8(k >> 2, mode4[y * 4 + x]);
      if (coded) n4[y * 4 + x] = residual(near(n4, 4, x, y, left_n, tn), 16, zig8 + (k & 3), 4, c);
      if (!coded || (k & 3) != 3) continue;
      if (e >= 6) for (int i = 0; i < 64; i++) c[i] = c[i] * w64[i] * (1 << (e - 6));
      else for (int i = 0; i < 64; i++) c[i] = (c[i] * w64[i] + (32 >> e)) >> (6 - e);
      add8(y0 + (x - 1) * 4 + (y - 1) * 4 * stride, c);
      continue;
    }
    if (!big) intra4(k, mode4[y * 4 + x]);
    int n = 0;
    if (coded) n = n4[y * 4 + x] = residual(near(n4, 4, x, y, left_n, tn), big ? 15 : 16, zig4 + big, 1, c);
    if (n) scale4(w, e);
    if (big) c[0] = dc[y * 4 + x], n |= c[0];
    if (n) add4(y0 + x * 4 + y * 4 * stride, stride, c);
  }
  for (int i = 0; i < 4; i++) left_n[i] = n4[i * 4 + 3], tn[i] = n4[12 + i];

  static const uint8_t plain[4] = {0, 1, 2, 3};
  int32_t d[2][4] = {{0, 0, 0, 0}, {0, 0, 0, 0}};
  if (cbp >> 4) for (auto &q : d) residual(-1, 4, plain, 1, q);
  for (int k = 0; k < 2; k++) {
    chroma(C[k], colour);
    int q = qp + cqp[k];
    q = chroma_qp[q < 0 ? 0 : q > 51 ? 51 : q];
    e = q / 6, w = ls4[1 + k][q % 6];
    int32_t *v = d[k], p0 = v[0] + v[1], p1 = v[0] - v[1], p2 = v[2] + v[3], p3 = v[2] - v[3];
    int32_t r[4] = {p0 + p2, p1 + p3, p0 - p2, p1 - p3};
    uint8_t n2[4] = {0, 0, 0, 0}, *lc = left_n + 4 + 2 * k, *tc = tn + 4 + 2 * k;
    for (int i = 0; i < 4; i++) {
      int x = i & 1, y = i >> 1, n = 0;
      if (cbp >> 4 == 2) n = n2[i] = residual(near(n2, 2, x, y, lc, tc), 15, zig4 + 1, 1, c);
      if (n) scale4(w, e);
      c[0] = r[i] * w[0] * (1 << e) >> 5;
      if (n || c[0]) add4(C[k] + half + mbx * 8 + x * 4 + y * 4 * half, half, c);
    }
    lc[0] = n2[1], lc[1] = n2[3], tc[0] = n2[2], tc[1] = n2[3];
  }
  return true;
}
