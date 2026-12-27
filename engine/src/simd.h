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

static inline Vec4 all4(double x) { return Vec4{} + x; }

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

// y += matrix x, the matrix by columns `stride` apart. Most of the engine's time is spent here.
static inline void add_product(double *__restrict y, const double *__restrict matrix, int rows,
                               int stride, const double *x, int columns) {
  int c = 0;
  for (; c + 4 <= columns; c += 4, matrix += 4 * (std::size_t)stride) {
    const double *m1 = matrix + stride, *m2 = m1 + stride, *m3 = m2 + stride;
    const double x0 = x[c], x1 = x[c + 1], x2 = x[c + 2], x3 = x[c + 3];
    for (int r = 0; r < rows; r += 4)
      store4(y + r, load4(y + r) + load4(matrix + r) * x0 + load4(m1 + r) * x1 +
                        load4(m2 + r) * x2 + load4(m3 + r) * x3);
  }
  for (; c < columns; c++, matrix += stride)
    for (int r = 0; r < rows; r += 4)
      store4(y + r, load4(y + r) + load4(matrix + r) * x[c]);
}

}  // namespace solum
