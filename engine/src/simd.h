// Four doubles at a time, with the compiler's own vectors: AVX2, SSE2, NEON or WebAssembly
// from one source. Arrays given to these are padded to a multiple of four.
#pragma once
#include <cstddef>
#include <cstring>
#include <new>
#include <vector>

namespace solum {

typedef double Vec4 __attribute__((vector_size(32)));
typedef long long Int4 __attribute__((vector_size(32)));
typedef unsigned long long Uint4 __attribute__((vector_size(32)));

// Memory that starts on a cache line, so that no four doubles straddle two of them: a plain
// vector's start halfway through four, and half of its loads then cost twice.
template <class T>
struct OnALine {
  using value_type = T;
  static constexpr std::align_val_t kLine{64};
  OnALine() = default;
  template <class U>
  OnALine(const OnALine<U> &) {}
  T *allocate(std::size_t n) { return static_cast<T *>(::operator new(n * sizeof(T), kLine)); }
  void deallocate(T *p, std::size_t) { ::operator delete(p, kLine); }
  bool operator==(const OnALine &) const { return true; }
};
using Doubles = std::vector<double, OnALine<double>>;

constexpr int padded(int n) { return (n + 3) & ~3; }

static inline Vec4 load4(const double *p) {
  Vec4 x;
  std::memcpy(&x, p, sizeof x);
  return x;
}

static inline void store4(double *p, Vec4 x) { std::memcpy(p, &x, sizeof x); }

static inline Vec4 all4(double x) { return Vec4{x, x, x, x}; }
static inline Vec4 abs4(Vec4 x) { return (Vec4)((Int4)x & 0x7fffffffffffffffLL); }
static inline Vec4 max4(Vec4 x, Vec4 y) { return x > y ? x : y; }
static inline double largest(Vec4 x) {
  const double a = x[0] > x[1] ? x[0] : x[1], b = x[2] > x[3] ? x[2] : x[3];
  return a > b ? a : b;
}

// Adding this puts a whole number in a double's low bits.
constexpr double kWholeInLowBits = 6755399441055744.0;

// e^x for x within +-700: 2^k times a degree-10 series, to about 1e-13.
static inline Vec4 exp4(Vec4 x) {
  const Vec4 shifted = x * 1.4426950408889634 + kWholeInLowBits, k = shifted - kWholeInLowBits;
  const Vec4 r = x - k * 0.693145751953125 - k * 1.42860682030941723212e-6;
  const Vec4 r2 = r * r, r4 = r2 * r2;  // terms in pairs: a third of the wait of one long chain
  const Vec4 series =
      (1. + r) + r2 * (.5 + r * (1. / 6)) +
      r4 * ((1. / 24 + r * (1. / 120)) + r2 * (1. / 720 + r * (1. / 5040))) +
      r4 * r4 * ((1. / 40320 + r * (1. / 362880)) + r2 * (1. / 3628800));
  const Int4 exponent = ((Int4)shifted + 1023) << 52;
  return series * (Vec4)exponent;
}

// ln x for x above 0 and not denormal, to about 1e-9.
static inline Vec4 log4(Vec4 x) {
  const Uint4 bits = (Uint4)x;
  // the exponent that leaves the mantissa in 0.707..1.414
  const Uint4 k = (bits - 0x3fe6a09e667f3bcdULL + (1024ULL << 52)) >> 52;
  const Vec4 m = (Vec4)(bits - ((k - 1024) << 52));
  const Vec4 f = (m - 1.) / (m + 1.), z = f * f, z2 = z * z;
  const Vec4 e = (Vec4)(k + (Uint4)all4(kWholeInLowBits)) - (kWholeInLowBits + 1024.);
  const Vec4 series = (1. + z * (1. / 3)) + z2 * (.2 + z * (1. / 7)) +
                      z2 * z2 * ((1. / 9 + z * (1. / 11)) + z2 * (1. / 13));
  return 2. * f * series + e * 0.6931471805599453;
}

// As many doubles as the processor takes at once, for the loops that matter most: a Vec4 that has
// to be split the compiler keeps in memory, and not in registers. Pairs are never split.
#if defined(__AVX__)
typedef Vec4 Wide;
typedef Int4 WideInt;
#else
typedef double Wide __attribute__((vector_size(16)));
typedef long long WideInt __attribute__((vector_size(16)));
#endif
constexpr int kWide = sizeof(Wide) / sizeof(double);
#if defined(__aarch64__)
constexpr int kTallest = 16;  // Wides of sums kept in registers: half of what there are
#else
constexpr int kTallest = 8;
#endif

static inline Wide load_wide(const double *p) {
  Wide x;
  std::memcpy(&x, p, sizeof x);
  return x;
}
static inline void store_wide(double *p, Wide x) { std::memcpy(p, &x, sizeof x); }
static inline Wide wide(double x) { return x - Wide{}; }  // x in each
static inline Wide abs_wide(Wide x) { return (Wide)((WideInt)x & 0x7fffffffffffffffLL); }
static inline Wide max_wide(Wide x, Wide y) { return x > y ? x : y; }
// Each pair's even one twice, or its odd one; and two Wides' even ones, or their odd ones.
#if defined(__AVX__)
static inline Wide evens(Wide x) { return __builtin_shufflevector(x, x, 0, 0, 2, 2); }
static inline Wide odds(Wide x) { return __builtin_shufflevector(x, x, 1, 1, 3, 3); }
static inline Wide evens_of(Wide x, Wide y) { return __builtin_shufflevector(x, y, 0, 2, 4, 6); }
static inline Wide odds_of(Wide x, Wide y) { return __builtin_shufflevector(x, y, 1, 3, 5, 7); }
static inline double largest_of(Wide x) { return largest(x); }
// A bit for every one that is above.
static inline unsigned above(Wide x, double y) {
  const WideInt bits = {1, 2, 4, 8}, over = (x > y) & bits;
  return (unsigned)((over[0] + over[1]) + (over[2] + over[3]));
}
#else
static inline Wide evens(Wide x) { return __builtin_shufflevector(x, x, 0, 0); }
static inline Wide odds(Wide x) { return __builtin_shufflevector(x, x, 1, 1); }
static inline Wide evens_of(Wide x, Wide y) { return __builtin_shufflevector(x, y, 0, 2); }
static inline Wide odds_of(Wide x, Wide y) { return __builtin_shufflevector(x, y, 1, 3); }
static inline double largest_of(Wide x) { return x[0] > x[1] ? x[0] : x[1]; }
static inline unsigned above(Wide x, double y) { return (x[0] > y) | (x[1] > y) << 1; }
#endif

// `Tall` Wides of rows of y += matrix x: y stays in registers from the first column to the last.
template <int Tall>
static inline void add_product_tile(double *__restrict y, const double *__restrict matrix,
                                    int stride, const double *__restrict x, int columns) {
  Wide sum[Tall];
  for (int q = 0; q < Tall; q++) sum[q] = load_wide(y + kWide * q);
  for (int c = 0; c < columns; c++, matrix += stride)
    for (int q = 0; q < Tall; q++) sum[q] += load_wide(matrix + kWide * q) * x[c];
  for (int q = 0; q < Tall; q++) store_wide(y + kWide * q, sum[q]);
}

// y += matrix x, the matrix by columns `stride` apart. Most of the engine's time is spent here.
template <int Tall = kTallest>
static inline void add_product(double *__restrict y, const double *__restrict matrix, int rows,
                               int stride, const double *__restrict x, int columns) {
  constexpr int kRows = Tall * kWide;
  int r = 0;
  for (; r + kRows <= rows; r += kRows)
    add_product_tile<Tall>(y + r, matrix + r, stride, x, columns);
  if constexpr (kRows > 4)
    if (r < rows) add_product<Tall / 2>(y + r, matrix + r, rows - r, stride, x, columns);
}

// matrix += left right^T for `Many` pairs of vectors, `room` apart.
template <int Many, int Tall>
static inline void add_outer_tile(double *__restrict matrix, int stride, int columns,
                                  const double *__restrict left, const double *__restrict right,
                                  int room) {
  Wide u[Many][Tall];
  for (int k = 0; k < Many; k++)
    for (int q = 0; q < Tall; q++) u[k][q] = load_wide(left + k * room + kWide * q);
  for (int c = 0; c < columns; c++, matrix += stride) {
    Wide at[Tall];
    for (int q = 0; q < Tall; q++) at[q] = load_wide(matrix + kWide * q);
    for (int k = 0; k < Many; k++)
      for (int q = 0; q < Tall; q++) at[q] += u[k][q] * right[k * room + c];
    for (int q = 0; q < Tall; q++) store_wide(matrix + kWide * q, at[q]);
  }
}
template <int Many>
static inline void add_outer(double *matrix, int rows, int stride, int columns, const double *left,
                             const double *right, int room) {
  constexpr int kTall = 2, kRows = kTall * kWide;
  int r = 0;
  for (; r + kRows <= rows; r += kRows)
    add_outer_tile<Many, kTall>(matrix + r, stride, columns, left + r, right, room);
  if (r < rows) add_outer_tile<Many, 4 / kWide>(matrix + r, stride, columns, left + r, right, room);
}

}  // namespace solum
