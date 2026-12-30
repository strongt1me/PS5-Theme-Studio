"""build/apply_creator_patches.py, patch 16: the module's hook in front of LiveShell's on the same function.
The functions are C++ (SHARED_HOOK_FUNCS): they are compiled here and run on real machine code, a function that
starts with the jump another tool put there. Needs a C++ compiler for Unix on an x86-64 PC (the Linux run of the
checks has one); without one only the texts are checked."""
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
import apply_creator_patches as acp  # noqa: E402

CXX = next((c for c in ("g++", "clang++") if shutil.which(c)), None) if (
    os.name == "posix" and platform.machine() in ("x86_64", "AMD64")) else None

HARNESS = r"""
#include <atomic>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <sys/mman.h>

static void zt_log(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  vprintf(fmt, ap);
  va_end(ap);
  printf("\n");
}
static void (*g_run_script_orig)(void *, void *) = nullptr;
static bool readable = true;
static bool MakeCodeReadable(uint64_t, size_t) { return readable; }
namespace {
@@FUNCS@@
} // namespace

static std::string order; /* who was called */
static std::atomic<long> calls_ours{0}, calls_theirs{0};
static bool quiet = false;
using Fn = void (*)(int);
static Fn ours_orig = nullptr;
static void theirs(int) { ++calls_theirs; if (!quiet) order += 'T'; }
static void third(int v) { if (!quiet) order += '3'; theirs(v); }
static void ours(int v) { ++calls_ours; if (!quiet) order += 'O'; ours_orig(v); }

static uint8_t *code(size_t off, Fn target) { /* jmp qword [rip+0]; dq target */
  static uint8_t *page = nullptr;
  if (!page)
    page = static_cast<uint8_t *>(mmap(nullptr, 4096, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANON, -1, 0));
  const uint8_t jump[6] = {0xFF, 0x25, 0, 0, 0, 0};
  memcpy(page + off, jump, 6);
  memcpy(page + off + 6, &target, 8);
  return page + off;
}
static std::string call(uint8_t *f) { order.clear(); reinterpret_cast<Fn>(f)(1); return order; }
static bool hook(uint8_t *f, Fn dst = ours, Fn *orig = &ours_orig) {
  return shared_hook(reinterpret_cast<uint64_t>(f), reinterpret_cast<void *>(dst), reinterpret_cast<void **>(orig));
}
static void run_script(void *, void *) {}
#define CHECK(x) do { if (!(x)) { printf("FAILED line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main() {
  uint8_t *f = code(0, theirs), before[16];
  memcpy(before, f, 16);
  /* an older theme module is still in (RunScript is not ours): nothing changes */
  CHECK(!hook(f) && !ours_orig && memcmp(before, f, 16) == 0 && call(f) == "T");
  g_run_script_orig = run_script;
  /* in front of theirs; only the 8 bytes of the address change */
  CHECK(hook(f) && ours_orig == theirs && g_shared_count == 1 && call(f) == "OT");
  CHECK(memcmp(before, f, 6) == 0 && memcmp(before + 14, f + 14, 2) == 0);
  CHECK(!hook(f)); /* our own hook is not another tool's */
  /* out again: the bytes are the old ones */
  CHECK(shared_unhook() == 1 && memcmp(before, f, 16) == 0 && call(f) == "T");
  g_shared_count = 0;
  /* a third one goes in front of ours: ours stays, and still passes the calls on */
  CHECK(hook(f));
  code(0, third);
  CHECK(shared_unhook() == 0 && call(f) == "3T");
  g_shared_count = 0;
  /* other code at the start is left to zt_hook: a free function, another kind of jump, no address, not readable */
  uint8_t *g = code(64, theirs);
  g[0] = 0x55;
  CHECK(!hook(g));
  g = code(64, theirs);
  g[2] = 8;
  CHECK(!hook(g));
  CHECK(!hook(code(64, nullptr)) && !hook(nullptr));
  g = code(64, theirs);
  readable = false;
  CHECK(!hook(g));
  readable = true;
  /* no more than there is room for */
  for (int i = 0; i < 4; ++i)
    CHECK(hook(code(128 + 32 * (size_t)i, theirs)));
  CHECK(!hook(g) && call(g) == "T" && shared_unhook() == 4);
  g_shared_count = 0;
  /* in and out while another thread calls all the time: every call arrives at theirs, also where the address
     lies across two cache lines */
  quiet = true;
  for (size_t off : {(size_t)512, (size_t)(1024 + 52)}) {
    uint8_t *h = code(off, theirs);
    std::atomic<bool> stop{false};
    std::atomic<long> made{0};
    calls_ours = calls_theirs = 0;
    std::thread t([&] { while (!stop) { reinterpret_cast<Fn>(h)(1); ++made; } });
    for (int i = 0; i < 20000 || (calls_ours == 0 && i < 50000000); ++i) {
      CHECK(hook(h) && shared_unhook() == 1);
      g_shared_count = 0;
    }
    stop = true;
    t.join();
    CHECK(made > 0 && calls_theirs == made && calls_ours > 0);
  }
  printf("ALL PASSED\n");
  return 0;
}
"""


class Texts(unittest.TestCase):
    def test_only_the_two_functions_liveshell_hooks_too(self):
        with open(os.path.join(ROOT, "build", "apply_creator_patches.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertEqual(src.count("theme_hook_shared(update,"), 1)       # Application.Update
        self.assertEqual(src.count("theme_hook_shared(at,"), 1)           # ImageBox.LoadAsync
        self.assertIn("!g_run_script_orig", acp.SHARED_HOOK_FUNCS)        # never next to an older theme module


@unittest.skipUnless(CXX, "no C++ compiler for Unix code on an x86-64 PC")
class MachineCode(unittest.TestCase):
    def test_in_front_and_out_again(self):
        tmp = tempfile.mkdtemp(prefix="ztc-shared-")
        self.addCleanup(shutil.rmtree, tmp, True)
        src, exe = os.path.join(tmp, "shared.cpp"), os.path.join(tmp, "shared.exe")
        with open(src, "w", encoding="utf-8", newline="\n") as f:
            f.write(HARNESS.replace("@@FUNCS@@", acp.SHARED_HOOK_FUNCS))
        subprocess.run([CXX, "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread", "-o", exe, src], check=True)
        r = subprocess.run([exe], capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout.splitlines()[-1]), (0, "ALL PASSED"), r.stdout[-1500:])


if __name__ == "__main__":
    unittest.main()
