#include "computer.h"

#include <algorithm>
#include <set>

#if JUCE_LINUX
#include <sched.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
#elif JUCE_MAC
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <os/workgroup.h>
#include <pthread.h>
#include <sys/sysctl.h>
#endif

namespace player {

double Computer::share(double busy, double total) {
  const double out =
      total > total_ && total_ > 0 ? std::clamp((busy - busy_) / (total - total_), 0.0, 1.0) : 0;
  busy_ = busy;
  total_ = total;
  return out;
}

#if JUCE_LINUX

namespace {

constexpr int kPriority = 20;  // the most rtkit gives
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
    const int last = each.containsChar('-')
                         ? each.fromFirstOccurrenceOf("-", false, false).getIntValue()
                         : first;
    if (cpu >= first && cpu <= last) return true;
  }
  return false;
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
  if (!ask.start(juce::StringArray{"busctl", "call", "--timeout=2", "org.freedesktop.RealtimeKit1",
                                   "/org/freedesktop/RealtimeKit1", "org.freedesktop.RealtimeKit1",
                                   "MakeThreadRealtimeWithPID", "ttu", juce::String(getpid()),
                                   juce::String(static_cast<juce::int64>(syscall(SYS_gettid))),
                                   juce::String(kPriority)}) ||
      !ask.waitForProcessToFinish(3000))
    return false;
  // what became of it, whatever it said
  const int now = sched_getscheduler(0) & ~SCHED_RESET_ON_FORK;
  return now == SCHED_RR || now == SCHED_FIFO;
}

}  // namespace

struct Realtime::Joined {};
Realtime::Realtime(const Pace &) : given_(becomeRealtime()) {}
Realtime::~Realtime() = default;

int realCores() {
  static const int found = [] {
    // only where there are two kinds
    const juce::String quick = read("/sys/devices/cpu_core/cpus").trim();
    std::set<juce::String> cores;
    for (int cpu = 0; cpu < juce::SystemStats::getNumCpus(); cpu++) {
      const juce::String its =
          read("/sys/devices/system/cpu/cpu" + juce::String(cpu) + "/topology/thread_siblings_list")
              .trim();
      if (its.isNotEmpty() && (quick.isEmpty() || has(quick, cpu))) cores.insert(its);
    }
    return cores.empty() ? juce::SystemStats::getNumPhysicalCpus() : static_cast<int>(cores.size());
  }();
  return found;
}

Computer::Use Computer::look() {
  Use out;
  const juce::StringArray times = juce::StringArray::fromTokens(
      read("/proc/stat").upToFirstOccurrenceOf("\n", false, false), " ", "");
  double total = 0, idle = 0;
  int at = 0;
  for (const juce::String &each : times) {
    if (each.isEmpty() || each == "cpu") continue;
    // user, nice, system, idle, waiting for a disk, ..., and from the ninth on what's in the first
    // two already
    if (at < 8) total += each.getDoubleValue();
    if (at == 3 || at == 4) idle += each.getDoubleValue();
    at++;
  }
  const juce::StringArray memory = juce::StringArray::fromLines(read("/proc/meminfo"));
  const auto gigabytes = [&](const char *what) {
    for (const juce::String &line : memory)
      if (line.startsWith(what))
        return line.fromFirstOccurrenceOf(":", false, false).trim().getDoubleValue() /
               (1024 * 1024);
    return 0.0;
  };
  out.cpu = share(total - idle, total);
  out.all = gigabytes("MemTotal");
  out.used = out.all - gigabytes("MemAvailable");
  out.known = total > 0 && out.all > 0;
  return out;
}

#elif JUCE_MAC

namespace {

// 0 when this Mac hasn't got it.
template <typename Number>
Number says(const char *name) {
  Number out = 0;
  size_t size = sizeof out;
  return sysctlbyname(name, &out, &size, nullptr, 0) == 0 ? out : 0;
}

// What macOS calls time-constraint: up to a whole buffer's work in every buffer, as Core Audio's
// own.
bool becomeRealtime(const Pace &pace) {
  if (pace.buffer < 1 || pace.rate <= 0) return false;
  mach_timebase_info_data_t base{};
  mach_timebase_info(&base);
  const auto lasts = static_cast<uint32_t>(1e9 * pace.buffer / pace.rate * base.denom / base.numer);
  thread_time_constraint_policy_data_t policy{};
  policy.computation = policy.constraint = lasts;
  policy.preemptible = 1;
  return thread_policy_set(pthread_mach_thread_np(pthread_self()), THREAD_TIME_CONSTRAINT_POLICY,
                           reinterpret_cast<thread_policy_t>(&policy),
                           THREAD_TIME_CONSTRAINT_POLICY_COUNT) == KERN_SUCCESS;
}

}  // namespace

// JUCE's own token doesn't say when joining failed.
struct Realtime::Joined {
  explicit Joined(const std::shared_ptr<void> &group) : group_(group) {
    in = group_ != nullptr && os_workgroup_join(its(), &token_) == 0;
  }
  ~Joined() {
    if (in) os_workgroup_leave(its(), &token_);
  }
  bool in = false;

 private:
  os_workgroup_t its() const { return static_cast<os_workgroup_t>(group_.get()); }
  std::shared_ptr<void> group_;
  os_workgroup_join_token_s token_{};
};

Realtime::Realtime(const Pace &pace) {
  if (!becomeRealtime(pace)) return;
  joined_ = std::make_unique<Joined>(pace.group);
  given_ = joined_->in;
}
Realtime::~Realtime() = default;

int realCores() {
  // Apple's own processors have it
  static const int quick = says<int>("hw.perflevel0.physicalcpu");
  return quick > 0 ? quick : juce::SystemStats::getNumPhysicalCpus();
}

Computer::Use Computer::look() {
  static const mach_port_t host = mach_host_self();
  Use out;
  host_cpu_load_info_data_t times{};
  mach_msg_type_number_t size = HOST_CPU_LOAD_INFO_COUNT;
  if (host_statistics(host, HOST_CPU_LOAD_INFO, reinterpret_cast<host_info_t>(&times), &size) !=
      KERN_SUCCESS)
    return out;
  vm_statistics64_data_t memory{};
  size = HOST_VM_INFO64_COUNT;
  if (host_statistics64(host, HOST_VM_INFO64, reinterpret_cast<host_info64_t>(&memory), &size) !=
      KERN_SUCCESS)
    return out;
  double total = 0;
  for (const natural_t each : times.cpu_ticks) total += each;
  out.cpu = share(total - times.cpu_ticks[CPU_STATE_IDLE], total);
  // Activity Monitor's Memory Used: the programs' own, the system's, and what's compressed
  const double pages = static_cast<double>(memory.internal_page_count) - memory.purgeable_count +
                       memory.wire_count + memory.compressor_page_count;
  constexpr double gigabyte = 1024.0 * 1024 * 1024;
  out.used = pages * static_cast<double>(vm_kernel_page_size) / gigabyte;
  out.all = static_cast<double>(says<uint64_t>("hw.memsize")) / gigabyte;
  out.known = total > 0 && out.all > 0;
  return out;
}

#endif

}  // namespace player
