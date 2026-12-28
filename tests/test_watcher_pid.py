"""build/apply_creator_patches.py, patch 15: the payload ends an earlier start of itself, never another program that got
its process number after a restart of the PS5. The function is C++ (WATCHER_FUNCS): it is compiled here against stand-ins
for the console and run through every case. Needs a C++ compiler on the PATH of a Unix; without one only the texts are
checked."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
import apply_creator_patches as acp  # noqa: E402

CXX = next((c for c in ("g++", "clang++") if shutil.which(c)), None) if os.name == "posix" else None

HARNESS = r"""
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>

struct kinfo_proc { struct timeval ki_start; char ki_comm[20]; };
static const char *kPidFile = "watcher.pid";
static struct kinfo_proc other, self_;
static bool found = true;
static void logf(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  vprintf(fmt, ap);
  va_end(ap);
  printf("\n");
}
@@FUNCS@@
std::string proc_entries(pid_t pid, bool) { return pid == getpid() ? "self" : found ? "other" : ""; }
template <typename F> void each_entry(const std::string &buf, F f) {
  if (!buf.empty())
    f(buf == "self" ? self_ : other);
}

/* <name of the other program> <its start, seconds after the file was written, or "gone"> */
int main(int, char **argv) {
  struct stat st = {};
  const bool file = stat(kPidFile, &st) == 0;
  strcpy(self_.ki_comm, "payload.elf");
  memset(other.ki_comm, 'x', sizeof(other.ki_comm)); /* a full field has no end mark */
  if (strlen(argv[1]) < sizeof(other.ki_comm))
    strcpy(other.ki_comm, argv[1]);
  found = strcmp(argv[2], "gone") != 0;
  other.ki_start.tv_sec = (file ? st.st_mtime : 1000) + atoi(argv[2]);
  printf("RESULT %d\n", zt_is_old_watcher(108) ? 1 : 0);
  return 0;
}
"""


class Texts(unittest.TestCase):
    def test_the_check_stands_before_the_kill(self):
        with open(os.path.join(ROOT, "build", "apply_creator_patches.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn("kill(old, 0) == 0 && zt_is_old_watcher(old)) {", src)

    def test_name_and_age_both_count(self):
        self.assertIn("start <= (long)st.st_mtime && name == own", acp.WATCHER_FUNCS)


@unittest.skipUnless(CXX, "no C++ compiler for Unix code on this PC")
class OldWatcher(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ztc-watcher-")
        src = os.path.join(cls.tmp, "watcher.cpp")
        cls.exe = os.path.join(cls.tmp, "watcher.exe")
        with open(src, "w", encoding="utf-8", newline="\n") as f:
            f.write(HARNESS.replace("@@FUNCS@@", acp.WATCHER_FUNCS))
        subprocess.run([CXX, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-o", cls.exe, src], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def setUp(self):
        self.file = os.path.join(self.tmp, "watcher.pid")
        with open(self.file, "w", encoding="ascii") as f:
            f.write("108")

    def ends(self, name, start):
        out = subprocess.run([self.exe, name, str(start)], cwd=self.tmp, check=True, capture_output=True, text=True).stdout
        self.assertEqual("left alone" in out, "RESULT 0" in out, out)
        return "RESULT 1" in out, out

    def test_an_earlier_start_of_this_payload(self):
        self.assertTrue(self.ends("payload.elf", -1)[0])
        self.assertTrue(self.ends("payload.elf", 0)[0])          # started and written in the same second

    def test_the_elf_loader_after_a_restart(self):
        ended, out = self.ends("elfldr.elf", 200)                # 29/12 on a PS5 with 13.60
        self.assertFalse(ended)
        self.assertIn("pid 108 in watcher.pid is another program now (elfldr.elf), left alone", out)

    def test_another_payload_with_the_same_name_after_a_restart(self):
        self.assertFalse(self.ends("payload.elf", 200)[0])

    def test_another_program_when_the_clock_went_back(self):
        self.assertFalse(self.ends("elfldr.elf", -5000)[0])

    def test_unknown_is_left_alone(self):
        self.assertFalse(self.ends("payload.elf", "gone")[0])
        self.assertFalse(self.ends("a-name-that-fills-the-field", -1)[0])
        os.unlink(self.file)
        self.assertFalse(self.ends("payload.elf", -1)[0])


if __name__ == "__main__":
    unittest.main()
