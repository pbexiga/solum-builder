#include "computer.h"

#include <algorithm>
#include <set>

#if JUCE_LINUX
#include <sched.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
#endif

namespace player {

#if JUCE_LINUX

namespace {

constexpr int kPriority = 20;       // the most rtkit gives
constexpr rlim_t kUnbroken = 200000;  // microseconds without a rest, which rtkit wants promised

// The files there are made up as they're read, and have no size.
juce::String read(const juce::String &path) {
  juce::FileInputStream in{juce::File(path)};
  return in.openedOk() ? in.readEntireStreamAsString() : juce::String();
}

// "0-3,8" has 2 in it.
bool has(const juce::String &list, int cpu) {
  for (const juce::String &each : juce::StringArray::fromTokens(list, ",", "")) {
    const int first = each.getIntValue();
    const int last = each.containsChar('-') ? each.fromFirstOccurrenceOf("-", false, false).getIntValue() : first;
    if (cpu >= first && cpu <= last) return true;
  }
  return false;
}

}  // namespace

int realCores() {
  static const int found = [] {
    const juce::String quick = read("/sys/devices/cpu_core/cpus").trim();  // only where there are two kinds
    std::set<juce::String> cores;
    for (int cpu = 0; cpu < juce::SystemStats::getNumCpus(); cpu++) {
      const juce::String its = read("/sys/devices/system/cpu/cpu" + juce::String(cpu) + "/topology/thread_siblings_list").trim();
      if (its.isNotEmpty() && (quick.isEmpty() || has(quick, cpu))) cores.insert(its);
    }
    return cores.empty() ? juce::SystemStats::getNumPhysicalCpus() : static_cast<int>(cores.size());
  }();
  return found;
}

// Where the person may, by the system's limits; otherwise by asking rtkit, as PipeWire does.
bool becomeRealtime() {
  sched_param priority{};
  priority.sched_priority = kPriority;
  if (sched_setscheduler(0, SCHED_RR | SCHED_RESET_ON_FORK, &priority) == 0) return true;
  rlimit limit{};
  getrlimit(RLIMIT_RTTIME, &limit);
  if (limit.rlim_max > kUnbroken || limit.rlim_cur > kUnbroken) {
    limit = {kUnbroken, kUnbroken};
    setrlimit(RLIMIT_RTTIME, &limit);
  }
  juce::ChildProcess ask;
  if (!ask.start(juce::StringArray{"busctl", "call", "--timeout=2", "org.freedesktop.RealtimeKit1", "/org/freedesktop/RealtimeKit1",
                                   "org.freedesktop.RealtimeKit1", "MakeThreadRealtimeWithPID", "ttu", juce::String(getpid()),
                                   juce::String(static_cast<juce::int64>(syscall(SYS_gettid))), juce::String(kPriority)}) ||
      !ask.waitForProcessToFinish(3000))
    return false;
  const int now = sched_getscheduler(0) & ~SCHED_RESET_ON_FORK;  // what became of it, whatever it said
  return now == SCHED_RR || now == SCHED_FIFO;
}

Computer::Use Computer::look() {
  Use out;
  const juce::StringArray times = juce::StringArray::fromTokens(read("/proc/stat").upToFirstOccurrenceOf("\n", false, false), " ", "");
  double total = 0, idle = 0;
  int at = 0;
  for (const juce::String &each : times) {
    if (each.isEmpty() || each == "cpu") continue;
    // user, nice, system, idle, waiting for a disk, ..., and from the ninth on what's in the first two already
    if (at < 8) total += each.getDoubleValue();
    if (at == 3 || at == 4) idle += each.getDoubleValue();
    at++;
  }
  const juce::StringArray memory = juce::StringArray::fromLines(read("/proc/meminfo"));
  const auto gigabytes = [&](const char *what) {
    for (const juce::String &line : memory)
      if (line.startsWith(what)) return line.fromFirstOccurrenceOf(":", false, false).trim().getDoubleValue() / (1024 * 1024);
    return 0.0;
  };
  const double busy = total - idle;
  if (total > total_ && total_ > 0) out.cpu = std::clamp((busy - busy_) / (total - total_), 0.0, 1.0);
  busy_ = busy;
  total_ = total;
  out.all = gigabytes("MemTotal");
  out.used = out.all - gigabytes("MemAvailable");
  out.known = total > 0 && out.all > 0;
  return out;
}

#else

// The Mac's are still to be written: until then it plays on one core, and shows nothing of the rest.
int realCores() { return juce::SystemStats::getNumPhysicalCpus(); }
bool becomeRealtime() { return false; }
Computer::Use Computer::look() { return {}; }

#endif

}  // namespace player
