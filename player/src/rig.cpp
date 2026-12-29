#include "rig.h"

#include <algorithm>
#include <stdexcept>
#include <utility>

#include "amp.h"
#include "cab.h"
#include "eq.h"

namespace player {
namespace {

const char *const kKinds[] = {"pedal", "amp", "cab", "eq"};
const char *const kQualities[] = {"default", "high fidelity", "cpu saver"};

template <size_t N>
int called(const juce::var &word, const char *const (&words)[N], int otherwise) {
  for (size_t k = 0; k < N; k++)
    if (word.toString() == words[k]) return static_cast<int>(k);
  return otherwise;
}

// The drawn footswitch labelled Bypass, on in its first position; -1 when there's none.
int ownBypass(const std::vector<Control> &controls) {
  for (size_t k = 0; k < controls.size(); k++)
    if (controls[k].kind == "footswitch" && controls[k].positions.size() == 2 &&
        controls[k].name.trim().equalsIgnoreCase("bypass"))
      return static_cast<int>(k);
  return -1;
}

// Its sound goes past it.
class Wire : public Block {
 public:
  void process(double *, int) override {}
  void set(size_t, double) override {}
};

// Puts `controls` where `saved` has them, by their `ref`, and the block they belong to.
void put(const juce::var &saved, std::vector<Control> &controls, Block *block) {
  for (size_t k = 0; k < controls.size(); k++) {
    Control &control = controls[k];
    if (const juce::Identifier ref(control.ref); saved.hasProperty(ref))
      control.at = control.held(saved[ref]);
    if (block != nullptr) block->set(k, control.at);
  }
}

// `to`'s controls put where those of the same name are in `from`.
void keep(const std::vector<Control> &from, std::vector<Control> &to) {
  for (Control &control : to)
    for (const Control &old : from) {
      if (old.name != control.name || old.isSwitch() != control.isSwitch()) continue;
      const int same = old.isSwitch()
                           ? control.positions.indexOf(old.positions[static_cast<int>(old.at)])
                           : -1;
      control.at = control.held(same >= 0 ? same : old.at);
      break;
    }
}

}  // namespace

const Entry *Rig::find(int id) const {
  const auto at = std::find_if(blocks_.begin(), blocks_.end(), [&](const Entry &e) { return e.id == id; });
  return at == blocks_.end() ? nullptr : &*at;
}

const Entry *Rig::first(Kind kind) const {
  for (const Entry &each : blocks_)
    if (each.kind == kind) return &each;
  return nullptr;
}

Entry &Rig::entry(int id) {
  const Entry *found = find(id);
  if (found == nullptr) throw std::runtime_error("That block is no longer in the chain.");
  return blocks_[static_cast<size_t>(found - blocks_.data())];
}

// ---- what's in it ----

Entry Rig::made(Kind kind, Source source) {
  Entry out;
  out.kind = kind;
  out.source = std::move(source);
  out.name = out.source.name();
  if (kind == Kind::pedal) {
    out.file = std::make_shared<PedalFile>(readPedal(out.source.data->toString()));
    out.name = out.file->name;
    out.types = out.file->types;
    out.controls = out.file->controls;
    out.bypass = ownBypass(out.controls);
  } else if (kind == Kind::amp) {
    out.controls = Amp::controls();
    out.block = std::make_shared<Amp>(*out.source.data, out.controls);
  } else if (kind == Kind::cab) {
    out.controls = Cab::controls();
    out.block = std::make_shared<Cab>(*out.source.data, out.controls);
  } else {
    out.name = "EQ";
    out.controls = Eq::controls();
    out.block = std::make_shared<Eq>(out.controls);
  }
  return out;
}

// `how`, and then heard; or all as it was, when a pedal can't be made that way.
template <class Change> void Rig::change(Change how) {
  const std::vector<Entry> blocks = blocks_;
  const Guitar guitar = guitar_;
  const Quality quality = quality_;
  try {
    how();
    update();
  } catch (...) {
    blocks_ = blocks;
    guitar_ = guitar;
    quality_ = quality;
    throw;
  }
  prepare();
}

void Rig::insert(Entry entry, size_t place) {
  entry.id = nextId_;
  change([&] {
    blocks_.insert(blocks_.begin() + static_cast<std::ptrdiff_t>(std::min(place, blocks_.size())),
                   std::move(entry));
  });
  nextId_++;
}

int Rig::add(Kind kind, const juce::File &file, size_t place) {
  if ((kind == Kind::amp || kind == Kind::cab) && first(kind) != nullptr)
    throw std::runtime_error(kind == Kind::amp ? "There's an amp in the chain already: replace it."
                                               : "There's a cab in the chain already: replace it.");
  insert(made(kind, readSource(file)), place);
  return nextId_ - 1;
}

int Rig::addEq(size_t place) {
  insert(made(Kind::eq, {}), place);
  return nextId_ - 1;
}

int Rig::duplicate(int id) {
  const Entry &old = entry(id);
  if (old.problem.isNotEmpty()) throw std::runtime_error(old.problem.toStdString());
  if (old.kind == Kind::amp || old.kind == Kind::cab)
    throw std::runtime_error("There can be one amp and one cab in the chain.");
  Entry copy = made(old.kind, old.source);
  copy.controls = old.controls;
  put({}, copy.controls, copy.block.get());
  copy.on = old.on;
  copy.out = old.out;
  copy.buffered = old.buffered;
  copy.quality = old.quality;
  insert(std::move(copy), static_cast<size_t>(&old - blocks_.data()) + 1);
  return nextId_ - 1;
}

void Rig::remove(int id) {
  const Entry *found = find(id);
  if (found == nullptr) return;
  change([&] { blocks_.erase(blocks_.begin() + (found - blocks_.data())); });
}

void Rig::move(int id, size_t place) {
  Entry moved = entry(id);
  const auto at = blocks_.begin() + (&entry(id) - blocks_.data());
  if (static_cast<size_t>(at - blocks_.begin()) == std::min(place, blocks_.size() - 1)) return;
  if (moved.slot != nullptr) moved.slot = std::make_shared<Slot>(moved.slot->block, moved.heard());
  change([&] {
    blocks_.erase(at);
    blocks_.insert(blocks_.begin() + static_cast<std::ptrdiff_t>(std::min(place, blocks_.size())),
                   std::move(moved));
  });
}

void Rig::replace(int id, const juce::File &file) {
  Entry &old = entry(id);
  Entry fresh = made(old.kind, readSource(file));
  keep(old.controls, fresh.controls);
  put(old.saved, fresh.controls, fresh.block.get());
  fresh.id = old.id;
  fresh.on = old.on;
  fresh.out = old.out;
  fresh.buffered = old.buffered;
  fresh.quality = old.quality;
  // its own bypass is where the old block's switch was
  if (fresh.bypass >= 0) fresh.controls[static_cast<size_t>(fresh.bypass)].at = old.on ? 0 : 1;
  fresh.slot = old.slot;
  change([&] { old = std::move(fresh); });
}

// ---- how it's set ----

void Rig::turn(int id, size_t control, double place) {
  Entry &its = entry(id);
  Control &turned = its.controls.at(control);
  turned.at = turned.held(place);
  if (its.block != nullptr) its.block->set(control, turned.at);
  for (const auto &pedal : its.pedals)
    if (pedal != nullptr) pedal->set(control, turned.at);
  if (static_cast<int>(control) == its.bypass) its.on = turned.at < 0.5;
}

void Rig::switchOn(int id, bool on) {
  Entry &its = entry(id);
  if (its.bypass >= 0) return turn(id, static_cast<size_t>(its.bypass), on ? 0 : 1);
  change([&] { its.on = on; });
}

void Rig::takeOut(int id, bool out) {
  change([&] { entry(id).out = out; });
}

void Rig::setBuffered(int id, bool buffered) {
  change([&] { entry(id).buffered = buffered; });
}

void Rig::setQuality(int id, Quality quality) {
  change([&] {
    Entry &its = entry(id);
    const bool before = saver(its);
    its.quality = quality;
    if (saver(its) != before) its.pedals = {};
  });
}

void Rig::setQuality(Quality quality) {
  if (quality == quality_) return;
  change([&] {
    quality_ = quality;
    for (Entry &each : blocks_)
      if (each.quality == Quality::usual) each.pedals = {};
  });
}

void Rig::setGuitar(const Guitar &guitar) {
  const bool same = guitar.pickup == guitar_.pickup && (guitar.buffered() || guitar.pot == guitar_.pot);
  if (!same)
    return change([&] {
      guitar_ = guitar;
      for (Entry &each : blocks_) each.pedals[1] = nullptr;
    });
  guitar_ = guitar;
  for (Entry &each : blocks_)
    if (each.pedals[1] != nullptr) each.pedals[1]->turnGuitar(guitar.volume);
  update();
}

void Rig::setVolume(double db) {
  volume_ = db;
  chain.setVolume(db);
}

// ---- playing it ----

bool Rig::saver(const Entry &entry) const {
  return (entry.quality == Quality::usual ? quality_ : entry.quality) == Quality::saver;
}

std::shared_ptr<Pedal> &Rig::pedal(Entry &entry, bool pickup) {
  std::shared_ptr<Pedal> &out = entry.pedals[pickup ? 1 : 0];
  if (out == nullptr) {
    PedalFile file = *entry.file;
    file.controls = entry.controls;
    out = std::make_shared<Pedal>(std::move(file), pickup ? guitar_ : Guitar{},
                                  saver(entry) ? Mode::light : Mode::normal);
  }
  return out;
}

// The block the guitar's pickup is plugged into: the first pedal the sound goes through, when
// nothing with a buffer comes before it. 0: none.
int Rig::loading() const {
  if (guitar_.buffered()) return 0;
  for (const Entry &each : blocks_) {
    if (each.problem.isNotEmpty()) continue;
    if (each.heard()) return each.kind == Kind::pedal && !each.file->input.empty() ? each.id : 0;
    if (!each.out && each.kind == Kind::pedal && each.buffered) return 0;
  }
  return 0;
}

// Gives the chain what's to be played now. Throws when a pedal can't be made, before it does.
void Rig::update() {
  const int loads = loading();
  std::vector<std::shared_ptr<Block>> now;
  for (Entry &each : blocks_)
    now.push_back(each.block != nullptr ? each.block : pedal(each, each.id == loads));
  loaded_ = loads;
  Chain::Slots slots;
  for (size_t k = 0; k < blocks_.size(); k++) {
    Entry &each = blocks_[k];
    if (each.slot == nullptr) each.slot = std::make_shared<Slot>(now[k], each.heard());
    else if (each.slot->block != now[k])
      each.slot = std::make_shared<Slot>(now[k], each.heard(), each.slot);
    each.slot->hear(each.heard());
    slots.push_back(each.slot);
  }
  // with no pedal to load it, a guitar's volume only turns the level
  double level = 1;
  if (loads == 0) {
    std::vector<double> halves;
    const std::vector<Control> &pots = guitarParts().pots;
    pots[guitar_.buffered() ? 0 : guitar_.pot].ohmsAt(guitar_.volume, halves);
    level = halves[0] / (halves[0] + halves[1]);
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
  for (Entry &each : blocks_) {
    if (each.out || each.problem.isNotEmpty()) continue;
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
  for (const Entry &each : blocks_)
    if (each.heard()) out += each.slot->block->delay();
  return out;
}

bool Rig::muted(int id) const {
  const Entry *its = find(id);
  if (its == nullptr || !its->heard()) return false;
  const auto *pedal = dynamic_cast<const Pedal *>(its->slot->block.get());
  return pedal != nullptr && pedal->muted();
}

void Rig::restart(int id) {
  change([&] { entry(id).pedals = {}; });
}

void Rig::tidy() {
  chain.tidy();
  for (Entry &each : blocks_) each.slot->tidy();
}

// ---- saving it ----

juce::var Rig::state() const {
  auto *guitar = new juce::DynamicObject();
  guitar->setProperty("pickup", guitar_.buffered() ? juce::String() : guitar_.its().name);
  if (!guitar_.buffered()) guitar->setProperty("pot", guitarParts().pots[guitar_.pot].name);
  guitar->setProperty("volume", guitar_.volume);
  juce::Array<juce::var> blocks;
  for (const Entry &each : blocks_) {
    auto *block = new juce::DynamicObject();
    block->setProperty("kind", kKinds[static_cast<int>(each.kind)]);
    if (each.kind != Kind::eq) block->setProperty("file", each.source.file.getFullPathName());
    block->setProperty("on", each.on);
    block->setProperty("out", each.out);
    if (each.kind == Kind::pedal) {
      block->setProperty("bypass", each.buffered ? "buffered" : "true");
      block->setProperty("quality", kQualities[static_cast<int>(each.quality)]);
    }
    auto *controls = new juce::DynamicObject();
    for (const Control &control : each.controls) controls->setProperty(control.ref, control.at);
    block->setProperty("controls", each.problem.isEmpty() ? juce::var(controls) : each.saved);
    blocks.add(block);
  }
  auto *out = new juce::DynamicObject();
  out->setProperty("guitar", guitar);
  out->setProperty("quality", kQualities[static_cast<int>(quality_)]);
  out->setProperty("volume", volume_);
  out->setProperty("blocks", blocks);
  return out;
}

void Rig::load(const juce::var &state, const juce::File &folder) {
  Rig fresh;  // all that can be refused is, before anything here changes
  fresh.nextId_ = nextId_;
  const juce::var guitar = state["guitar"];
  fresh.guitar_ = guitarCalled(guitar["pickup"].toString(), guitar["pot"].toString(),
                               guitar.getProperty("volume", 1));
  fresh.quality_ = static_cast<Quality>(called(state["quality"], kQualities, 1));
  if (fresh.quality_ == Quality::usual) fresh.quality_ = Quality::high;
  if (const juce::Array<juce::var> *blocks = state["blocks"].getArray())
    for (const juce::var &each : *blocks) {
      const Kind kind = static_cast<Kind>(called(each["kind"], kKinds, 0));
      if ((kind == Kind::amp || kind == Kind::cab) && fresh.first(kind) != nullptr) continue;
      Entry entry;
      Source source;
      if (kind != Kind::eq) source.file = folder.getChildFile(each["file"].toString());
      try {
        if (kind != Kind::eq) source = readSource(source.file);
        entry = made(kind, source);
        put(each["controls"], entry.controls, entry.block.get());
        entry.quality = static_cast<Quality>(called(each["quality"], kQualities, 0));
        if (kind == Kind::pedal) fresh.pedal(entry, false);  // whether the engine can play it
      } catch (const std::runtime_error &why) {
        entry = {};
        entry.kind = kind;
        entry.name = source.name();
        entry.missing = !source.file.existsAsFile();
        entry.source = std::move(source);
        entry.block = std::make_shared<Wire>();
        entry.saved = each["controls"];
        entry.problem = why.what();
      }
      entry.on = each.getProperty("on", true);
      if (entry.bypass >= 0) entry.controls[static_cast<size_t>(entry.bypass)].at = entry.on ? 0 : 1;
      entry.out = each.getProperty("out", false);
      entry.buffered = each["bypass"].toString() == "buffered";
      entry.quality = static_cast<Quality>(called(each["quality"], kQualities, 0));
      entry.id = fresh.nextId_++;
      fresh.blocks_.push_back(std::move(entry));
    }
  fresh.update();
  blocks_ = std::move(fresh.blocks_);
  guitar_ = fresh.guitar_;
  quality_ = fresh.quality_;
  nextId_ = fresh.nextId_;
  setVolume(state.getProperty("volume", 0));
  update();
  prepare();
}

}  // namespace player
