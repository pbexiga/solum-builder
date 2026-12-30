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

/* The version, as solum_engine_version gives it. The first number goes up when an application or an
 * element list made for the one before would no longer do; the second when something is added, or
 * a circuit plays differently. So a library does for whatever was made with the same first number
 * and the same second or an earlier one. */
#define SOLUM_ENGINE_MAJOR 1
#define SOLUM_ENGINE_MINOR 2

#define SOLUM_ENGINE_WARP_TAPS 32

/* For `oversampling` (since 1.1): light mode, about 0.6 times the cost and with no delay, for
 * slower computers and long chains. No oversampling at any rate, hard samples taken in half as many
 * parts, and below 88.2 kHz the treble put right up to 12 kHz only. Loud high notes get more
 * false tones than in normal mode. Give the warp filter's designer the same value. */
#define SOLUM_ENGINE_LIGHT (-1)

/* For `oversampling` (since 1.2): as 0, with filters that delay the sound by about a tenth as much:
 * 0.06 ms at 48 kHz where the usual ones take 0.65. As loud at every frequency, and their price is
 * the highest treble a touch later than the rest: 0.01 ms at 10 kHz, 0.04 at 15, 0.12 at 20. */
#define SOLUM_ENGINE_LOW_LATENCY (-2)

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

SOLUM_ENGINE_API void solum_engine_version(int *major, int *minor);
/* The build this is ("x86-64", "x86-64-v3", "arm64"...), the fastest build this processor can
 * run, and the checksum of the source it was built from. */
SOLUM_ENGINE_API const char *solum_engine_build(void);
SOLUM_ENGINE_API const char *solum_engine_best_build(void);
SOLUM_ENGINE_API const char *solum_engine_source(void);

/* `elements`: the element list. `probes`: every node that may be listened to, by name, space
 * separated; see solum_engine_set_probes.
 * `knobs`: names of the resistors that will change, space separated.
 * `rate`: the caller's samples a second. `oversampling`: 1, 2, 0 for the engine's choice
 * (2 below 88.2 kHz), SOLUM_ENGINE_LIGHT or SOLUM_ENGINE_LOW_LATENCY. Never null, unless there is
 * no memory: ask solum_engine_error. */
SOLUM_ENGINE_API solum_engine *solum_engine_create(const char *elements, const char *probes,
                                                   const char *knobs, double rate,
                                                   int oversampling);
SOLUM_ENGINE_API const char *solum_engine_error(const solum_engine *); /* "" when it can play */
SOLUM_ENGINE_API void solum_engine_destroy(solum_engine *);

/* Size of the circuit: capacitors and inductors, nonlinear ports. */
SOLUM_ENGINE_API void solum_engine_size(const solum_engine *, int *states, int *ports);
/* Samples the oversampling delays the output by, at the caller's rate: with low latency a low
 * note's, to the nearest one. */
SOLUM_ENGINE_API int solum_engine_latency(const solum_engine *);

/* Go to the operating point: the circuit powered, with no signal. Call it before the first
 * block. 0 when it was found. Not for the audio thread. */
SOLUM_ENGINE_API int solum_engine_rest(solum_engine *);
/* Every knob resistor's ohms, in the order of `knobs`; heard from the next block. 0 when taken. */
SOLUM_ENGINE_API int solum_engine_set_knobs(solum_engine *, const double *ohms);
/* Which probes are heard, by their place in `probes` (0 the first), in the order they come out;
 * all of them until this is called. From the next block, and the circuit plays on undisturbed. A
 * probe that is named and not heard costs next to nothing. 0 when taken: they must be there, one
 * at least, none twice. */
SOLUM_ENGINE_API int solum_engine_set_probes(solum_engine *, const int *which, int count);
/* `in`: n samples, in volts. `out`: n x probes heard, a sample's side by side. */
SOLUM_ENGINE_API void solum_engine_process(solum_engine *, const double *in, double *out, int n);
SOLUM_ENGINE_API void solum_engine_read_counts(const solum_engine *, solum_engine_counts *);
/* 1 while the output is muted: the circuit couldn't be solved for a millisecond or more, or it
 * failed and went back to rest. It opens by itself a quarter of a second after the last trouble,
 * or at solum_engine_rest. Loudness never sets it off: it isn't a limiter. */
SOLUM_ENGINE_API int solum_engine_muted(const solum_engine *);
/* Since 1.2. The element, by its name in the list, that was furthest from settling the last time a
 * sample couldn't be solved: where to look when a circuit mutes. "" when that hasn't happened since
 * solum_engine_rest, or the run failed some other way. */
SOLUM_ENGINE_API const char *solum_engine_trouble(const solum_engine *);
/* What a small signal hears from the input to a probe (its place in `probes`), at the present
 * point, the delay of the oversampling left out. Not for the audio thread. 0 when it's heard. */
SOLUM_ENGINE_API int solum_engine_transfer(const solum_engine *, int probe, double hertz,
                                           double *re, double *im);

/* The warp filter makes up for what a finite rate does to the treble (up to 7 dB at 20 kHz).
 * Each probe has its own. Designing one takes milliseconds: do it off the audio thread, when the
 * knobs have moved, and hand the taps over with set_warp, which fades to them over the next
 * block. A probe without one plays, its treble a little dull. */
SOLUM_ENGINE_API solum_engine_warp *solum_engine_warp_create(const char *elements,
                                                             const char *probes, const char *knobs,
                                                             double rate, int oversampling);
SOLUM_ENGINE_API const char *solum_engine_warp_error(const solum_engine_warp *);
SOLUM_ENGINE_API void solum_engine_warp_destroy(solum_engine_warp *);
/* As solum_engine_set_knobs, for the filters designed from now on. */
SOLUM_ENGINE_API int solum_engine_warp_set_knobs(solum_engine_warp *, const double *ohms);
/* `probe`: its place in `probes`. `taps`: SOLUM_ENGINE_WARP_TAPS. 0 when designed. */
SOLUM_ENGINE_API int solum_engine_warp_design(solum_engine_warp *, int probe, double *taps);
/* For a probe that isn't heard now too: it's kept until it is. 0 when there is such a probe. */
SOLUM_ENGINE_API int solum_engine_set_warp(solum_engine *, int probe, const double *taps);

/* The oversampling by itself (since 1.2), for several circuits in a row: up to twice the rate once,
 * every engine made at that rate, and down once. They then add one delay between them, and none
 * hears the filters of the one before. One of these is for one signal: its way up and its way down
 * each remember what went through them, and may be on two threads at once.
 * `rate`: the lower one, 44100 or more. `oversampling`: 0 or SOLUM_ENGINE_LOW_LATENCY, for the
 * filters an engine has with it. Null when it's neither, or there is no memory. */
typedef struct solum_engine_resampler solum_engine_resampler;
SOLUM_ENGINE_API solum_engine_resampler *solum_engine_resampler_create(double rate, int oversampling);
SOLUM_ENGINE_API void solum_engine_resampler_destroy(solum_engine_resampler *);
/* As if it had heard silence all along. */
SOLUM_ENGINE_API void solum_engine_resampler_rest(solum_engine_resampler *);
/* Up and back down, as solum_engine_latency. */
SOLUM_ENGINE_API int solum_engine_resampler_latency(const solum_engine_resampler *);
/* `n`: samples at the lower rate, 2 n at the higher. `in` and `out` are not the same place. */
SOLUM_ENGINE_API void solum_engine_resampler_up(solum_engine_resampler *, const double *in, double *out, int n);
SOLUM_ENGINE_API void solum_engine_resampler_down(solum_engine_resampler *, const double *in, double *out, int n);

#ifdef __cplusplus
}
#endif
#endif
