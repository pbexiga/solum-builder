#include "rig.h"

#include <algorithm>
#include <map>
#include <stdexcept>
#include <utility>

#include "amp.h"
#include "cab.h"
#include "echo.h"
#include "eq.h"
#include "gate.h"
#include "newer.h"
#include "reverb.h"
#include "trial.h"

namespace player {
namespace {

const char *const kKinds[] = {"pedal", "amp", "cab", "eq", "gate", "delay", "reverb"};
const char *const kQualities[] = {"default", "high fidelity", "cpu saver"};

template <size_t N>
int called(const juce::var &word, const char *const (&words)[N], int otherwise) {
  for (size_t k = 0; k < N; k++)
    if (word.toString() == words[k]) return static_cast<int>(k);
  return otherwise;
}

// Its sound goes past it.
class Wire : public Block {
 public:
  void process(double *, int) override {}
  void set(size_t, double) override {}
};

// Puts `controls` where `saved` has them, by their `ref`, and the block they belong to.
void put(const juce::var &saved, std::vector<Control> &controls, Block *block) {
  putPlaces(saved, controls);
  for (size_t k = 0; block != nullptr && k < controls.size(); k++) block->set(k, controls[k].at);
}

// `to`'s controls put where those of the same `ref` are in `from`, a switch by its position's name.
void keep(const std::vector<Control> &from, std::vector<Control> &to) {
  for (Control &control : to)
    for (const Control &old : from) {
      if (old.ref != control.ref || old.isSwitch() != control.isSwitch()) continue;
      const int same =
          old.isSwitch() ? control.positions.indexOf(old.positions[static_cast<int>(old.at)]) : -1;
      control.at = control.held(same >= 0 ? same : old.at);
      break;
    }
}

size_t inPair(Kind kind) { return kind == Kind::amp ? 0 : 1; }
Listener *listenerOf(const std::shared_ptr<Block> &block) {
  return dynamic_cast<Listener *>(block.get());
}

}  // namespace

Rig::Rig() {
  for (const Kind kind : {Kind::amp, Kind::cab}) {
    Entry &its = pair_[inPair(kind)];
    its.kind = kind;
    its.bare = its.global = true;
  }
}

const Entry *Rig::find(int id) const {
  const auto at =
      std::find_if(blocks_.begin(), blocks_.end(), [&](const Entry &e) { return e.id == id; });
  return at == blocks_.end() ? nullptr : &*at;
}

const Entry *Rig::first(Kind kind) const {
  for (const Entry &each : blocks_)
    if (each.kind == kind) return &each;
  return nullptr;
}

// What traditionally goes in an amp's effects loop, in its order there; 0: it goes before the amp.
static int inLoop(Kind kind, const juce::StringArray &types) {
  if (kind == Kind::reverb) return 3;
  if (kind == Kind::delay || (kind == Kind::pedal && types[0].equalsIgnoreCase("delay"))) return 2;
  return kind == Kind::pedal && types[0].equalsIgnoreCase("modulation") ? 1 : 0;
}

// Between the amp and the cab: modulation, then delay, then reverb. Anything else before the amp.
// With no amp, the loop is the ones of those that end the chain, or stand right before the cab, and
// an amp goes in before them. They can be dragged anywhere.
size_t Rig::usualPlace(Kind kind, const juce::StringArray &types, int but) const {
  std::vector<std::pair<Kind, int>> all;
  for (const Entry &each : blocks_)
    if (each.id != but) all.push_back({each.kind, inLoop(each.kind, each.types)});
  if (kind == Kind::cab) return all.size();
  const auto first = [&](auto from, Kind which) {
    return std::find_if(from, all.end(), [&](const auto &each) { return each.first == which; });
  };
  const auto amp = first(all.begin(), Kind::amp);
  auto from = amp == all.end() ? all.begin() : amp + 1;
  const auto end = first(from, Kind::cab);
  if (amp == all.end())
    for (from = end; from != all.begin() && (from - 1)->second > 0;) from--;
  const int its = inLoop(kind, types);
  const auto at =
      its == 0 ? std::min(amp == all.end() ? from : amp, first(all.begin(), Kind::cab))
               : std::find_if(from, end, [&](const auto &each) { return each.second > its; });
  return static_cast<size_t>(at - all.begin());
}

void Rig::settle(int id) {
  const Entry &its = entry(id);
  move(id, usualPlace(its.kind, its.types, id));
}

Entry *Rig::of(Kind kind, std::vector<Entry> &in) {
  for (Entry &each : in)
    if (each.kind == kind) return &each;
  return nullptr;
}

// What's heard, in order.
std::vector<Entry *> Rig::line() {
  std::vector<Entry *> out;
  for (Entry &each : all_) {
    Entry *its = &each;
    if (global_ && paired(each.kind)) {
      its = &pair_[inPair(each.kind)];
      its->id = each.id;
      its->on = each.on;
      its->instead = each.bare ? juce::String() : each.name;
    }
    if (!its->bare) out.push_back(its);
  }
  return out;
}

Entry &Rig::entry(int id) {
  for (Entry *each : line())
    if (each->id == id) return *each;
  throw std::runtime_error("That block is no longer in the chain.");
}

Entry &Rig::place(int id) {
  for (Entry &each : all_)
    if (each.id == id) return each;
  throw std::runtime_error("That block is no longer in the chain.");
}

// ---- what's in it ----

void Rig::fill(Entry &entry) {
  if (entry.problem.isNotEmpty())
    entry.block = std::make_shared<Wire>();
  else if (entry.kind == Kind::amp)
    entry.block = std::make_shared<Amp>(*entry.source.data, entry.controls);
  else if (entry.kind == Kind::cab)
    entry.block = std::make_shared<Cab>(*entry.source.data, entry.controls);
  else if (entry.kind == Kind::eq)
    entry.block = std::make_shared<Eq>(entry.controls);
  else if (entry.kind == Kind::gate)
    entry.block = std::make_shared<Gate>(entry.controls);
  else if (entry.kind == Kind::delay)
    entry.block = std::make_shared<Echo>(entry.controls);
  else if (entry.kind == Kind::reverb)
    entry.block = std::make_shared<Reverb>(entry.controls);
}

Entry Rig::made(Kind kind, Source source) {
  Entry out;
  out.kind = kind;
  out.source = std::move(source);
  out.name = kind == Kind::eq       ? juce::String("EQ")
             : kind == Kind::gate   ? juce::String("Noise gate")
             : kind == Kind::delay  ? juce::String("Delay")
             : kind == Kind::reverb ? juce::String("Reverb")
                                    : out.source.name();
  if (kind == Kind::pedal) {
    out.file = std::make_shared<PedalFile>(readPedal(out.source.data->toString()));
    out.name = out.file->name;
    out.types = out.file->types;
    out.controls = out.file->controls;
    out.bypass = out.file->bypass;
    out.bypassed = out.file->bypassed;
    // on, wherever its switch was when the file was written (D-1062)
    if (out.bypass >= 0) out.controls[static_cast<size_t>(out.bypass)].at = out.placeFor(true);
  } else {
    out.controls = kind == Kind::amp     ? Amp::controls()
                   : kind == Kind::cab   ? Cab::controls()
                   : kind == Kind::eq    ? Eq::controls()
                   : kind == Kind::gate  ? Gate::controls()
                   : kind == Kind::delay ? Echo::controls()
                                         : Reverb::controls();
    fill(out);
  }
  return out;
}

void Rig::check(Kind kind, const Source &source) {
  Rig alone;
  Entry entry = made(kind, source);
  if (kind == Kind::pedal) alone.pedal(entry, false);
}

// `how`, and then heard; or all as it was, when a pedal can't be made that way.
template <class Change>
void Rig::change(Change how, Fade whole) {
  const std::vector<Entry> all = all_;
  const std::array<Entry, 2> pair = pair_;
  const Guitar guitar = guitar_;
  const Quality quality = quality_;
  const bool global = global_;
  try {
    how();
    update(whole);
  } catch (...) {
    all_ = all;
    pair_ = pair;
    guitar_ = guitar;
    quality_ = quality;
    global_ = global;
    throw;
  }
  prepare();
}

// `place`: among what's heard.
void Rig::putIn(Entry entry, size_t place) {
  const std::vector<Entry *> heard = line();
  auto at = all_.end();
  if (place < heard.size())
    at = std::find_if(all_.begin(), all_.end(),
                      [&](const Entry &each) { return each.id == heard[place]->id; });
  all_.insert(at, std::move(entry));
}

void Rig::needRoom(Kind kind) const {
  if (all_.size() < kMostBlocks || (paired(kind) && hasPlace(kind))) return;
  throw std::runtime_error(
      "There are " + std::to_string(kMostBlocks) + " blocks in the chain, the most there can be" +
      (all_.size() > blocks_.size() ? ", with the places kept for its amp and cab." : "."));
}

void Rig::insert(Entry entry, size_t place) {
  needRoom(entry.kind);
  entry.id = nextId_;
  change([&] { putIn(std::move(entry), place); });
  nextId_++;
}

// Throws when there's a reverb already, but for block `id`.
void Rig::needNoReverb(Kind kind, int id) const {
  if (const Entry *old = kind == Kind::reverb ? first(kind) : nullptr;
      old != nullptr && old->id != id)
    throw std::runtime_error("There's a reverb in the chain already, and there can be one.");
}

int Rig::add(Kind kind, Source source, size_t place) {
  needNoReverb(kind, 0);
  if (!paired(kind)) {
    insert(made(kind, std::move(source)), place);
    return nextId_ - 1;
  }
  if (first(kind) != nullptr)
    throw std::runtime_error(kind == Kind::amp ? "There's an amp in the chain already: replace it."
                                               : "There's a cab in the chain already: replace it.");
  Entry fresh = made(kind, std::move(source));
  if (global_) {
    fresh.global = true;
    needRoom(kind);
    change([&] {
      pair_[inPair(kind)] = std::move(fresh);
      if (!hasPlace(kind)) putPlace(kind, place);
    });
  } else if (Entry *held = of(kind, all_); held != nullptr) {  // its place is kept for it
    fresh.id = held->id;
    change([&] { *held = std::move(fresh); });
  } else {
    insert(std::move(fresh), place);
  }
  return first(kind)->id;
}

int Rig::duplicate(int id) {
  const Entry &old = entry(id);
  if (old.problem.isNotEmpty()) throw std::runtime_error(old.problem.toStdString());
  if (paired(old.kind)) throw std::runtime_error("There can be one amp and one cab in the chain.");
  needNoReverb(old.kind, 0);
  Entry copy = made(old.kind, old.source);
  copy.controls = old.controls;
  put({}, copy.controls, copy.block.get());
  copy.on = old.on;
  copy.buffered = old.buffered;
  copy.quality = old.quality;
  copy.view = old.view;
  insert(std::move(copy), static_cast<size_t>(find(id) - blocks_.data()) + 1);
  return nextId_ - 1;
}

// Out of the preset, whose own goes with the global one that stands there; the pair keeps its.
void Rig::remove(int id) {
  if (find(id) == nullptr) return;
  change([&] {
    entry(id).slot = nullptr;
    all_.erase(all_.begin() + (&place(id) - all_.data()));
  });
}

void Rig::move(int id, size_t to) {
  to = std::min(to, blocks_.size() - 1);
  const Entry *shown = find(id);
  if (shown != nullptr && static_cast<size_t>(shown - blocks_.data()) == to) return;
  change([&] {
    if (Entry &its = entry(id); its.slot != nullptr)
      its.slot = std::make_shared<Slot>(its.slot->block, its.played());
    Entry moved = place(id);
    all_.erase(all_.begin() + (&place(id) - all_.data()));
    putIn(std::move(moved), to);
  });
}

void Rig::replaceWith(int id, Kind kind, Source source, const Entry *like) {
  const Entry &now = entry(id);
  needNoReverb(kind, id);
  Entry fresh = made(kind, std::move(source));
  if (like != nullptr) {
    const Entry &old = *like;
    // another pedal starts as its file has it, whatever its knobs are called (D-1037)
    const bool same =
        now.kind != Kind::pedal || (old.file != nullptr && old.file->circuit.isNotEmpty() &&
                                    old.file->circuit == fresh.file->circuit);
    if (same) keep(old.controls, fresh.controls);
    put(old.saved, fresh.controls, fresh.block.get());
    fresh.on = old.on;
    fresh.buffered = old.buffered;
    fresh.quality = old.quality;
    // its own bypass is where the old block's switch was
    if (fresh.bypass >= 0)
      fresh.controls[static_cast<size_t>(fresh.bypass)].at = fresh.placeFor(old.on);
  }
  fresh.id = now.id;
  fresh.global = now.global;
  fresh.slot = now.slot;
  change([&] { entry(id) = std::move(fresh); });
}

// ---- choosing by ear ----

int Rig::tryOut(Kind kind, int id, Source source, size_t place) {
  try {
    if (before_) {
      const auto same = [&](const Entry &each) { return each.id == before_->id; };
      const Entry *like = nullptr;
      if (!before_->added) {
        const Entry &now = entry(before_->id);
        like = now.global ? &before_->pair[inPair(now.kind)]
                          : &*std::find_if(before_->all.begin(), before_->all.end(), same);
      }
      replaceWith(before_->id, kind, std::move(source), like);
    } else {
      Before before{all_, pair_, id, id == 0};
      if (id == 0)
        before.id = add(kind, std::move(source), place);
      else
        replaceWith(id, kind, std::move(source), &entry(id));
      before_ = std::move(before);
    }
  } catch (...) {
    giveUp();
    throw;
  }
  return before_->id;
}

void Rig::giveUp() {
  if (!before_) return;
  Before before = std::move(*before_);
  before_.reset();
  change([&] {
    // the slots are those playing now, so that each block gives way where it stands
    std::map<int, std::shared_ptr<Slot>> slots;
    for (const Entry *each : line()) slots[each->id] = each->slot;
    all_ = std::move(before.all);
    pair_ = std::move(before.pair);
    for (Entry *each : line()) {
      const auto now = slots.find(each->id);
      each->slot = now == slots.end() ? nullptr : now->second;
      if (each->id != before.id) continue;
      each->pedals = {};  // made again: the old one may still be fading out
      if (each->kind != Kind::pedal || each->problem.isNotEmpty()) fill(*each);
    }
  });
}

// ---- the global amp and cab ----

bool Rig::hasPlace(Kind kind) const {
  return std::any_of(all_.begin(), all_.end(),
                     [&](const Entry &each) { return each.kind == kind; });
}

const Entry *Rig::globalOne(Kind kind) const {
  const Entry &its = pair_[inPair(kind)];
  return its.bare ? nullptr : &its;
}

const Entry *Rig::waiting(Kind kind) const {
  return global_ && !hasPlace(kind) ? globalOne(kind) : nullptr;
}

void Rig::putPlace(Kind kind, size_t place) {
  Entry entry;
  entry.kind = kind;
  entry.bare = true;
  entry.id = nextId_++;
  putIn(std::move(entry), place);
}

void Rig::makePlace(Kind kind) {
  if (waiting(kind) == nullptr) return;
  needRoom(kind);
  change([&] {
    putPlace(kind, usualPlace(kind));
    Entry &its = pair_[inPair(kind)];
    its.slot = nullptr;
    fill(its);
  });
}

void Rig::clearGlobal(Kind kind) {
  change([&] {
    Entry &its = pair_[inPair(kind)];
    its = Entry{};
    its.kind = kind;
    its.bare = its.global = true;
  });
}

void Rig::setGlobal(bool on, Chain::How how) {
  if (on == global_) return;
  change(
      [&] {
        global_ = on;
        for (Entry *each : line()) {  // both chains may be heard at once, so they share nothing
          each->pedals = {};
          each->slot = nullptr;
          fill(*each);
        }
      },
      how);
}

void Rig::useInPreset(Kind kind) {
  const Entry &from = pair_[inPair(kind)];
  if (from.bare) return;
  change([&] {
    Entry *own = of(kind, all_);
    if (own == nullptr) return;  // it isn't heard
    Entry copy = from;
    copy.id = own->id;
    copy.on = own->on;
    copy.global = false;
    copy.instead = {};
    copy.slot = nullptr;
    fill(copy);
    *own = std::move(copy);
  });
}

bool Rig::hasOwn(Kind kind) const {
  return std::any_of(all_.begin(), all_.end(),
                     [&](const Entry &each) { return each.kind == kind && !each.bare; });
}

// ---- how it's set ----

void Rig::turn(int id, size_t control, double place) {
  Entry &its = entry(id);
  Control &turned = its.controls.at(control);
  turned.at = turned.held(place);
  if (its.block != nullptr) {
    its.block->set(control, turned.at);
    if (its.slot != nullptr) its.slot->hear(its.played());  // Tails, turned while it's bypassed
  }
  for (const auto &pedal : its.pedals)
    if (pedal != nullptr) pedal->set(control, turned.at);
  if (static_cast<int>(control) == its.bypass)
    its.on = juce::roundToInt(turned.at) == its.placeFor(true);
  for (Entry &shown : blocks_) {
    if (shown.id != id) continue;
    shown.controls[control].at = turned.at;
    shown.on = its.on;
  }
}

void Rig::setView(int id, const EqView &view) {
  entry(id).view = view;
  for (Entry &shown : blocks_)
    if (shown.id == id) shown.view = view;
}

void Rig::switchOn(int id, bool on) {
  Entry &its = entry(id);
  if (its.bypass >= 0) return turn(id, static_cast<size_t>(its.bypass), its.placeFor(on));
  change([&] { place(id).on = on; });
}

void Rig::setBuffered(int id, bool buffered) {
  change([&] { entry(id).buffered = buffered; });
}

// Only the pedals that then play in another quality are made again: a new one starts from rest.
template <class Set>
void Rig::remakeWhere(Set set) {
  std::vector<bool> before;
  for (const Entry &each : all_) before.push_back(saver(each));
  set();
  for (size_t k = 0; k < all_.size(); k++)
    if (saver(all_[k]) != before[k]) all_[k].pedals = {};
}

void Rig::setQuality(int id, Quality quality) {
  change([&] { remakeWhere([&] { entry(id).quality = quality; }); });
}

void Rig::setQuality(Quality quality) {
  if (quality == quality_) return;
  change([&] { remakeWhere([&] { quality_ = quality; }); });
}

void Rig::setAll(Quality quality) {
  change([&] {
    remakeWhere([&] {
      quality_ = quality;
      for (Entry &each : all_) each.quality = Quality::usual;
    });
  });
}

void Rig::setLowLatency(bool on) {
  lowLatency_ = on;
  chain.setPrompt(on);
}

void Rig::setGuitar(const Guitar &guitar) {
  const bool same =
      guitar.pickup == guitar_.pickup && (guitar.buffered() || guitar.pot == guitar_.pot);
  if (!same)
    return change([&] {
      guitar_ = guitar;
      for (Entry &each : all_) each.pedals[1] = nullptr;
    });
  guitar_ = guitar;
  for (Entry &each : all_)
    if (each.pedals[1] != nullptr) each.pedals[1]->turnGuitar(guitar.volume);
  update();
}

void Rig::setVolume(double db) {
  volume_ = db;
  chain.setVolume(db);
}

// ---- playing it ----

bool Rig::saver(const Entry &entry) const {
  return !entry.onlyHigh() &&
         (entry.quality == Quality::usual ? quality_ : entry.quality) == Quality::saver;
}

std::shared_ptr<Pedal> &Rig::pedal(Entry &entry, bool pickup) {
  std::shared_ptr<Pedal> &out = entry.pedals[pickup ? 1 : 0];
  if (out == nullptr) {
    PedalFile file = *entry.file;
    file.controls = entry.controls;
    out = std::make_shared<Pedal>(std::move(file), pickup ? guitar_ : Guitar{},
                                  saver(entry) ? Mode::light : Mode::high);
  }
  return out;
}

// The block the guitar's pickup is plugged into: the first pedal the sound goes through, when
// nothing with a buffer comes before it. 0: none.
int Rig::loading(const std::vector<const Entry *> &line, const Guitar &guitar) {
  if (guitar.buffered()) return 0;
  for (const Entry *at : line) {
    const Entry &each = *at;
    if (each.problem.isNotEmpty()) continue;
    if (each.heard()) return each.kind == Kind::pedal && !each.file->input.empty() ? each.id : 0;
    if (each.kind == Kind::pedal && each.buffered) return 0;
  }
  return 0;
}

bool Rig::loadsFrom(int id) const {
  const Entry *its = find(id);
  if (its == nullptr) return false;
  Entry on = *its;
  on.on = true;
  std::vector<const Entry *> line;
  for (const Entry &each : blocks_) line.push_back(each.id == id ? &on : &each);
  return loading(line, guitar_) == id;
}

const Entry *Rig::feelsGuitar() const {
  if (!guitar_.buffered()) return nullptr;
  Guitar one;  // any
  one.pickup = 0;
  std::vector<const Entry *> line;
  for (const Entry &each : blocks_) line.push_back(&each);
  const Entry *its = find(loading(line, one));
  return its != nullptr && its->file->reacts ? its : nullptr;
}

juce::String Rig::nameOf(const Entry &entry) const {
  const juce::String name = shortName(entry.name);
  return std::any_of(blocks_.begin(), blocks_.end(),
                     [&](const Entry &each) {
                       return each.name != entry.name && shortName(each.name) == name;
                     })
             ? entry.name
             : name;
}

// Gives the chain what's to be played now. Throws when a pedal can't be made, before it does.
void Rig::update(Fade whole) {
  const std::vector<Entry *> heard = line();
  const int loads = loading({heard.begin(), heard.end()}, guitar_);
  std::vector<std::shared_ptr<Block>> now;
  for (Entry *each : heard) {
    now.push_back(each->block != nullptr ? each->block : pedal(*each, each->id == loads));
    // back to the one that's still fading out: it can't be played twice at once, so it's made again
    if (each->block != nullptr || each->slot == nullptr || each->slot->block == now.back() ||
        !each->slot->leaving(now.back().get()))
      continue;
    each->pedals[each->id == loads ? 1 : 0] = nullptr;
    now.back() = pedal(*each, each->id == loads);
  }
  loaded_ = loads;
  Chain::Slots slots;
  for (size_t k = 0; k < heard.size(); k++) {
    Entry &each = *heard[k];
    if (each.block != nullptr) each.block->letIn(each.on);
    if (each.slot == nullptr)
      each.slot = std::make_shared<Slot>(now[k], each.played());
    else if (each.slot->block != now[k])
      each.slot = std::make_shared<Slot>(now[k], each.played(), each.slot);
    each.slot->hear(each.played());
    slots.push_back(each.slot);
  }
  blocks_.clear();
  for (const Entry *each : heard) blocks_.push_back(*each);
  // with a pickup and no pedal to load it, the guitar's volume only turns the level; buffered,
  // the real guitar's is the one there is (D-1037)
  double level = 1;
  if (loads == 0 && !guitar_.buffered()) {
    std::vector<double> halves;
    guitarParts().pots[guitar_.pot].ohmsAt(guitar_.volume, halves);
    level = halves[0] / (halves[0] + halves[1]);
  }
  for (size_t k = 0; k < watched_.size(); k++) watch(k, watched_[k]);
  if (whole) {
    playing_ = slots;
    return chain.setAll(std::move(slots), level, volume_, *whole);
  }
  chain.setGuitarLevel(level);
  if (slots == playing_) return;
  playing_ = slots;
  chain.setSlots(std::move(slots));
}

// Makes beforehand what one press of a footswitch would call for, so it's as quick as any other:
// with a pickup chosen, the pedal after one that's bypassed is the one that loads it.
void Rig::prepare() {
  if (guitar_.buffered()) return;
  for (Entry *at : line()) {
    Entry &each = *at;
    if (each.problem.isNotEmpty()) continue;
    if (each.kind != Kind::pedal || each.file->input.empty()) return;
    for (const bool pickup : {false, true}) try {
        pedal(each, pickup);
      } catch (const std::runtime_error &) {  // said when it's called for
      }
    if ((each.heard() && each.id != loaded_) || each.bypass >= 0) return;
  }
}

int Rig::delay() const {
  int out = 0;
  for (const auto &[id, its] : delays()) out += its.samples;
  return out;
}

// As the chain goes: up once to where it's doubled, down once at its end, and down and up again for
// each block between that isn't.
std::map<int, Rig::Delay> Rig::delays() const {
  std::map<int, Delay> out;
  int last = 0;  // the last one that's doubled
  const auto doubled = [](const Entry &each) {
    return each.heard() && each.slot->block->doubled();
  };
  for (const Entry &each : blocks_)
    if (doubled(each)) last = each.id;
  bool begun = false, joined = false;  // `joined`: the way up before this one is counted already
  for (const Entry &each : blocks_) {
    Delay &its = out[each.id];
    // at whatever rate the chain has there
    if (each.heard() && (each.slot->block->turnsOnly() || each.slot->block->adds())) continue;
    const bool goesUp = doubled(each);
    if (last == 0 || !each.heard() || (!begun && !goesUp)) continue;
    begun = true;
    its.shared = goesUp && joined;
    if (!joined) its.samples = chain.latency();
    joined = goesUp;
    if (each.id == last) last = 0;
  }
  return out;
}

bool Rig::muted(int id) const {
  const Entry *its = find(id);
  if (its == nullptr || !its->heard()) return false;
  const auto *pedal = dynamic_cast<const Pedal *>(its->slot->block.get());
  return pedal != nullptr && pedal->muted();
}

void Rig::watch(size_t which, int id) {
  watched_[which] = id;
  const Entry *its = find(id);
  chain.heard.blocks[which].block =
      its == nullptr || its->slot == nullptr ? nullptr : its->slot->block.get();
}

double Rig::most(int id) const {
  const Entry *its = find(id);
  const auto *amp = its == nullptr ? nullptr : dynamic_cast<const Amp *>(its->block.get());
  return amp == nullptr ? kUsualMost : amp->full();
}

double Rig::trimmed(int id) const {
  const Entry *its = find(id);
  return its == nullptr || its->kind != Kind::amp || !its->on || its->controls.size() <= Amp::input
             ? 1
             : fromDb(its->controls[Amp::input].at);
}

double Rig::share(int id) const {
  const Entry *its = find(id);
  return its == nullptr || !its->heard() ? 0 : its->slot->share();
}

void Rig::restart(int id) {
  change([&] { entry(id).pedals = {}; });
}

void Rig::tidy() {
  chain.tidy();
  for (Entry &each : blocks_) {
    each.slot->tidy();
    Listener *its = listenerOf(each.block);
    if (its == nullptr) continue;
    if (!each.heard())
      its->forget();
    else if (const auto found = its->learned())
      turn(each.id, found->control, found->place);
  }
}

bool Rig::gateOpen(int id) const {
  const Entry *its = find(id);
  const Gate *gate =
      its == nullptr || !its->heard() ? nullptr : dynamic_cast<const Gate *>(its->block.get());
  return gate != nullptr && gate->open();
}

void Rig::learn(int id, bool on) {
  const Entry *its = find(id);
  Listener *listener = its == nullptr ? nullptr : listenerOf(its->block);
  if (listener == nullptr) return;
  if (on && its->heard())
    listener->learn();
  else
    listener->forget();
}

double Rig::learning(int id) const {
  const Entry *its = find(id);
  const Listener *listener = its == nullptr || !its->heard() ? nullptr : listenerOf(its->block);
  return listener == nullptr ? -1 : listener->learning();
}

int Rig::listened(int id) const {
  const Entry *its = find(id);
  const Listener *listener = its == nullptr || !its->heard() ? nullptr : listenerOf(its->block);
  return listener == nullptr ? -1 : listener->listened();
}

// ---- saving it ----

namespace {

// Where `source` is in `files`, put there if it isn't yet.
int filed(const Source &source, std::vector<Source> &files) {
  const auto same = std::find_if(files.begin(), files.end(), [&](const Source &each) {
    return each.checksum == source.checksum && each.called == source.called &&
           each.file == source.file;
  });
  if (same != files.end()) return static_cast<int>(same - files.begin());
  files.push_back(source);
  return static_cast<int>(files.size()) - 1;
}

double volumeIn(const juce::var &state) {
  return std::clamp(static_cast<double>(state.getProperty("volume", 0)), kLeastVolume, kMostVolume);
}

}  // namespace

Package Rig::state() const {
  Package out;
  auto *guitar = new juce::DynamicObject();
  guitar->setProperty("pickup", guitar_.buffered() ? juce::String() : guitar_.its().name);
  if (!guitar_.buffered()) guitar->setProperty("pot", guitarParts().pots[guitar_.pot].name);
  guitar->setProperty("volume", guitar_.volume);
  juce::Array<juce::var> blocks;
  for (const Entry &each : all_) {
    auto *block = new juce::DynamicObject();
    block->setProperty("kind", kKinds[static_cast<int>(each.kind)]);
    if (!builtIn(each.kind) && !each.bare)
      block->setProperty("file", filed(each.source, out.files));
    block->setProperty("on", each.on);
    if (each.kind == Kind::pedal) {
      block->setProperty("bypass", each.buffered ? "buffered" : "true");
      block->setProperty("quality", kQualities[static_cast<int>(each.quality)]);
    }
    if (each.kind == Kind::eq) block->setProperty("view", each.view.said());
    if (!each.bare)
      block->setProperty("controls", each.problem.isEmpty() ? placesOf(each.controls) : each.saved);
    blocks.add(block);
  }
  auto *state = new juce::DynamicObject();
  state->setProperty("guitar", guitar);
  state->setProperty("quality", kQualities[static_cast<int>(quality_)]);
  state->setProperty("volume", volume_);
  state->setProperty("blocks", blocks);
  out.state = state;
  return out;
}

Package Rig::pair() const {
  Package out;
  juce::Array<juce::var> blocks;
  for (const Entry &each : pair_) {
    if (each.bare) continue;
    auto *block = new juce::DynamicObject();
    block->setProperty("kind", kKinds[static_cast<int>(each.kind)]);
    block->setProperty("file", filed(each.source, out.files));
    block->setProperty("controls", each.problem.isEmpty() ? placesOf(each.controls) : each.saved);
    blocks.add(block);
  }
  auto *state = new juce::DynamicObject();
  state->setProperty("blocks", blocks);
  out.state = state;
  return out;
}

// A block as a preset has it.
Entry Rig::read(const juce::var &from, const std::vector<Source> &files, Quality usual) {
  const int known = called(from["kind"], kKinds, -1);
  if (known < 0) throw Newer("This preset");  // it has a kind of block that isn't in this player
  const Kind kind = static_cast<Kind>(known);
  const auto set = [&](Entry &its) {
    its.on = from.getProperty("on", true);
    if (its.bypass >= 0) its.controls[static_cast<size_t>(its.bypass)].at = its.placeFor(its.on);
    its.buffered = from["bypass"].toString() == "buffered";
    its.quality = static_cast<Quality>(called(from["quality"], kQualities, 0));
  };
  Entry entry;
  entry.kind = kind;
  if (paired(kind) && !from.hasProperty("file")) {
    entry.bare = true;
  } else {
    const int which = from.getProperty("file", -1);
    Source source;
    if (which >= 0 && which < static_cast<int>(files.size()))
      source = files[static_cast<size_t>(which)];
    try {
      if (!builtIn(kind) && source.data == nullptr) {
        entry.missing = true;
        throw std::runtime_error("Its file isn't there.");
      }
      Entry good = made(kind, source);
      put(from["controls"], good.controls, good.block.get());
      set(good);
      good.view = EqView::read(from["view"], {});
      if (kind == Kind::pedal) {  // whether the engine can play it
        Rig alone;
        alone.quality_ = usual;
        alone.pedal(good, false);
      }
      entry = std::move(good);
    } catch (const Newer &) {  // without it the preset would sound wrong, and saved it'd be lost
      throw Newer("A pedal in this preset");
    } catch (const std::runtime_error &why) {
      entry.name = source.name();
      entry.source = std::move(source);
      entry.saved = from["controls"];
      entry.problem = why.what();
      fill(entry);
    }
  }
  set(entry);
  return entry;
}

std::unique_ptr<Rig> Rig::made(const Package &preset) const {
  auto out = std::make_unique<Rig>();
  Rig &fresh = *out;
  fresh.nextId_ = nextId_;
  fresh.setLowLatency(lowLatency_);
  const juce::var &state = preset.state;
  const juce::var guitar = state["guitar"];
  fresh.guitar_ =
      guitarCalled(guitar["pickup"].toString(), guitar["pot"].toString(),
                   std::clamp(static_cast<double>(guitar.getProperty("volume", 1)), 0.0, 1.0));
  fresh.quality_ = static_cast<Quality>(called(state["quality"], kQualities, 1));
  if (fresh.quality_ == Quality::usual) fresh.quality_ = Quality::high;
  if (const juce::Array<juce::var> *blocks = state["blocks"].getArray()) {
    if (blocks->size() > static_cast<int>(kMostBlocks))
      throw std::runtime_error("It has more than " + std::to_string(kMostBlocks) +
                               " blocks, the most there can be.");
    for (const juce::var &each : *blocks) {
      Entry entry = read(each, preset.files, fresh.quality_);
      if ((paired(entry.kind) || entry.kind == Kind::reverb) &&
          of(entry.kind, fresh.all_) != nullptr)
        continue;
      entry.id = fresh.nextId_++;
      fresh.all_.push_back(std::move(entry));
    }
  }
  fresh.global_ = global_;
  fresh.pair_ = pair_;
  for (Entry &each : fresh.pair_) {
    each.slot = nullptr;
    if (global_ && !each.bare) fill(each);
  }
  fresh.volume_ = volumeIn(state);
  fresh.update();
  return out;
}

void Rig::load(const Package &preset, Chain::How how) {
  // all that can be refused is, before anything here changes
  const std::unique_ptr<Rig> made = this->made(preset);
  Rig &fresh = *made;
  all_ = std::move(fresh.all_);
  pair_ = std::move(fresh.pair_);
  guitar_ = fresh.guitar_;
  quality_ = fresh.quality_;
  nextId_ = fresh.nextId_;
  volume_ = fresh.volume_;
  update(how);
  prepare();
}

double Rig::wouldTake(const Package &preset, int buffer, int cores) const {
  const std::unique_ptr<Rig> trial = made(preset);
  return busiest(trial->chain, trial->playing_, buffer, cores);
}

Package Rig::inSaver(const Package &preset) {
  Package out{preset.state.clone(), preset.files};
  out.state.getDynamicObject()->setProperty("quality",
                                            kQualities[static_cast<int>(Quality::saver)]);
  if (const juce::Array<juce::var> *blocks = out.state["blocks"].getArray())
    for (const juce::var &each : *blocks)
      if (each.hasProperty("quality"))
        each.getDynamicObject()->setProperty("quality",
                                             kQualities[static_cast<int>(Quality::usual)]);
  return out;
}

void Rig::load(const juce::var &state, const juce::File &folder) {
  Package preset{state.clone(), {}};
  if (const juce::Array<juce::var> *blocks = preset.state["blocks"].getArray())
    for (const juce::var &each : *blocks) {
      if (!each.hasProperty("file")) continue;
      Source source;
      source.file = folder.getChildFile(each["file"].toString());
      source.called = source.file.getFileName();
      if (source.file.existsAsFile()) source = readSource(source.file);
      each.getDynamicObject()->setProperty("file", static_cast<int>(preset.files.size()));
      preset.files.push_back(std::move(source));
    }
  load(preset);
}

void Rig::setPair(const Package &pair) {
  if (const juce::Array<juce::var> *blocks = pair.state["blocks"].getArray())
    for (const juce::var &each : *blocks) {
      Entry entry = read(each, pair.files, Quality::high);
      if (!paired(entry.kind)) continue;
      entry.global = true;
      pair_[inPair(entry.kind)] = std::move(entry);
    }
}

void Rig::clear(Chain::How how) {
  Package empty = state();
  empty.state.getDynamicObject()->setProperty("blocks", juce::Array<juce::var>());
  empty.state.getDynamicObject()->setProperty("volume", kNewVolume);
  empty.state["guitar"].getDynamicObject()->setProperty("volume", 1);
  load(empty, how);
}

}  // namespace player
