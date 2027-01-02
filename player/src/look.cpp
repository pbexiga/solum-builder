// solum-player-look: a picture of the window with a rig in it, and what's written and pressed in it
// as JSON. No sound card and nothing remembered: for the tests and the guide.
#include <iostream>

#include "made_up_card.h"
#include "wav.h"
#include "window.h"

namespace {

// Every part that's showing: what it is, its name and where it is in the window.
void list(juce::Component &window, juce::Component &of, juce::Array<juce::var> &out) {
  for (juce::Component *each : of.getChildren()) {
    if (!each->isVisible()) continue;
    const auto *button = dynamic_cast<juce::Button *>(each);
    const auto *slider = dynamic_cast<juce::Slider *>(each);
    const auto *label = dynamic_cast<juce::Label *>(each);
    const auto *line = dynamic_cast<juce::TextEditor *>(each);
    const auto *words = dynamic_cast<player::Words *>(each);
    const auto *meter = dynamic_cast<player::OutMeter *>(each);
    const bool levels = meter != nullptr || dynamic_cast<player::InOut *>(each) != nullptr;
    if (button != nullptr || slider != nullptr || label != nullptr || line != nullptr ||
        words != nullptr || levels) {
      auto *part = new juce::DynamicObject();
      part->setProperty("is", button != nullptr   ? "button"
                              : slider != nullptr ? "knob"
                              : line != nullptr   ? "line"
                              : levels            ? "levels"
                                                  : "text");
      part->setProperty("name", label != nullptr                ? label->getText()
                                : each->getTitle().isNotEmpty() ? each->getTitle()
                                                                : each->getName());
      if (const auto *text = dynamic_cast<const juce::TextButton *>(button))
        part->setProperty("name", text->getButtonText());
      if (words != nullptr) part->setProperty("name", words->said());
      if (line != nullptr) part->setProperty("at", line->getText());
      if (meter != nullptr) part->setProperty("at", meter->figure());
      if (slider != nullptr) part->setProperty("at", slider->getValue());
      if (button != nullptr && button->getToggleState()) part->setProperty("lit", true);
      if (button != nullptr && each->getTitle().isNotEmpty())
        part->setProperty("title", each->getTitle());
      if (button != nullptr && each->getDescription().isNotEmpty())
        part->setProperty("says", each->getDescription());
      part->setProperty("enabled", each->isEnabled());
      const juce::Rectangle<int> area = window.getLocalArea(each, each->getLocalBounds());
      part->setProperty("area", juce::Array<juce::var>{area.getX(), area.getY(), area.getRight(),
                                                       area.getBottom()});
      out.add(part);
    }
    list(window, *each, out);
  }
}

template <class Part>
Part *called(juce::Component &in, const juce::String &name) {
  for (juce::Component *each : in.getChildren()) {
    if (!each->isVisible()) continue;
    if (auto *part = dynamic_cast<Part *>(each)) {
      const auto *text = dynamic_cast<const juce::TextButton *>(each);
      if (each->getTitle() == name || each->getName() == name ||
          (text != nullptr && text->getButtonText() == name))
        return part;
    }
    if (Part *found = called<Part>(*each, name)) return found;
  }
  return nullptr;
}

// What's in front is looked in first.
template <class Part>
Part *named(juce::Component &window, const juce::String &name) {
  std::function<juce::Component *(juce::Component &)> front =
      [&](juce::Component &in) -> juce::Component * {
    for (juce::Component *each : in.getChildren()) {
      if (!each->isVisible()) continue;
      if (dynamic_cast<player::Sheets *>(each) != nullptr)
        return each->getChildComponent(each->getNumChildComponents() - 1);
      if (dynamic_cast<player::PresetList *>(each) != nullptr ||
          dynamic_cast<player::GlobalEq *>(each) != nullptr ||
          dynamic_cast<player::Tuner *>(each) != nullptr)
        return each;
      if (juce::Component *found = front(*each)) return found;
    }
    return nullptr;
  };
  juce::Component *first = front(window);
  Part *found = first == nullptr ? nullptr : called<Part>(*first, name);
  return found != nullptr ? found : called<Part>(window, name);
}

// A menu and those that open from it, side by side, as the window's look draws them: there's no
// screen to open one on.
juce::Image drawn(const juce::PopupMenu &menu, juce::LookAndFeel &look) {
  std::vector<const juce::PopupMenu *> all{&menu};
  for (juce::PopupMenu::MenuItemIterator item(menu); item.next();)
    if (item.getItem().subMenu != nullptr) all.push_back(item.getItem().subMenu.get());
  juce::Image out(juce::Image::RGB, 1800, 800, true);
  juce::Graphics g(out);
  g.addTransform(juce::AffineTransform::scale(2));
  int x = 10;
  for (const juce::PopupMenu *each : all) {
    int wide = 0, high = 0;
    const auto over = [&](auto &&with) {
      for (juce::PopupMenu::MenuItemIterator item(*each); item.next();) {
        int w = 0, h = 0;
        look.getIdealPopupMenuItemSize(item.getItem().text, item.getItem().isSeparator, -1, w, h);
        with(item.getItem(), w, h);
      }
    };
    over([&](const juce::PopupMenu::Item &, int w, int h) {
      wide = std::max(wide, w);
      high += h;
    });
    const juce::Graphics::ScopedSaveState kept(g);
    g.setOrigin(x, 10);
    g.reduceClipRegion(0, 0, wide, high + 4);
    look.drawPopupMenuBackground(g, wide, high + 4);
    int y = 2;
    over([&](const juce::PopupMenu::Item &its, int, int h) {
      look.drawPopupMenuItem(g, {0, y, wide, h}, its.isSeparator, its.isEnabled, false,
                             its.isTicked, its.subMenu != nullptr, its.text, {}, nullptr, nullptr);
      y += h;
    });
    x += wide + 10;
  }
  return out;
}

// Classic the other way round: with it on, nothing in the window is in Classic's colours or has its
// corners.
std::unique_ptr<player::Theme> inverse() {
  player::Theme::Manner manner = player::Theme::kClassic;
  for (juce::uint32 &each : manner.colours) each ^= 0xffffff;
  manner.corner = manner.small = 4;
  return std::make_unique<player::Theme>(manner);
}

std::unique_ptr<player::Theme> square() {
  player::Theme::Manner manner = player::Theme::kClassic;
  manner.corner = manner.small = 4;
  return std::make_unique<player::Theme>(manner);
}

void wait(int ms = 150) { juce::MessageManager::getInstance()->runDispatchLoopUntil(ms); }

int run(const juce::ArgumentList &args) {
  const juce::File here = juce::File::getCurrentWorkingDirectory();
  // what's remembered is in a folder: a new one each time, or the one given, for a second start
  const bool kept = args.containsOption("--home");
  const juce::File home = kept ? here.getChildFile(args.getValueForOption("--home"))
                               : juce::File::createTempFile("look");
  home.createDirectory();
  struct Gone {
    ~Gone() {
      if (!folder.getFullPathName().isEmpty()) folder.deleteRecursively();
    }
    juce::File folder;
  } gone{kept ? juce::File() : home};
  juce::PropertiesFile settings(home.getChildFile("look.settings"), {});
  player::Sound sound;
  sound.rig.load(juce::JSON::parse(here.getChildFile(args[0].text)), here);
  sound.team.anyPriority = args.containsOption("--any-priority");
  juce::AudioDeviceManager madeUpCards;
  player::CardManager realCards;
  const bool real = args.containsOption("--real-card");
  juce::AudioDeviceManager &cards = real ? realCards : madeUpCards;
  auto madeUp = std::make_unique<player::MadeUpCards>();
  player::MadeUpCards &card = *madeUp;
  madeUpCards.addAudioDeviceType(std::move(madeUp));
  for (const juce::ArgumentList::Argument &arg : args.arguments)
    if (arg.isLongOption("without")) player::MadeUpCard::gone.add(arg.getLongOptionValue());
  // someone who has played before
  if (args.containsOption("--card") && !args.containsOption("--first") &&
      settings.getXmlValue("sound card") == nullptr) {
    juce::XmlElement usual("DEVICESETUP");
    usual.setAttribute("deviceType", "Made up");
    for (const char *each : {"audioOutputDeviceName", "audioInputDeviceName"})
      usual.setAttribute(each, "One card");
    usual.setAttribute("audioDeviceRate", player::kRate);
    usual.setAttribute("audioDeviceBufferSize", 64);
    settings.setValue("sound card", &usual);
  }
  if (args.containsOption("--themes")) {
    const juce::Image any = player::themes().front().picture;
    player::themes().push_back({"Inverse", "Every colour turned round", inverse, any});
    player::themes().push_back({"Square", "Classic with square corners", square, any});
  }
  player::Main window(settings, sound, real || args.containsOption("--card") ? &cards : nullptr,
                      home.getChildFile("Solum Player"));
  if (const juce::String own = args.getValueForOption("--own-speakers"); own.isNotEmpty())
    window.howls = [own](const juce::String &in, const juce::String &out) {
      return in == own && out == own;
    };
  // no system windows: a menu's line, and a file, are the next ones given
  juce::StringArray picks, files;
  for (const juce::ArgumentList::Argument &arg : args.arguments) {
    if (arg.isLongOption("pick")) picks.add(arg.getLongOptionValue());
    if (arg.isLongOption("file")) files.add(arg.getLongOptionValue());
  }
  juce::StringArray menus;
  window.popped = [&](juce::PopupMenu menu, juce::Component &) {
    juce::String all;
    std::function<void()> does;
    const juce::String wanted = picks[0];
    for (juce::PopupMenu::MenuItemIterator item(menu, true); item.next();) {
      const juce::PopupMenu::Item &its = item.getItem();
      if (its.isSeparator) continue;
      all << (its.isEnabled ? "" : "-") << its.text << (its.isTicked ? "*" : "") << "|";
      if (its.text == wanted && its.isEnabled) does = its.action;
    }
    menus.add(all.dropLastCharacters(1));
    if (args.containsOption("--menus")) {  // the last one's picture
      const juce::File file = here.getChildFile(args.getValueForOption("--menus"));
      file.deleteFile();
      juce::FileOutputStream picture(file);
      juce::PNGImageFormat().writeImageToStream(drawn(menu, window.getLookAndFeel()), picture);
    }
    if (does == nullptr) return;
    picks.remove(0);
    does();
  };
  window.chosen = [&](const player::Desk::Wanted &,
                      std::function<void(const juce::Array<juce::File> &)> then) {
    if (files.isEmpty()) return;
    juce::Array<juce::File> all;  // several, with a | between
    for (const juce::String &each : juce::StringArray::fromTokens(files[0], "|", ""))
      all.add(here.getChildFile(each));
    files.remove(0);
    then(all);
  };
  const juce::StringArray takes =
      juce::StringArray::fromTokens(args.getValueForOption("--would-take"), ",", "");
  if (!takes.isEmpty())  // as it is, and in CPU saver
    window.timed = [&, all = takes](const player::Package &preset) {
      return (preset.state["quality"].toString() == "cpu saver" ? all[all.size() - 1] : all[0])
          .getDoubleValue();
    };
  const juce::StringArray size =
      juce::StringArray::fromTokens(args.getValueForOption("--size"), "x", "");
  if (size.size() == 2) window.setSize(size[0].getIntValue(), size[1].getIntValue());
  window.setVisible(true);
  if (args.containsOption("--inverse")) window.wear(inverse());
  if (args.containsOption("--theme"))
    window.wear(player::themeCalled(args.getValueForOption("--theme")).make());
  wait();
  bool left = false;
  juce::Array<juce::var> pointed;  // by each click: the block whose tile swells, or 0
  // in the order they're given
  for (const juce::ArgumentList::Argument &arg : args.arguments) {
    const juce::String what = arg.getLongOptionValue();
    if (arg.isLongOption("press") || arg.isLongOption("glimpse")) {
      auto *button = named<juce::Button>(window, what);
      if (button == nullptr)
        throw std::runtime_error("There's no button called " + what.toStdString());
      if (button->isEnabled()) button->triggerClick();
      wait(arg.isLongOption("press") ? 150 : 40);  // what slides is still on its way
    } else if (arg.isLongOption("double")) {
      // a double click: its two clicks, then what they make together
      auto *button = named<juce::Button>(window, what);
      if (button == nullptr)
        throw std::runtime_error("There's no button called " + what.toStdString());
      const juce::Point<float> at(5, 5);
      const juce::Time now = juce::Time::getCurrentTime();
      for (int click = 0; click < 2; click++) {
        button->triggerClick();
        wait();
      }
      static_cast<juce::Component *>(button)->mouseDoubleClick(
          {juce::Desktop::getInstance().getMainMouseSource(), at,
           juce::ModifierKeys::leftButtonModifier, 1, 0, 0, 0, 0, button, button, now, at, now, 2,
           false});
      wait();
    } else if (arg.isLongOption("menu")) {  // a right click
      auto *button = named<juce::Button>(window, what);
      if (button == nullptr)
        throw std::runtime_error("There's no button called " + what.toStdString());
      const juce::Point<float> at(5, 5);
      const juce::Time now = juce::Time::getCurrentTime();
      static_cast<juce::Component *>(button)->mouseDown(
          {juce::Desktop::getInstance().getMainMouseSource(), at,
           juce::ModifierKeys::rightButtonModifier, 1, 0, 0, 0, 0, button, button, now, at, now, 1,
           false});
      wait();
    } else if (arg.isLongOption("type")) {
      const juce::String name = what.upToFirstOccurrenceOf(":", false, false);
      auto *line = named<juce::TextEditor>(window, name);
      if (line == nullptr) throw std::runtime_error("There's no line called " + name.toStdString());
      line->setText(what.fromFirstOccurrenceOf(":", false, false), true);
      wait();
    } else if (arg.isLongOption("drag") || arg.isLongOption("drop")) {  // FILE:X,Y
      const juce::StringArray at =
          juce::StringArray::fromTokens(what.fromLastOccurrenceOf(":", false, false), ",", "");
      const juce::StringArray dragged{
          here.getChildFile(what.upToLastOccurrenceOf(":", false, false)).getFullPathName()};
      if (!window.isInterestedInFileDrag(dragged))
        throw std::runtime_error("The window doesn't want that file.");
      window.fileDragMove(dragged, at[0].getIntValue(), at[1].getIntValue());
      if (arg.isLongOption("drop"))
        window.filesDropped(dragged, at[0].getIntValue(), at[1].getIntValue());
      wait();
    } else if (arg.isLongOption("delete")) {  // from outside, and back to the window
      here.getChildFile(what).deleteRecursively();
      window.lookAgain();
      wait();
    } else if (arg.isLongOption("leave")) {
      window.leave([&] { left = true; });
      wait();
    } else if (arg.isLongOption("click") || arg.isLongOption("right-click")) {
      // X,Y in the window: what's there is given it
      const juce::Point<int> at(what.upToFirstOccurrenceOf(",", false, false).getIntValue(),
                                what.fromFirstOccurrenceOf(",", false, false).getIntValue());
      juce::Component *there = window.getComponentAt(at);
      if (there == nullptr) throw std::runtime_error("There's nothing at " + what.toStdString());
      const juce::Point<float> in = there->getLocalPoint(&window, at).toFloat();
      const juce::Time now = juce::Time::getCurrentTime();
      const juce::ModifierKeys keys = arg.isLongOption("click")
                                          ? juce::ModifierKeys::leftButtonModifier
                                          : juce::ModifierKeys::rightButtonModifier;
      const juce::MouseEvent e{juce::Desktop::getInstance().getMainMouseSource(),
                               in,
                               keys,
                               1,
                               0,
                               0,
                               0,
                               0,
                               there,
                               there,
                               now,
                               in,
                               now,
                               1,
                               false};
      there->mouseDown(e);
      pointed.add(window.pointedOut());
      there->mouseUp(e);
      wait();
    } else if (arg.isLongOption("slide") || arg.isLongOption("hold")) {
      // X,Y,ACROSS or X,Y,ACROSS,DOWN in the window; held, it isn't let go
      const juce::StringArray way = juce::StringArray::fromTokens(what, ",", "");
      const juce::Point<int> at(way[0].getIntValue(), way[1].getIntValue());
      juce::Component *there = window.getComponentAt(at);
      if (there == nullptr) throw std::runtime_error("There's nothing at " + what.toStdString());
      const juce::Point<float> in = there->getLocalPoint(&window, at).toFloat(),
                               to = in.translated(way[2].getFloatValue(), way[3].getFloatValue());
      const juce::Time now = juce::Time::getCurrentTime();
      const auto e = [&](juce::Point<float> where) {
        return juce::MouseEvent{juce::Desktop::getInstance().getMainMouseSource(),
                                where,
                                juce::ModifierKeys::leftButtonModifier,
                                1,
                                0,
                                0,
                                0,
                                0,
                                there,
                                there,
                                now,
                                in,
                                now,
                                1,
                                where != in};
      };
      there->mouseDown(e(in));
      there->mouseDrag(e(to));
      if (arg.isLongOption("slide")) there->mouseUp(e(to));
      wait(300);
    } else if (arg.isLongOption("hard")) {  // how many times harder the made-up card plays
      player::MadeUpCard::loud = what.getFloatValue();
    } else if (arg.isLongOption("guitar")) {
      // a WAV for the made-up card to play, before --use-card
      juce::MemoryBlock wav;
      here.getChildFile(what).loadFileAsData(wav);
      const std::vector<double> take = player::readWav(wav, 60).samples;
      player::MadeUpCard::take.assign(take.begin(), take.end());
    } else if (arg.isLongOption("play")) {  // for so many seconds, on the made-up card
      player::MadeUpCard::peak = player::MadeUpCard::rightPeak = 0;
      wait(juce::roundToInt(1000 * what.getDoubleValue()));
    } else if (arg.isLongOption("unplug") || arg.isLongOption("plug") ||
               arg.isLongOption("unplug-told")) {
      {
        const std::scoped_lock held(player::MadeUpCard::lock);
        if (arg.isLongOption("plug"))
          player::MadeUpCard::gone.removeString(what);
        else
          player::MadeUpCard::gone.add(what);
      }
      if (arg.isLongOption("unplug-told")) card.tell();
    } else if (arg.isLongOption("use-card")) {  // NAME:BUFFER[:RATE]
      const juce::StringArray how = juce::StringArray::fromTokens(what, ":", "");
      juce::AudioDeviceManager::AudioDeviceSetup setup = cards.getAudioDeviceSetup();
      setup.inputDeviceName = setup.outputDeviceName = how[0];
      setup.bufferSize = how[1].getIntValue();
      if (how.size() > 2) setup.sampleRate = how[2].getDoubleValue();
      if (const juce::String wrong = cards.setAudioDeviceSetup(setup, true); wrong.isNotEmpty())
        throw std::runtime_error(wrong.toStdString());
      wait();
    } else if (arg.isLongOption("load")) {
      // SHARE:SECONDS, as if the sound card had asked for them
      for (double samples =
               what.fromFirstOccurrenceOf(":", false, false).getDoubleValue() * player::kRate;
           samples > 0; samples -= 64) {
        sound.cores.next(player::Team::kHelpers);
        sound.load.add(what.getDoubleValue(), 64);
        sound.cores.add(what.getDoubleValue(), 64);
      }
      wait(250);
    } else if (arg.isLongOption("escape")) {
      window.keyPressed(juce::KeyPress(juce::KeyPress::escapeKey));
      wait(150);
    } else if (arg.isLongOption("key") || arg.isLongOption("hold-key")) {
      // as "ctrl + S"; held, it comes again and again
      const juce::KeyPress key = juce::KeyPress::createFromDescription(what);
      if (!key.isValid()) throw std::runtime_error("There's no key called " + what.toStdString());
      for (int k = arg.isLongOption("key") ? 1 : 3; k > 0; k--) window.keyPressed(key);
      window.keyStateChanged(false);
      wait();
    } else if (arg.isLongOption("save")) {
      window.keyPressed(juce::KeyPress('s', juce::ModifierKeys::commandModifier, 0));
      wait();
    } else if (arg.isLongOption("turn")) {
      const juce::String name = what.upToLastOccurrenceOf(":", false, false);
      auto *slider = named<juce::Slider>(window, name);
      if (slider == nullptr)
        throw std::runtime_error("There's no knob called " + name.toStdString());
      slider->setValue(what.fromLastOccurrenceOf(":", false, false).getDoubleValue(),
                       juce::sendNotificationSync);
      wait();
    } else if (arg.isLongOption("figure")) {  // NAME:WORDS, typed under a knob
      const juce::String name = what.upToFirstOccurrenceOf(":", false, false);
      auto *slider = named<juce::Slider>(window, name);
      auto *label = slider == nullptr ? named<juce::Label>(window, name) : nullptr;  // an EQ band's
      if (slider == nullptr && label == nullptr)
        throw std::runtime_error("There's no knob called " + name.toStdString());
      if (label != nullptr)
        label->setText(what.fromFirstOccurrenceOf(":", false, false), juce::sendNotificationSync);
      else
        for (juce::Component *each : slider->getParentComponent()->getChildren())
          if (auto *figure = dynamic_cast<juce::Label *>(each))
            figure->setText(what.fromFirstOccurrenceOf(":", false, false),
                            juce::sendNotificationSync);
      wait();
    }
  }
  if (args.containsOption("--then-inverse")) {
    window.wear(inverse());
    wait();
  }
  const float scale = args.containsOption("--sharp") ? 2.0f : 1.0f;
  juce::File picture = juce::File::getCurrentWorkingDirectory().getChildFile(args[1].text);
  picture.deleteFile();
  juce::FileOutputStream out(picture);
  if (!out.openedOk() ||
      !juce::PNGImageFormat().writeImageToStream(
          window.createComponentSnapshot(window.getLocalBounds(), true, scale), out))
    throw std::runtime_error("The picture can't be written.");
  juce::Array<juce::var> parts;
  list(window, window, parts);
  auto *said = new juce::DynamicObject();
  said->setProperty("parts", parts);
  said->setProperty("rig", sound.rig.state().state);
  juce::Array<juce::var> heard;
  juce::Array<juce::var> called;
  for (const player::Entry &each : sound.rig.blocks()) {
    heard.add((each.global ? "global " : "") + each.name);
    called.add(sound.rig.nameOf(each));
  }
  said->setProperty("heard", heard);
  said->setProperty("called", called);  // on their tiles
  said->setProperty("menus", menus);
  said->setProperty("left", left);
  auto *load = new juce::DynamicObject();
  load->setProperty("warning", window.status().warning());
  load->setProperty("break-ups", window.status().breakUps());
  load->setProperty("too much", sound.load.tooMuch());
  load->setProperty("cores", sound.cores.choice.load());
  load->setProperty("using", args.containsOption("--card")
                                 ? sound.cores.now()
                                 : sound.cores.next(player::Team::kHelpers));
  load->setProperty("card", window.status().card());
  load->setProperty("shown", window.status().cores());
  load->setProperty("refused", window.status().refused());
  load->setProperty("ready", sound.team.ready());
  load->setProperty("now", sound.load.now());
  load->setProperty("buffer", sound.buffer());
  load->setProperty("peak", player::MadeUpCard::peak.load());
  load->setProperty("right peak", player::MadeUpCard::rightPeak.load());
  said->setProperty("load", load);
  said->setProperty("pointed", pointed);
  auto *levels = new juce::DynamicObject();
  const player::Meters &meters = window.meters();
  levels->setProperty("guitar", meters.guitar.highest());
  levels->setProperty("guitar clips", meters.guitar.clips());
  levels->setProperty("out", meters.out.highest());
  levels->setProperty("out clips", meters.out.clips());
  const char *const whose[] = {"", "amp ", "cab "};
  for (size_t k = 0; k < meters.blocks.size(); k++) {
    const player::Meters::Levels &its = meters.blocks[k];
    const juce::String of = whose[k];
    const double trim = sound.rig.trimmed(sound.rig.watched(k));  // as its bars have it
    levels->setProperty(of + "in", trim * its.in.peak.highest());
    levels->setProperty(of + "after", its.after.peak.highest());
    levels->setProperty(of + "in loud", trim * its.in.loud.volts());
    levels->setProperty(of + "after loud", its.after.loud.volts());
    levels->setProperty(of + "most", sound.rig.most(sound.rig.watched(k)));
  }
  levels->setProperty("figure", window.out().figure());
  said->setProperty("levels", levels);
  said->setProperty("global eq", window.globalEq().state());
  said->setProperty("tuner", window.tuner().state());
  if (args.containsOption("--views")) {  // what the scope and the spectrum draw
    const auto all = [](const auto &of) {
      juce::Array<juce::var> list;
      for (const float each : of) list.add(juce::roundToInt(1e4 * each) / 1e4);
      return list;
    };
    const auto what = [](const player::View &view) {
      auto *its = new juce::DynamicObject();
      its->setProperty("open", view.isOpen());
      its->setProperty("high", view.getHeight());
      its->setProperty("main", view.seen().main);
      its->setProperty("says", view.seen().says);
      its->setProperty("lines", view.seen().after == nullptr ? 0
                                : view.seen().in == nullptr  ? 1
                                                             : 2);
      return its;
    };
    const player::Scope &scope = window.views().scope();
    const player::SpectrumView &spectrum = window.views().spectrum();
    auto *first = what(scope), *second = what(spectrum), *both = new juce::DynamicObject();
    first->setProperty("in", all(scope.in()));
    first->setProperty("after", all(scope.after()));
    first->setProperty("each", scope.each());
    first->setProperty("written", player::Scope::say(scope.each(), scope.seen().main));
    second->setProperty("after", all(spectrum.after().now()));
    second->setProperty("held", all(spectrum.after().held()));
    second->setProperty("peaks", spectrum.peaks());
    second->setProperty("wide", spectrum.wide());
    both->setProperty("scope", first);
    both->setProperty("spectrum", second);
    const player::Chain::Heard &tapes = sound.rig.chain.heard;
    juce::Array<juce::var> taped{tapes.guitarTaped.load(), tapes.outTaped.load()};
    for (const auto &each : tapes.blocks) taped.add(each.taped.load());
    both->setProperty("taped", taped);
    said->setProperty("views", both);
  }
  std::cout << juce::JSON::toString(juce::var(said)) << "\n";
  return 0;
}

}  // namespace

int main(int argc, char **argv) {
  const juce::ScopedJuceInitialiser_GUI gui;
  juce::StringArray given;
  for (int k = 1; k < argc; k++) given.add(juce::String::fromUTF8(argv[k]));
  const juce::ArgumentList args(argv[0], given);
  try {
    if (args.size() < 2)
      throw std::runtime_error(
          "usage: solum-player-look RIG.json OUT.png [--size=WxH] [--sharp] [--home=FOLDER]\n"
          "       --theme=NAME: in that theme; --inverse: in a theme with every colour turned "
          "round; --then-inverse: put on once the rest is done; --themes: two made-up ones to "
          "pick\n"
          "       and in the order given: --press=NAME --glimpse=NAME (the picture's taken before "
          "what it moves has arrived) --turn=NAME:PLACE --figure=NAME:WORDS --type=LINE:WORDS "
          "--menu=NAME --double=NAME --click=X,Y --right-click=X,Y --slide=X,Y,ACROSS[,DOWN] "
          "--hold=X,Y,ACROSS[,DOWN] --save --leave\n"
          "       --card: on a made-up sound card (with --first, as the very first time), with "
          "--any-priority on several cores all the same, then --guitar=FILE.wav, --hard=TIMES, "
          "--play=SECONDS, --use-card=NAME:BUFFER[:RATE],\n"
          "       --real-card: on this computer's own, which starts as the very first time does, "
          "silent\n"
          "       --unplug=NAME, --plug=NAME, --unplug-told=NAME as a Mac tells of it; "
          "--without=NAME: it isn't there at the start\n"
          "       --views: what the scope and the spectrum draw; --load=SHARE:SECONDS; "
          "--would-take=SHARE,INSAVER is what any preset would\n"
          "       --drag=FILE:X,Y --drop=FILE:X,Y --delete=FILE --escape; --own-speakers=CARD is a "
          "computer's own microphone and speakers; --pick=LINE and --file=FILE answer the next "
          "menu\n"
          "       and the next file asked for");
    return run(args);
  } catch (const std::exception &why) {
    std::cerr << "solum-player-look: " << why.what() << "\n";
    return 1;
  }
}
