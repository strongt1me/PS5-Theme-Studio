"""build/apply_creator_patches.py, patches 18, 19 and 22: a new payload takes over from the module that runs in the
ShellUI. The functions are C++ (ASK_FUNCS, SWAP_FUNCS): they are compiled here and talk to a stand-in for the module's
server, with the time running twenty times as fast. Needs a C++ compiler on the PATH of a Unix; without one only the
texts are checked."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
import apply_creator_patches as acp  # noqa: E402
import creator_notify_texts as nt  # noqa: E402

CXX = next((c for c in ("g++", "clang++") if shutil.which(c)), None) if os.name == "posix" else None

HARNESS = r"""
#include <arpa/inet.h>
#include <atomic>
#include <cerrno>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <netinet/in.h>
#include <poll.h>
#include <string>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <thread>
#include <unistd.h>
#include <vector>

static int kPort = 0;
static const char *kLog = "takeover-test.log";
static std::string g_log;
static void logf(const char *fmt, ...) {
  char line[400];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(line, sizeof(line), fmt, ap);
  va_end(ap);
  g_log += std::string(line) + "\n";
}
static int g_told = 0;
static void notify(const char *text) { ++g_told; g_log += std::string("NOTIFY ") + text + "\n"; }
static std::atomic<bool> g_newer{false}, g_foreign{false};
static bool g_newer_later = false;
static void wait_still_home() { if (g_newer_later) g_newer = true; }
static std::atomic<int> g_shellui{100};
static pid_t onion_find_pid(const char *) { return g_shellui; }
static long real_ms() { timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000L + t.tv_nsec / 1000000; }
static time_t fast_time(void *) { return (time_t)(real_ms() / 50); } /* a second is 50 ms here */
static int fast_usleep(unsigned us) { return usleep(us / 20); }
#define usleep fast_usleep
#define time fast_time
@@FUNCS@@
#undef usleep
#undef time
static std::atomic<int> g_pending{0};
static int g_injections = 0;
bool still_the_watcher() { return !g_newer; }
const char *foreign_payload() { return g_foreign ? "another HEN" : nullptr; }
int themes_to_install() { return g_pending; }
int zt_injections(pid_t) { return g_injections; }

static std::string request(int c) {
  char buf[400] = {};
  recv(c, buf, sizeof(buf) - 1, 0);
  return buf;
}
static void answer(int c, const std::string &body) {
  const std::string a = "HTTP/1.0 200 OK\r\n\r\n" + body;
  send(c, a.data(), a.size(), MSG_NOSIGNAL);
}
/* the module's server: one request after the other, until it was told to quit; quit_ms: how long that takes */
static void module(int s, int quit_ms) {
  for (;;) {
    const int c = accept(s, nullptr, nullptr);
    if (c < 0)
      return;
    const std::string r = request(c);
    const bool quit = r.find("/quit") != std::string::npos;
    if (quit)
      usleep(quit_ms * 1000);
    answer(c, quit ? "bye 9" : "ZhiThemes 1.0.14");
    close(c);
    if (quit)
      break;
  }
  close(s); /* its port is closed: the module has left */
}
/* the way a connection is broken: a reset, or an end without a word */
static void break_off(int s, int count, bool reset) {
  for (int i = 0; i < count; ++i) {
    const int c = accept(s, nullptr, nullptr);
    request(c);
    const linger l = {1, 0};
    if (reset)
      setsockopt(c, SOL_SOCKET, SO_LINGER, &l, sizeof(l));
    close(c);
  }
}
static int caller(const sockaddr_in &a) {
  const int c = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0);
  (void)!connect(c, (const sockaddr *)&a, sizeof(a));
  return c;
}
static void write_log(const char *text) {
  FILE *f = fopen(kLog, "wb");
  fputs(text, f);
  fclose(f);
}

int main(int argc, char **argv) {
  const std::string mode = argc > 1 ? argv[1] : "";
  const int s = socket(AF_INET, SOCK_STREAM, 0);
  sockaddr_in a = {};
  a.sin_family = AF_INET;
  a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  bind(s, (sockaddr *)&a, sizeof(a));
  socklen_t l = sizeof(a);
  getsockname(s, (sockaddr *)&a, &l);
  kPort = ntohs(a.sin_port);
  std::thread t;
  std::vector<int> others;
  if (mode == "restarting" || mode == "gone for good" || mode == "newer restarting") { /* the ShellUI */
    g_shellui = 0;
    if (mode != "gone for good")
      t = std::thread([mode] { usleep(1000 * 1000); (mode == "restarting" ? (void)(g_shellui = 200) : (void)(g_newer = true)); });
    const long from = real_ms();
    const pid_t pid = zt_wait_shellui();
    printf("pid %d seconds %ld\n", (int)pid, (real_ms() - from) / 50);
    if (t.joinable())
      t.join();
    return 0;
  }
  const bool closed = mode == "none" || mode == "left" || mode == "starting" || mode == "installing" ||
                      mode == "port again" || mode == "hung start";
  if (!closed)
    listen(s, 4); /* as the module does */
  if (mode == "none" || mode == "left" || mode == "hung start")
    close(s);
  if (closed && mode != "none") {
    g_injections = 1;
    write_log(mode == "left" ? "[boot] ---- module main\nx\n[boot] running\nzhithemes: unloaded, 9 of 9 hooks reverted\n"
              : mode == "port again"
                  ? "[boot] ---- module main\nweb: theme editor on port 4444\n[boot] running\n"
                  : "[boot] ---- module main\nzhithemes: unloaded, 9 of 9\n[boot] ---- module main\n[boot] js: storage\n");
  }
  if (mode == "port again") /* its server broke off and opens the port again after a second */
    t = std::thread([s] { usleep(75 * 1000); listen(s, 4); module(s, 0); });
  if (mode == "installing") { /* two themes, 30 s each; the port opens 10 s after the second one */
    g_pending = 2;
    t = std::thread([s] {
      usleep(1500 * 1000);
      g_pending = 1;
      usleep(1500 * 1000);
      g_pending = 0;
      usleep(500 * 1000);
      listen(s, 4);
      module(s, 0);
    });
  }
  if (mode == "newer while still") {
    g_newer_later = true;
    t = std::thread([s] { const int c = accept(s, nullptr, nullptr); request(c); answer(c, "ZhiThemes 1.0.14"); close(c); close(s); });
  }
  if (mode == "starting") { /* 60 s for the themes of the Install folder, then its port opens */
    g_pending = 2;
    t = std::thread([s] { usleep(3000 * 1000); listen(s, 4); module(s, 0); });
  }
  if (mode == "normal") t = std::thread(module, s, 0);
  if (mode == "slow") t = std::thread(module, s, 500);       /* 10 s */
  if (mode == "very slow") t = std::thread(module, s, 2000); /* 40 s: an install ends first */
  if (mode == "onion")
    t = std::thread([s] {
      for (int i = 0; i < 2; ++i) {
        const int c = accept(s, nullptr, nullptr);
        answer(c, request(c).find("/quit") != std::string::npos ? "not found" : "OnionHEN");
        close(c);
      }
    });
  if (mode == "gone")
    t = std::thread([s] {
      int c = accept(s, nullptr, nullptr);
      request(c);
      answer(c, "ZhiThemes 1.0.14");
      close(c);
      c = accept(s, nullptr, nullptr);
      request(c);
      close(s);
      close(c);
    });
  if (mode == "reset") t = std::thread([s] { break_off(s, 25, true); module(s, 0); });
  if (mode == "mute") t = std::thread([s] { break_off(s, 20, false); close(s); });
  if (mode == "stays") /* it answers, and hangs up when it is told to leave */
    t = std::thread([s] {
      for (;;) {
        const int c = accept(s, nullptr, nullptr);
        if (c < 0)
          return;
        if (request(c).find("/quit") == std::string::npos)
          answer(c, "ZhiThemes 1.0.14");
        close(c);
      }
    });
  if (mode == "upload" || mode == "full") {
    /* an upload of 50 s: the first question waits in the queue behind it; full: others wait there already, so many that
       a new connection gets no answer at all */
    others.push_back(caller(a));
    usleep(20 * 1000);
    const int up = accept(s, nullptr, nullptr);
    for (int i = 0; i < (mode == "full" ? 9 : 0); ++i)
      others.push_back(caller(a));
    t = std::thread([s, up, &others] {
      usleep(2500 * 1000);
      close(up);
      for (int c : others)
        close(c);
      module(s, 0);
    });
  }
  if (mode == "newer before") g_newer = true;
  if (mode == "newer") t = std::thread([] { usleep(800 * 1000); g_newer = true; });
  if (mode == "foreign") t = std::thread([] { usleep(800 * 1000); g_foreign = true; });
  if (mode == "one look") {
    bool busy = false;
    const std::string v = zt_module_version(&busy);
    printf("version '%s' busy %d told %d\n", v.c_str(), busy, g_told);
    return 0;
  }
  /* as main() does it */
  bool ok = false;
  int rounds = 0;
  const long t0 = real_ms();
  while (!(ok = replace_running_module()) && zt_module_waited && still_the_watcher() && !foreign_payload() && rounds < 20)
    ++rounds;
  if (mode == "stays")
    shutdown(s, SHUT_RDWR);
  if (t.joinable())
    t.join();
  printf("ok %d waited %d rounds %d told %d seconds %ld\n%s", ok, zt_module_waited, rounds, g_told, (real_ms() - t0) / 50, g_log.c_str());
  return 0;
}
"""


class Texts(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "build", "apply_creator_patches.py"), encoding="utf-8") as f:
            self.src = f.read()

    def test_the_other_hen_is_looked_for_right_before_the_module_goes_in(self):
        for when in ("start", "restart"):
            self.assertRegex(self.src, r'if \(refuse_foreign\("%s"\)\) /\* PS5 Theme Studio' % when)

    def test_the_restarted_shellui_is_waited_for(self):
        self.assertEqual(self.src.count("shellui = zt_wait_shellui();"), 3)     # at the start, after a wait, while it starts

    def test_an_injection_of_a_payload_left_alone_ends_first(self):
        self.assertIn("  if (zt_left_alone) /* PS5 Theme Studio", self.src)
        self.assertIn("  zt_left_alone = true;\n  return false;", acp.WATCHER_FUNCS)

    def test_a_closed_connection_does_not_end_the_payload(self):
        self.assertIn("signal(SIGPIPE, SIG_IGN);", self.src)
        self.assertIn("send(fd, req, n, MSG_NOSIGNAL)", acp.ASK_FUNCS)

    def test_the_notification_is_translated(self):
        text = re.search(r'notify\("(.*?)\\n"\s+"(.*?)"\);', acp.ASK_FUNCS)
        text = text.group(1) + "\n" + text.group(2)
        self.assertTrue(text.startswith("ZhiThemes is still busy"), text)
        for lang, start in ((4, "PS5 Theme Studio ist noch"), (5, "PS5 Theme Studio è"), (3, "PS5 Theme Studio sigue"),
                            (2, "PS5 Theme Studio est"), (1, "PS5 Theme Studio is still")):
            self.assertTrue(nt.translate(text, lang)[0].startswith(start), nt.translate(text, lang)[0])


@unittest.skipUnless(CXX, "no C++ compiler for Unix code on this PC")
class Takeover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ztc-takeover-")
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        funcs = acp.ASK_FUNCS + acp.SWAP_FUNCS
        for old, new in (("timeval tv = {3, 0};", "timeval tv = {0, 150000};"), ("poll(&p, 1, 1000)", "poll(&p, 1, 50)")):
            assert funcs.count(old) == 1, old
            funcs = funcs.replace(old, new)
        path = os.path.join(cls.tmp, "t.cpp")
        with open(path, "w", encoding="utf-8") as f:
            f.write(HARNESS.replace("@@FUNCS@@", funcs))
        cls.exe = os.path.join(cls.tmp, "t")
        r = subprocess.run([CXX, "-std=c++20", "-Wall", "-Wextra", "-Werror", "-O1", "-o", cls.exe, path, "-lpthread"],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-3000:]

    def run_mode(self, mode):
        r = subprocess.run([self.exe, mode], capture_output=True, text=True, timeout=60, cwd=self.tmp)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def seconds(self, out):
        return int(re.search(r"seconds (\d+)", out).group(1))

    def test_no_module(self):
        for mode in ("none", "left"):
            out = self.run_mode(mode)
            self.assertIn("ok 1 waited 0 rounds 0 told 0", out)
            self.assertIn("no module answering", out)
            self.assertLess(self.seconds(out), 4)

    def test_a_module_that_leaves_at_once(self):
        self.assertIn("ok 1 waited 0 rounds 0 told 0", self.run_mode("normal"))

    def test_a_module_whose_video_takes_ten_seconds_to_end(self):
        out = self.run_mode("slow")
        self.assertIn("ok 1 waited 0 rounds 0 told 0", out)
        self.assertIn("quit -> 'bye 9'", out)

    def test_after_a_long_quit_everything_is_looked_at_again(self):
        out = self.run_mode("very slow")
        self.assertIn("ok 1 waited 0 rounds 1 told 0", out)
        self.assertIn("quit -> 'bye 9' (4", out)
        self.assertIn("no module answering", out)

    def test_an_upload_is_waited_for(self):
        for mode in ("upload", "full"):
            out = self.run_mode(mode)
            self.assertIn("ok 1 waited 0 rounds 1 told 1", out, mode)
            self.assertIn("is busy with another request", out)
            self.assertNotIn("no module answering", out)
            self.assertGreater(self.seconds(out), 40)

    def test_a_broken_connection_is_not_taken_for_none(self):
        out = self.run_mode("reset")
        self.assertIn("ok 1 waited 0 rounds 1 told 1", out)
        self.assertNotIn("no module answering", out)

    def test_something_else_on_the_port(self):
        out = self.run_mode("mute")
        self.assertIn("ok 1 waited 0", out)
        self.assertIn("none of our modules does that", out)

    def test_the_wait_ends_for_a_newer_payload_or_another_hen(self):
        for mode in ("newer", "foreign"):
            out = self.run_mode(mode)
            self.assertIn("ok 0 waited 1 rounds 0 told 1", out, mode)
            self.assertNotIn("quit ->", out)
            self.assertLess(self.seconds(out), 30)

    def test_a_payload_that_is_not_the_newest_leaves_the_module_alone(self):
        for mode in ("newer before", "newer while still"):
            out = self.run_mode(mode)
            self.assertIn("ok 0 waited 1 rounds 0 told 0", out, mode)
            self.assertNotIn("quit ->", out)

    def test_the_shellui_restarts_meanwhile(self):
        self.assertRegex(self.run_mode("restarting"), r"pid 200 seconds (19|2\d)")
        self.assertRegex(self.run_mode("newer restarting"), r"pid 0 seconds (19|2\d)")
        self.assertRegex(self.run_mode("gone for good"), r"pid 0 seconds 1[12]\d")

    def test_one_look_does_not_wait(self):
        self.assertIn("version '' busy 1 told 0", self.run_mode("one look"))

    def test_an_old_onionhen_theme_cannot_leave(self):
        self.assertIn("ok 0 waited 0", self.run_mode("onion"))
        self.assertIn("ok 0 waited 0 rounds 2", self.run_mode("stays"))

    def test_gone_without_a_word(self):
        out = self.run_mode("gone")
        self.assertIn("ok 1 waited 0 rounds 1", out)
        self.assertIn("(no answer)", out)

    def test_a_module_that_is_still_starting(self):
        out = self.run_mode("starting")
        self.assertIn("ok 1 waited 0 rounds 1 told 1", out)
        self.assertIn("does not answer yet", out)
        self.assertIn("quit -> 'bye 9'", out)
        # the last theme of the Install folder is done: its port opens a moment later
        out = self.run_mode("installing")
        self.assertIn("ok 1 waited 0 rounds 1 told 1", out)
        self.assertIn("quit -> 'bye 9'", out)
        self.assertNotIn("no module answering", out)
        # it runs, and opens its port again after a fault
        out = self.run_mode("port again")
        self.assertIn("quit -> 'bye 9'", out)
        self.assertNotIn("no module answering", out)
        # its start hangs, and no theme is in the Install folder: 20 s, then it counts as none
        out = self.run_mode("hung start")
        self.assertIn("ok 1 waited 0 rounds 1 told 1", out)
        self.assertTrue(18 <= self.seconds(out) <= 30, out)


if __name__ == "__main__":
    unittest.main()
