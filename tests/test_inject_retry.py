"""build/apply_creator_patches.py, patch 14: the payload's second try when the module does not go into the ShellUI.
The function is C++ (RETRY_FUNCS): it is compiled here against stand-ins for the console and run through every case.
Needs a C++ compiler on the PATH of a Unix (the Linux run of the checks has one; MinGW on Windows has no pread);
without one only the texts are checked."""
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
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

static const char *kLog = "retry-test.log";
static const char *zt_inject_step = "";

/* the console: what each try does, and what is true while the payload waits */
static std::string step1, step2, version_now, boot_line, foreign_now;
static int tries = 0, counted = 0, slept = 0;
static bool newer_watcher = false, newer_later = false, newer_browser = false, browser_ok = true, cut_log = false;
static pid_t pid_now = 100;

static void add_log(const std::string &text, const char *mode = "ab") {
  FILE *f = fopen(kLog, mode);
  fwrite(text.data(), 1, text.size(), f);
  fclose(f);
}
static void logf(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  vprintf(fmt, ap);
  va_end(ap);
  printf("\n");
}
static int count_injection(pid_t) { return ++counted; }
static int inject(pid_t) {
  const std::string &step = ++tries == 1 ? step1 : step2;
  zt_inject_step = step.c_str();
  return step.empty() ? count_injection(0) : 0;
}
static bool still_the_watcher() { return !newer_watcher; }
static bool wait_browser_closed(const char *) {
  newer_watcher = newer_watcher || newer_browser;
  return browser_ok;
}
static void close_browser_helpers() {}
static pid_t onion_find_pid(const char *) { return pid_now; }
static const char *foreign_payload() { return foreign_now.empty() ? nullptr : foreign_now.c_str(); }
static bool busy_now = false;
static std::string zt_module_version(bool *busy) {
  *busy = busy_now;
  return busy_now ? "" : version_now;
}
static unsigned fake_sleep(unsigned s) {
  slept += (int)s;
  newer_watcher = newer_watcher || newer_later;
  if (cut_log)
    add_log("", "wb");
  if (!boot_line.empty())
    add_log(boot_line);
  return 0;
}
#define sleep fake_sleep
@@FUNCS@@
#undef sleep

int main(int argc, char **argv) {
  /* a start from before: its first line must not count */
  add_log("x\n2026-12-01 10:00:00.000 I [boot] ---- module main\nmore\n", "wb");
  for (int i = 1; i < argc; ++i) {
    const std::string a = argv[i];
    const std::string v = a.substr(a.find('=') + 1);
    if (a.rfind("step1=", 0) == 0) step1 = v;
    if (a.rfind("step2=", 0) == 0) step2 = v;
    if (a.rfind("version=", 0) == 0) version_now = v;
    if (a.rfind("foreign=", 0) == 0) foreign_now = v;
    if (a.rfind("pid=", 0) == 0) pid_now = atoi(v.c_str());
    if (a.rfind("boot=", 0) == 0) boot_line = std::string((size_t)atoi(v.c_str()), 'y') + "\nI [boot] ---- module main\nend\n";
    if (a == "newer") newer_watcher = true;
    if (a == "newer later") newer_later = true;
    if (a == "newer browser") newer_browser = true;
    if (a == "busy") busy_now = true;
    if (a == "browser") browser_ok = false;
    if (a == "cut") cut_log = true;
  }
  const int n = zt_inject_twice(100, "start");
  printf("RESULT %d tries %d slept %d\n", n, tries, slept);
  return 0;
}
"""


class Texts(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "build", "apply_creator_patches.py"), encoding="utf-8") as f:
            self.src = f.read()

    def test_both_places_try_twice(self):
        self.assertIn('zt_inject_twice(shellui, "start")', self.src)
        self.assertIn('zt_inject_twice(shellui, "restart")', self.src)

    def test_the_line_it_looks_for_is_the_modules_own(self):
        self.assertIn('kFirst[] = "[boot] ---- module main"', acp.RETRY_FUNCS)

    def test_the_notification_after_both_is_translated(self):
        self.assertEqual(nt.translate("ZhiThemes: injection failed", 4)[0],      # 4: German
                         "PS5 Theme Studio: Einschleusen fehlgeschlagen")

    def test_at_most_two_tries(self):
        self.assertEqual(len(re.findall(r"= inject\(shellui\);", acp.RETRY_FUNCS)), 2)
        self.assertNotRegex(acp.RETRY_FUNCS, r"\bfor \(|\bdo \{")


@unittest.skipUnless(CXX, "no C++ compiler for Unix code on this PC")
class SecondTry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ztc-retry-")
        src = os.path.join(cls.tmp, "retry.cpp")
        cls.exe = os.path.join(cls.tmp, "retry.exe")
        with open(src, "w", encoding="utf-8", newline="\n") as f:
            f.write(HARNESS.replace("@@FUNCS@@", acp.RETRY_FUNCS))
        subprocess.run([CXX, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-o", cls.exe, src], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def run_case(self, *args):
        out = subprocess.run([self.exe, *args], cwd=self.tmp, check=True, capture_output=True, text=True).stdout
        m = re.search(r"RESULT (\d+) tries (\d+) slept (\d+)", out)
        return tuple(int(x) for x in m.groups()), out

    def test_the_first_try_goes_in(self):
        self.assertEqual(self.run_case()[0], (1, 1, 0))

    def test_the_second_try_goes_in(self):
        got, out = self.run_case("step1=attach")
        self.assertEqual(got, (1, 2, 3))
        self.assertIn("the second try went in", out)

    def test_both_fail(self):
        got, out = self.run_case("step1=attach", "step2=load")
        self.assertEqual(got, (0, 2, 3))
        self.assertIn("the second try failed too", out)

    def test_a_failed_start_waits_longer(self):
        self.assertEqual(self.run_case("step1=start")[0], (1, 2, 10))

    def test_never_a_second_module(self):
        for args in (["version=1.0.10"], ["boot=0"], ["boot=10"], ["boot=4075"], ["boot=4090"], ["boot=9000"],
                     ["cut", "boot=3"], ["busy"]):               # busy: it runs, but has no time to answer
            with self.subTest(args=args):
                got, out = self.run_case("step1=start", *args)
                self.assertEqual(got, (1, 1, 10))
                self.assertIn("the module runs all the same", out)

    def test_an_older_first_line_does_not_count(self):
        self.assertEqual(self.run_case("step1=start code")[0], (1, 2, 3))

    def test_no_second_try_into_another_shellui(self):
        got, out = self.run_case("step1=start", "pid=120")
        self.assertEqual(got, (0, 1, 10))
        self.assertIn("SceShellUI changed 100 -> 120", out)
        self.assertEqual(self.run_case("step1=load", "pid=0")[0], (0, 1, 3))

    def test_no_second_try_next_to_another_hen(self):
        self.assertEqual(self.run_case("step1=attach", "foreign=OnionHEN")[0], (0, 1, 3))

    def test_no_second_try_when_a_newer_payload_took_over(self):
        self.assertEqual(self.run_case("newer")[0], (0, 0, 0))
        self.assertEqual(self.run_case("step1=attach", "newer later")[0], (0, 1, 3))
        self.assertEqual(self.run_case("step1=attach", "newer browser")[0], (0, 1, 3))
        self.assertEqual(self.run_case("step1=attach", "browser")[0], (0, 1, 3))


if __name__ == "__main__":
    unittest.main()
