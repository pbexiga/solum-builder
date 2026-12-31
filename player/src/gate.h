#pragma once
#include <array>
#include <atomic>
#include <optional>

#include "block.h"
#include "levels.h"

namespace player {

// The built-in noise gate (D-1048). Under its threshold it closes, evenly in dB, to silence; it
// opens some dB above that, so a dying note doesn't make it flutter. It goes by the guitar as it
// comes into the chain, or, `classic`, by the sound that reaches it.
class Gate : public Block {
 public:
  // What a new one has, in this order. Each way has a threshold and a decay of its own.
  enum { classic, threshold, decay, classicThreshold, classicDecay, kControls };
  static std::vector<Control> controls();
  // Which of its thresholds or decays (`threshold`, `decay`) is heard, by where its controls are.
  static size_t heard(const std::vector<Control> &controls, size_t which) { return controls.at(classic).at > .5 ? which + 2 : which; }

  explicit Gate(const std::vector<Control> &controls);

  bool turnsOnly() const override { return true; }
  void weigh(const double *guitar, const double *x, int n, int times) override;
  void apply(double *x, int n, int times) override;
  void process(double *, int) override {}  // it only turns the level
  void set(size_t control, double place) override;
  double tail() const override { return 0; }

  bool open() const { return shown_; }  // any thread

  // Learn: it listens for about two seconds, and then has a threshold a little above the loudest it
  // heard. Not for the audio thread.
  void learn() { listened_ = 0; }
  void forget() { listened_ = -1; }
  double learning() const;            // how far it is, 0 to 1; under 0: it isn't
  std::optional<double> learned();    // dB, once; nothing before it's done

 private:
  struct Way {
    std::atomic<double> closes{0};  // volts
    std::atomic<double> falls{0};   // what it's multiplied by each sample, closing
  };
  double loudest(const double *x, int n);  // of these, without what's too low to be heard
  void listen();
  void turn(double falls);

  std::array<Way, 2> ways_;
  std::atomic<bool> classic_{false}, shown_{false};
  std::atomic<int> listened_{-1};  // samples; under 0: it isn't learning
  std::atomic<double> most_{0};    // volts, the loudest of them
  // the audio thread's
  double slow_ = 0;               // what's too low to be heard, a card's offset too
  double level_ = 0;              // volts: the last peak, held and then falling
  int held_ = 0;                  // samples it's still held for
  bool open_ = false;
  double gain_ = 0, from_ = 0;    // `from_`: where it began to open
  double rise_ = 0;               // how far it has opened, 0 to 1
  std::array<double, kBlock + 1> gains_{};  // the last run's, after the one before it
};

}  // namespace player
