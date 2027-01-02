#include "passed_on.h"

#include <algorithm>
#include <cmath>

#include "desk.h"
#include "echo.h"
#include "reverb.h"

namespace player {
namespace {
constexpr double kShuts = .15, kOpens = .05;  // seconds
constexpr double kLongest = 2.5;  // of a delay's line: more than its longest time
double loudness(double amplitude) {
  const double its = std::pow(std::clamp(amplitude, 0.0, 1.0), .6);
  return its < .01 ? 0 : its;
}
double wet(double mix) { return std::min(1.0, 2 * mix / 100); }
double dry(double mix) { return std::min(1.0, 2 * (1 - mix / 100)); }
}  // namespace

Theme::Live PassedOn::after(int id) const {
  const auto its = all_.find(id);
  return its == all_.end() ? Theme::Live{} : its->second.shown;
}

bool PassedOn::show(Each &its, double loud, double open, double passed) {
  Theme::Live &shown = its.shown;
  const float now = static_cast<float>(loudness(loud)), gap = static_cast<float>(open);
  const bool moves = now > 0 || shown.loud > 0 || std::abs(shown.open - gap) > .001f;
  shown.loud = now;
  shown.open = gap;
  shown.clock = static_cast<float>(std::fmod(shown.clock + passed * std::min(1.0f, 10 * now),
                                             juce::MathConstants<double>::twoPi));
  return moves;
}

// The loudest it took in one repeat ago, since the last look; it goes round again softer, as in
// Echo.
double PassedOn::repeat(Each &its, const Entry &block, double in, double passed) const {
  const double ago = now_ - Echo::between(block.controls);
  double back = 0;
  for (const auto &[when, loud] : its.line)
    if (when > ago - passed && when <= ago) back = std::max(back, loud);
  its.line.emplace_back(now_, std::max(in, back * Echo::again(block.controls)));
  while (now_ - its.line.front().first > kLongest) its.line.pop_front();
  return back;
}

bool PassedOn::hear(const Rig &rig, double guitar, double passed) {
  now_ += passed;
  plays_ = plays_ || guitar > 0;
  double loud = guitar, open = 1;
  bool moves = show(all_[kGuitar], loud, open, passed);
  for (const Entry &block : rig.blocks()) {
    Each &its = all_[block.id];
    // bypassed with Tails on, it takes nothing more in but rings out
    const auto adds = [&](double ring, double mix) {
      ring *= block.played() ? wet(mix) : 0;
      loud = std::max(block.heard() ? dry(mix) * loud : loud, ring);
      // what rings is heard past a shut gate
      open = std::max(open, std::min(1.0, 3 * loudness(ring)));
    };
    const double in = block.heard() ? loud : 0;
    if (block.kind == Kind::gate) {
      const double to = !plays_ || !block.heard() || rig.gateOpen(block.id) ? 1 : 0;
      its.open = to > its.open ? std::min(to, its.open + passed / kOpens)
                               : std::max(to, its.open - passed / kShuts);
      loud *= its.open;
      open = std::min(open, its.open);
    } else if (block.kind == Kind::delay) {
      adds(repeat(its, block, in, passed), block.controls.at(Echo::mix).at);
    } else if (block.kind == Kind::reverb) {
      const size_t type = static_cast<size_t>(block.controls.at(Reverb::type).at);
      its.tail = std::max(
          in, its.tail * std::pow(10, -3 * passed /
                                          block.controls.at(Reverb::own(type, Reverb::decay)).at));
      adds(its.tail, block.controls.at(Reverb::mix).at);
    }
    moves = show(its, loud, open, passed) || moves;
  }
  std::erase_if(all_, [&](const auto &each) {
    return each.first != kGuitar && rig.find(each.first) == nullptr;
  });
  return moves;
}

}  // namespace player
