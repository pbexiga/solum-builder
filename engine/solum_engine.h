/* solum-engine: a drawn circuit played in real time. Volts in, volts out, a block at a time.
 * A plain C interface: no Python, browser or plugin types, no threads, no files.
 * The element list is described in README.md. */
#ifndef SOLUM_ENGINE_H
#define SOLUM_ENGINE_H

#if defined(__GNUC__)
#define SOLUM_ENGINE_API __attribute__((visibility("default")))
#else
#define SOLUM_ENGINE_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

#define SOLUM_ENGINE_WARP_TAPS 32

typedef struct solum_engine solum_engine;
typedef struct solum_engine_warp solum_engine_warp;

typedef struct {
  long long samples;   /* solved, at the engine's own (oversampled) rate */
  long long steps;     /* solver steps over all of them */
  long long finer;     /* hard samples taken in finer steps */
  long long retried;   /* samples that ran out of steps and were solved again in stages */
  long long unsolved;  /* samples that couldn't be solved: the circuit stood still for them */
  long long resets;    /* times a run failed and went back to rest */
  long long mutes;     /* times the output was muted for either of those two */
} solum_engine_counts;

/* The build this is ("x86-64", "x86-64-v3", "arm64"...), the fastest build this processor can
 * run, and the checksum of the source it was built from. */
SOLUM_ENGINE_API const char *solum_engine_build(void);
SOLUM_ENGINE_API const char *solum_engine_best_build(void);
SOLUM_ENGINE_API const char *solum_engine_source(void);

/* `elements`: the element list. `probes`: node names, space separated, one output each.
 * `knobs`: names of the resistors that will change, space separated.
 * `rate`: the caller's samples a second. `oversampling`: 1, 2, or 0 for the engine's choice
 * (2 below 88.2 kHz). Never null, unless there is no memory: ask solum_engine_error. */
SOLUM_ENGINE_API solum_engine *solum_engine_create(const char *elements, const char *probes,
                                                   const char *knobs, double rate,
                                                   int oversampling);
SOLUM_ENGINE_API const char *solum_engine_error(const solum_engine *); /* "" when it can play */
SOLUM_ENGINE_API void solum_engine_destroy(solum_engine *);

/* Size of the circuit: capacitors and inductors, nonlinear ports. */
SOLUM_ENGINE_API void solum_engine_size(const solum_engine *, int *states, int *ports);
/* Samples the oversampling delays the output by, at the caller's rate. */
SOLUM_ENGINE_API int solum_engine_latency(const solum_engine *);

/* Go to the operating point: the circuit powered, with no signal. Call it before the first
 * block. 0 when it was found. Not for the audio thread. */
SOLUM_ENGINE_API int solum_engine_rest(solum_engine *);
/* Every knob resistor's ohms, in the order of `knobs`; heard from the next block. 0 when taken. */
SOLUM_ENGINE_API int solum_engine_set_knobs(solum_engine *, const double *ohms);
/* `in`: n samples, in volts. `out`: n x probes, a sample's probes side by side. */
SOLUM_ENGINE_API void solum_engine_process(solum_engine *, const double *in, double *out, int n);
SOLUM_ENGINE_API void solum_engine_read_counts(const solum_engine *, solum_engine_counts *);
/* 1 while the output is muted: the circuit couldn't be solved for a millisecond or more, or it
 * failed and went back to rest. It opens by itself a quarter of a second after the last trouble,
 * or at solum_engine_rest. Loudness never sets it off: it isn't a limiter. */
SOLUM_ENGINE_API int solum_engine_muted(const solum_engine *);
/* What a small signal hears from the input to a probe, at the present point, the delay of the
 * oversampling left out. Not for the audio thread. 0 when `probe` exists. */
SOLUM_ENGINE_API int solum_engine_transfer(const solum_engine *, int probe, double hertz,
                                           double *re, double *im);

/* The warp filter makes up for what a finite rate does to the treble (up to 7 dB at 20 kHz).
 * Designing it takes milliseconds: do it off the audio thread, when the knobs have moved, and
 * hand the taps over with set_warp, which fades to them over the next block. */
SOLUM_ENGINE_API solum_engine_warp *solum_engine_warp_create(const char *elements,
                                                             const char *probes, const char *knobs,
                                                             double rate, int oversampling);
SOLUM_ENGINE_API const char *solum_engine_warp_error(const solum_engine_warp *);
SOLUM_ENGINE_API void solum_engine_warp_destroy(solum_engine_warp *);
/* `ohms`: as set_knobs. `taps`: probes x SOLUM_ENGINE_WARP_TAPS. 0 when designed. */
SOLUM_ENGINE_API int solum_engine_warp_design(solum_engine_warp *, const double *ohms,
                                              double *taps);
SOLUM_ENGINE_API void solum_engine_set_warp(solum_engine *, const double *taps);

#ifdef __cplusplus
}
#endif
#endif
