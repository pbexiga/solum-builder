// What stands between a circuit that can't be solved and someone's ears. It goes by the solver
// failing, never by how loud the sound is: it isn't a limiter.
#pragma once

namespace solum {

class Mute {
 public:
  explicit Mute(double rate) : rate_(rate) {}  // the output's

  void clear();  // open, with nothing gone wrong yet
  // A block of `n` output samples, before anyone hears it: `lost` seconds of it weren't solved;
  // `reset`: the circuit failed in it and went back to rest.
  void watch(int n, double lost, bool reset);
  void process(double *volts, int n, int probes);  // n x probes

  bool muted() const { return muted_; }
  long long times() const { return times_; }

 private:
  double rate_;
  double lost_ = 0;   // seconds not solved lately
  double clean_ = 0;  // seconds since the last trouble
  double gain_ = 1;
  bool muted_ = false;
  long long times_ = 0;
};

}  // namespace solum
