"""The changed code of the ShellUI module itself, run on the PC (build/apply_creator_patches.py, patches 17, 20, 21
and 23): the patched source files that install and store themes are compiled as they are, only the PS5's calls and the
paths are stand-ins. Needs the ZhiThemes source (README, "Building the payload"), a C++ compiler and zlib on a Unix;
without them the tests are skipped."""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "build"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import apply_creator_patches as acp  # noqa: E402
from test_creator_patches import upstream  # noqa: E402

CXX = next((c for c in ("g++", "clang++") if shutil.which(c)), None) if os.name == "posix" else None
CAN = CXX and upstream() and os.path.exists("/usr/include/zlib.h")

TEXTURES = """#pragma once
#include <stddef.h>
struct ZtParticleTexture { const char *name; const unsigned char *data; size_t size; };
static const ZtParticleTexture kZtParticleTextures[] = {{"dot", (const unsigned char *)"x", 1}};
"""

# what the rest of the module and the PS5 would do
STANDINS = r"""
#include "zt_storage.hpp"
#include "zt_log.hpp"
#include "external_symbols.hpp"
#include <csignal>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <string>
#include <sys/resource.h>
#include <vector>

std::string zt_install_file(const std::string &path, const std::string &file_name, std::string *theme,
                            const std::string &replace);
std::string zt_theme_menu_install(const std::string &path, void (*done)());
#include <atomic>
#include <chrono>
#include <thread>
static std::atomic<bool> g_done{false};
static void installed() { std::this_thread::sleep_for(std::chrono::milliseconds(300)); g_done = true; }

void zt_log(const char *fmt, ...) { va_list a; va_start(a, fmt); printf("log "); vprintf(fmt, a); printf("\n"); va_end(a); }
void zt_logl(char l, const char *fmt, ...) { va_list a; va_start(a, fmt); printf("log %c ", l); vprintf(fmt, a); printf("\n"); va_end(a); }
int (*sceKernelSendNotificationRequest)(int, OrbisNotificationRequest *, int, int) = nullptr;
int (*sceSystemServiceParamGetInt)(int, int *) = nullptr;
const char *theme_default_text() { return "var THEME = {\n    a: 'factory',\n  };"; }
bool zt_theme_value_ok(const std::string &) { return true; }
std::string zt_tools_json() { return "{}"; }
std::string zt_update_json() { return "{}"; }
bool theme_set_field(const std::string &, const std::string &) { return true; }
bool theme_set_field_in(const std::string &file, const std::string &key, const std::string &value) {
  printf("carry %s=%s to %s\n", key.c_str(), value.c_str(), file.c_str());
  return true;
}
/* key: 'text', lines are enough here */
std::vector<std::pair<std::string, std::string>> zt_theme_values_of(const std::string &text) {
  std::vector<std::pair<std::string, std::string>> out;
  for (size_t at = 0; (at = text.find(": '", at)) != std::string::npos;) {
    size_t s = at;
    while (s && (isalnum((unsigned char)text[s - 1]) || text[s - 1] == '_'))
      --s;
    const size_t e = text.find('\'', at + 3);
    if (e == std::string::npos)
      break;
    out.emplace_back(text.substr(s, at - s), text.substr(at + 2, e - at - 1));
    at = e;
  }
  return out;
}

@@SETFIELD@@

int main(int argc, char **argv) {
  /* every argument is a command: install=<file> replace=<theme> limit=<bytes> start use=<theme> */
  std::string replace;
  for (int i = 1; i < argc; ++i) {
    const std::string a = argv[i], v = a.substr(a.find('=') + 1);
    if (a.rfind("replace=", 0) == 0)
      replace = v;
    if (a.rfind("limit=", 0) == 0) { /* no file may get bigger: the write fails as on a full disk */
      signal(SIGXFSZ, SIG_IGN);
      rlimit r = {(rlim_t)atol(v.c_str()), (rlim_t)atol(v.c_str())};
      setrlimit(RLIMIT_FSIZE, &r);
    }
    if (a == "start")
      zt_storage_migrate();
    if (a.rfind("use=", 0) == 0)
      printf("use '%s'\n", zt_theme_use(v).c_str());
    if (a.rfind("install=", 0) == 0) {
      std::string theme;
      const std::string err = zt_install_file(v, "pack.ztheme", &theme, replace);
      printf("installed '%s' theme '%s'\n", err.c_str(), theme.c_str());
    }
    if (a.rfind("menu=", 0) == 0) /* the Home menu installs it in a thread of its own */
      printf("menu '%s'\n", zt_theme_menu_install(v, installed).c_str());
    if (a == "leave") { /* POST /quit: none begins, the hooks go, then the one that runs is waited for */
      zt_install_leave(false);
      printf("hooks out, install done %d\n", (int)g_done);
      zt_install_leave(true);
      printf("left, install done %d\n", (int)g_done);
    }
    if (a.rfind("stage=", 0) == 0) {
      const std::string stage = zt_theme_stage(v), dir = zt_theme_dir_of(stage, "wallpapers");
      ZtThemeInfo info;
      info.name = v;
      zt_theme_save(stage, info, "var THEME = {\n    a: 'new',\n  };");
      zt_theme_unstage(stage);
      zt_theme_save(stage, info, "var THEME = {\n    a: 'new',\n  };");
      printf("commit '%s'\n", zt_theme_commit(stage, v, true).c_str());
      zt_theme_unstage(stage);
    }
    if (a.rfind("race=", 0) == 0) { /* the Home saves a setting all the time while the theme is replaced */
      std::atomic<bool> stop{false};
      std::thread home([&] {
        for (int n = 0; !stop; ++n)
          real_set_field_in(zt_theme_file(v), "a", std::to_string(n));
      });
      int bad = 0;
      ZtThemeInfo info;
      info.name = v;
      for (int n = 0; n < 1500; ++n) {
        const std::string stage = zt_theme_stage(v);
        zt_theme_save(stage, info, "var THEME = {\n    a: 'new',\n    b: '" + std::to_string(n) + "',\n  };");
        fclose(fopen((zt_theme_dir_of(stage, "wallpapers") + "/p.png").c_str(), "wb"));
        bad += zt_theme_commit(stage, v, true).empty() ? 0 : 1;
        zt_theme_unstage(stage);
        if (zt_theme_read(v).find("b: '" + std::to_string(n) + "'") == std::string::npos)
          bad += 1000; /* the values of the theme before, in the new one */
        FILE *f = fopen((zt_theme_dir_of(v, "wallpapers") + "/p.png").c_str(), "rb");
        if (f)
          fclose(f);
        else
          bad += 1000000;
      }
      stop = true;
      home.join();
      fprintf(stderr, "race bad %d\n", bad);
    }
  }
  printf("active '%s'\n", zt_theme_name().c_str());
  return 0;
}
"""

FONTS = r"""
#include <cstdio>
#include <dirent.h>
#include <mutex>
#include <pthread.h>
#include <string>
#include <sys/stat.h>
#include <vector>
#define zt_log(...) ((void)snprintf(0, 0, __VA_ARGS__))
std::vector<std::pair<std::string, std::string>> g_font_paths;
@@FUNC@@
static pthread_barrier_t b;
static void *app(void *) {
  pthread_barrier_wait(&b);
  return new std::string(font_table());
}
int main() {
  pthread_barrier_init(&b, nullptr, 4);
  pthread_t t[4];
  std::string *s[4];
  for (auto &x : t)
    pthread_create(&x, nullptr, app, nullptr);
  for (int i = 0; i < 4; ++i)
    pthread_join(t[i], (void **)&s[i]);
  printf("same %d fonts %zu\n", *s[0] == *s[1] && *s[1] == *s[2] && *s[2] == *s[3], g_font_paths.size());
  return 0;
}
"""

PNGS = r"""
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <unistd.h>
@@FUNC@@
int main(int argc, char **argv) {
  for (int i = 1; i < argc; ++i)
    printf("%d", png_whole(argv[i]));
  return 0;
}
"""

WHOLE = r"""
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <pthread.h>
#include <string>
#include <sys/socket.h>
#include <sys/stat.h>
#include <thread>
#include <unistd.h>
#include <vector>
static volatile bool g_web_quit = false;
@@FUNC@@
/* asks for a file as the server's handle() does; prints the head and how many bytes came with which sum */
int main(int argc, char **argv) {
  for (int i = 1; i < argc; ++i) {
    int p[2];
    socketpair(AF_UNIX, SOCK_STREAM, 0, p);
    unsigned long long sum = 0, bytes = 0;
    std::string head;
    std::thread reader([&] {
      std::vector<unsigned char> buf(65536);
      bool body = false;
      for (ssize_t n; (n = read(p[1], buf.data(), buf.size())) > 0;) {
        size_t from = 0;
        if (!body) {
          head.append((char *)buf.data(), (size_t)n);
          const size_t end = head.find("\r\n\r\n");
          if (end == std::string::npos)
            continue;
          from = (size_t)n - (head.size() - end - 4);
          head.resize(end);
          body = true;
        }
        for (size_t k = from; k < (size_t)n; ++k)
          sum = sum * 31 + buf[k], ++bytes;
      }
    });
    g_fd_taken = false;
    const bool there = send_whole(p[0], argv[i], "video/mp4");
    printf("there %d thread %d ", there, g_fd_taken);
    if (!g_fd_taken)
      close(p[0]);
    reader.join();
    close(p[1]);
    const size_t at = head.find("Content-Length: ");
    printf("said %s got %llu sum %llu\n", at == std::string::npos ? "-" : head.substr(at + 16, head.find("\r\n", at) - at - 16).c_str(), bytes, sum);
  }
  return 0;
}
"""


def between(text, first, last):
    start = text.index(first)
    return text[start:text.index(last, start) + len(last)]


@unittest.skipUnless(CAN, "needs the ZhiThemes source and a C++ compiler on a Unix")
class ModuleCode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ztc-module-")
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        tree = os.path.join(cls.tmp, "tree")
        shutil.copytree(os.path.join(upstream(), "src", "source"), os.path.join(tree, "src", "source"))
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", acp.__file__, tree], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout[-500:] + r.stderr[-2000:]
        cls.shellui = os.path.join(tree, "src", "source", "shellui")
        # the module's folder is one of the test's: the place is given by the environment of each test (chdir)
        paths = os.path.join(cls.shellui, "include", "zt_paths.hpp")
        with open(paths, encoding="utf-8") as f:
            text = f.read()
        text, n = re.subn(r'#define ZT_DIR "[^"]+"', '#define ZT_DIR "ps5"', text)
        assert n == 2
        with open(paths, "w", encoding="utf-8") as f:
            f.write(text)
        with open(os.path.join(cls.shellui, "include", "zt_particle_textures.hpp"), "w") as f:
            f.write(TEXTURES)
        with open(os.path.join(cls.shellui, "src", "theme_web.cpp"), encoding="utf-8") as f:
            field = between(f.read(), "bool theme_set_field_in(const std::string &file, const std::string &key, "
                            "const std::string &value) {\n", "\n}\n").replace("theme_set_field_in", "real_set_field_in")
        with open(os.path.join(cls.tmp, "standins.cpp"), "w") as f:
            f.write(STANDINS.replace("@@SETFIELD@@", field))
        # every file on its own, side by side
        files = [os.path.join(cls.shellui, "src", n) for n in ("zt_storage.cpp", "zt_theme_json.cpp", "zt_install.cpp")]
        files.append(os.path.join(cls.tmp, "standins.cpp"))
        jobs = [(f, subprocess.Popen([CXX, "-std=c++20", "-O1", "-g", "-I" + os.path.join(cls.shellui, "include"),
                                      "-I" + os.path.join(tree, "src", "source", "include"), "-c", f, "-o",
                                      os.path.join(cls.tmp, os.path.basename(f) + ".o")],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)) for f in files]
        for f, job in jobs:
            err = job.communicate()[1]
            assert job.returncode == 0, f + "\n" + err[-3000:]
        cls.exe = os.path.join(cls.tmp, "module")
        cls.compile([f + ".o" for f in (os.path.join(cls.tmp, os.path.basename(x)) for x in files)] +
                    ["-lz", "-lpthread"], cls.exe)

    @classmethod
    def compile(cls, args, out):
        r = subprocess.run([CXX, "-std=c++20", "-O1", "-g", "-o", out] + args, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-3000:]

    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=self.tmp)
        self.themes = os.path.join(self.dir, "ps5", "Themes")
        os.makedirs(os.path.join(self.dir, "ps5"))

    def run_module(self, *args):
        r = subprocess.run([self.exe] + list(args), cwd=self.dir, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        return r.stdout

    def pack(self, name, files, title="Neon", settings=None):
        path = os.path.join(self.dir, name)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
            z.writestr("theme.json", json.dumps({"format": 2, "name": title, "author": "x", "description": "",
                                                 "settings": settings or {"a": "1"}}))
            for n, data in files.items():
                z.writestr(n, data)
        return name

    def tree(self, folder=None):
        out = {}
        for base, dirs, files in os.walk(folder or self.themes):
            for n in files:
                p = os.path.join(base, n)
                with open(p, "rb") as f:
                    out[os.path.relpath(p, folder or self.themes)] = f.read()
        return out

    def left_over(self):
        return [n for n in os.listdir(self.themes) if n.startswith(".zt-")]

    PNG = b"\x89PNG\r\n\x1a\n"

    def test_a_new_theme(self):
        out = self.run_module("start", "install=" + self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 5000}))
        self.assertIn("installed '' theme 'Neon'", out)
        self.assertIn("active 'Neon'", out)
        t = self.tree()
        self.assertEqual(t["Neon/wallpapers/one.png"], self.PNG + b"1" * 5000)
        self.assertEqual(json.loads(t["Neon/theme.json"])["settings"]["a"], "1")
        self.assertEqual(self.left_over(), [])
        for kind in ("wallpapers", "icons", "fonts"):
            self.assertTrue(os.path.isdir(os.path.join(self.themes, "Neon", kind)))

    def test_replacing_the_theme_in_use(self):
        self.run_module("start", "install=" + self.pack("a.ztheme", {
            "wallpapers/one.png": self.PNG + b"1" * 5000, "icons/i.png": self.PNG + b"i" * 100},
            settings={"a": "1", "folders": "Mine: A,B"}))
        with open(os.path.join(self.themes, "Neon", "my notes.txt"), "w") as f:
            f.write("mine")
        out = self.run_module("start", "replace=Neon", "install=" + self.pack("b.ztheme", {
            "wallpapers/two.png": self.PNG + b"2" * 5000, "icons/i.png": self.PNG + b"i" * 100}, settings={"a": "2"}))
        self.assertIn("installed '' theme 'Neon'", out)
        t = self.tree()
        self.assertEqual(sorted(n for n in t if n.startswith("Neon/")),
                         ["Neon/icons/i.png", "Neon/my notes.txt", "Neon/theme.json", "Neon/wallpapers/two.png"])
        self.assertEqual(json.loads(t["Neon/theme.json"])["settings"]["a"], "2")
        self.assertEqual(t["Neon/icons/i.png"], self.PNG + b"i" * 100)
        self.assertIn("carry folders=Mine: A,B to ps5/Themes/.zt-new-Neon/theme.json", out)    # before it takes its place
        self.assertEqual(self.left_over(), [])

    def test_the_same_name_gets_a_number(self):
        a = self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 500})
        out = self.run_module("start", "install=" + a, "install=" + a)
        self.assertIn("theme 'Neon-2'", out)
        self.assertEqual(sorted(n for n in os.listdir(self.themes) if n[0] != "."),
                         ["Default", "Neon", "Neon-2"])     # Default: the empty folder the first start makes

    def test_no_space_left_keeps_the_old_theme(self):
        self.run_module("start", "install=" + self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 5000}))
        before = self.tree()
        out = self.run_module("start", "limit=20000", "replace=Neon", "install=" + self.pack("b.ztheme", {
            "icons/i.png": self.PNG + b"i" * 100, "wallpapers/one.png": self.PNG + b"2" * 90000}))
        self.assertIn("installed 'cannot write the files of this theme (is the storage full?)'", out)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.left_over(), [])

    def test_no_space_left_for_a_new_theme(self):
        self.run_module("start", "install=" + self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 5000}))
        before = self.tree()
        out = self.run_module("start", "limit=20000", "install=" + self.pack(
            "b.ztheme", {"wallpapers/x.png": self.PNG + b"2" * 90000}, title="Other"))
        self.assertIn("installed 'cannot write", out)
        self.assertIn("active 'Neon'", out)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.left_over(), [])

    def test_a_file_that_is_no_picture_is_left_out(self):
        out = self.run_module("start", "install=" + self.pack(
            "a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 500, "wallpapers/bad.png": b"no picture at all" * 30}))
        self.assertIn("installed '' theme 'Neon'", out)
        self.assertEqual(sorted(self.tree()), ["Neon/theme.json", "Neon/wallpapers/one.png"])
        self.assertIn("1 file(s) of Neon left out", out)

    def test_an_interrupted_install_is_cleaned_up(self):
        self.run_module("start", "install=" + self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 5000}))
        before = self.tree()
        # switched off between the two renames: the theme is only in .zt-old-Neon
        os.rename(os.path.join(self.themes, "Neon"), os.path.join(self.themes, ".zt-old-Neon"))
        os.makedirs(os.path.join(self.themes, ".zt-new-Neon", "wallpapers"))
        out = self.run_module("start")
        self.assertIn("theme Neon put back", out)
        self.assertIn("active 'Neon'", out)
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.left_over(), [])
        # switched off right after: the new one is in its place, the old one goes, what the user has put there stays
        old = os.path.join(self.themes, ".zt-old-Neon")
        shutil.copytree(os.path.join(self.themes, "Neon"), old)
        os.makedirs(os.path.join(old, "my own", "folder"))
        for n in ("my own/folder/a.txt", ".hidden", "theme.json.bak"):
            with open(os.path.join(old, n), "w") as f:
                f.write("mine")
        self.run_module("start")
        self.assertEqual(self.tree(), dict(before, **{"Neon/my own/folder/a.txt": b"mine", "Neon/.hidden": b"mine",
                                                        "Neon/theme.json.bak": b"mine"}))
        self.assertEqual(self.left_over(), [])

    def test_what_the_user_put_into_its_folders_stays(self):
        self.run_module("start", "install=" + self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 5000}))
        neon = os.path.join(self.themes, "Neon")
        os.makedirs(os.path.join(neon, "wallpapers", "originals", "big"))
        for n in ("wallpapers/originals/big/a.psd", "fonts/.list", "icons/unused.png"):
            with open(os.path.join(neon, n), "w") as f:
                f.write("mine")
        self.run_module("start", "replace=Neon", "install=" + self.pack("b.ztheme", {"wallpapers/two.png": self.PNG + b"2" * 5000}))
        self.assertEqual(sorted(self.tree()), ["Neon/fonts/.list", "Neon/theme.json", "Neon/wallpapers/originals/big/a.psd",
                                               "Neon/wallpapers/two.png"])
        self.assertEqual(self.left_over(), [])

    def test_a_pack_that_cannot_be_read_to_its_end(self):
        pictures = {"wallpapers/one.png": self.PNG + b"1" * 5000, "wallpapers/two.png": self.PNG + bytes(range(256)) * 40}
        self.run_module("start", "install=" + self.pack("a.ztheme", pictures))
        before = self.tree()
        name = "b.ztheme"
        for how in ("deflated", "stored"):
            path = os.path.join(self.dir, name)
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED if how == "deflated" else zipfile.ZIP_STORED) as z:
                z.writestr("theme.json", json.dumps({"format": 2, "name": "Neon", "settings": {"a": "2"}}))
                for n, data in pictures.items():
                    z.writestr(n, data + b"new")
                at = z.getinfo("wallpapers/two.png").header_offset
            with open(path, "r+b") as f:        # the second picture: its data, or its place in the file
                f.seek(at + (48 if how == "deflated" else 0))
                f.write(b"\xff" * 24)
            out = self.run_module("start", "replace=Neon", "install=" + name)
            self.assertIn("installed 'the file cannot be read to its end (damaged, or the USB stick was taken out?)'", out, how)
            self.assertEqual(self.tree(), before)
            self.assertEqual(self.left_over(), [])
        # wrong bytes the ZIP can still be unpacked with: only the checksum tells (a pack was taken like that on a PS5)
        noise = random.Random(1).randbytes(300000)
        pictures["wallpapers/two.png"] = self.PNG + noise
        for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            for where in ("wallpapers/two.png", "theme.json"):
                for offset in (0, 9, 150000):
                    if where == "theme.json" and offset != 9:
                        continue
                    path = os.path.join(self.dir, name)
                    with zipfile.ZipFile(path, "w", method) as z:
                        z.writestr("theme.json", json.dumps({"format": 2, "name": "Neon", "settings": {"a": "2"}}),
                                   zipfile.ZIP_STORED)
                        for n, data in pictures.items():
                            z.writestr(n, data)
                        at = z.getinfo(where).header_offset + 30 + len(where) + offset
                    with open(path, "r+b") as f:
                        # deflated noise is a row of stored blocks: 5 bytes before the first
                        f.seek(at + (5 if method == zipfile.ZIP_DEFLATED and where != "theme.json" else 0))
                        byte = f.read(1)
                        f.seek(-1, 1)
                        f.write(bytes([byte[0] ^ 1]))
                    with zipfile.ZipFile(path) as z:
                        self.assertEqual(z.testzip(), where)
                    out = self.run_module("start", "replace=Neon", "install=" + name)
                    self.assertIn("installed 'cannot read theme.json'" if where == "theme.json" else
                                  "installed 'the file cannot be read to its end", out, (method, where, offset))
                    self.assertEqual(self.tree(), before)
                    self.assertEqual(self.left_over(), [])
        # a way of packing the PS5 does not know is no damage: that one file is left out, as before
        with zipfile.ZipFile(os.path.join(self.dir, name), "w") as z:
            z.writestr("theme.json", json.dumps({"format": 2, "name": "Neon", "settings": {"a": "2"}}))
            z.writestr("wallpapers/one.png", pictures["wallpapers/one.png"])
            z.writestr("wallpapers/two.png", pictures["wallpapers/two.png"], zipfile.ZIP_BZIP2)
        out = self.run_module("start", "replace=Neon", "install=" + name)
        self.assertIn("installed '' theme 'Neon'", out)
        self.assertEqual(sorted(self.tree()), ["Neon/theme.json", "Neon/wallpapers/one.png"])

    def test_a_setting_saved_while_the_theme_is_replaced(self):
        self.run_module("start", "install=" + self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 5000}))
        r = subprocess.run([self.exe, "race=Neon"], cwd=self.dir, capture_output=True, text=True, timeout=120)
        self.assertEqual((r.returncode, r.stderr), (0, "race bad 0\n"))
        self.assertEqual(self.left_over(), [])

    def test_a_setting_saved_while_the_theme_was_away(self):
        # neither the new one nor the old one could be put in its place, then a setting was saved: only theme.json is there
        self.run_module("start", "install=" + self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 5000}))
        neon = os.path.join(self.themes, "Neon")
        os.rename(neon, os.path.join(self.themes, ".zt-old-Neon"))
        os.makedirs(neon)
        with open(os.path.join(neon, "theme.json"), "w") as f:
            json.dump({"format": 2, "name": "Neon", "settings": {"a": "7"}}, f)
        self.run_module("start")
        t = self.tree()
        self.assertEqual(sorted(t), ["Neon/theme.json", "Neon/wallpapers/one.png"])
        self.assertEqual(json.loads(t["Neon/theme.json"])["settings"]["a"], "7")
        self.assertEqual(self.left_over(), [])

    def test_only_the_empty_folders_of_the_theme_are_there(self):
        self.run_module("start", "install=" + self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 5000}))
        before, neon, old = self.tree(), os.path.join(self.themes, "Neon"), os.path.join(self.themes, ".zt-old-Neon")
        os.rename(neon, old)
        os.makedirs(os.path.join(neon, "icons"))
        self.run_module("start")
        self.assertEqual(self.tree(), before)
        # something in them: nothing is deleted, the theme waits for the next start
        os.rename(neon, old)
        os.makedirs(os.path.join(neon, "icons"))
        with open(os.path.join(neon, "icons", "mine.png"), "w") as f:
            f.write("mine")
        out = self.run_module("start")
        self.assertIn("still in", out)
        self.assertIn(".zt-old-Neon/wallpapers/one.png", self.tree())
        self.assertIn("Neon/icons/mine.png", self.tree())

    def test_folders_of_the_user_with_a_dot_stay(self):
        self.run_module("start")
        for n in (".new-ideas", ".old-Neon", ".zt-old-no theme!", ".zt-new-"):
            os.makedirs(os.path.join(self.themes, n))
            with open(os.path.join(self.themes, n, "x.txt"), "w") as f:
                f.write("mine")
        before = self.tree()
        self.run_module("start")
        self.assertEqual(self.tree(), before)

    def test_a_theme_without_its_pictures_does_not_take_the_place(self):
        self.run_module("start", "install=" + self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 5000}))
        before = self.tree()
        self.assertIn("commit 'cannot write", self.run_module("start", "stage=Neon"))
        self.assertEqual(self.tree(), before)

    def test_the_module_leaves_after_the_install_from_the_menu(self):
        self.run_module("start")
        os.makedirs(os.path.join(self.dir, "ps5", "Install"), exist_ok=True)
        path = os.path.join(self.dir, "ps5", "Install", "a.ztheme")
        os.rename(os.path.join(self.dir, self.pack("a.ztheme", {"wallpapers/one.png": self.PNG + b"1" * 5000})), path)
        out = self.run_module("menu=ps5/Install/a.ztheme", "leave", "menu=ps5/Install/a.ztheme")
        self.assertIn("menu ''", out)
        self.assertLess(out.index("hooks out"), out.index("left, install done 1"))
        with open(os.path.join(self.shellui, "src", "theme_web.cpp"), encoding="utf-8") as f:
            quit_ = between(f.read(), 'path == "/quit"', '"bye "')
        order = [quit_.index(x) for x in ("zt_install_leave(false)", "theme_unload()", "video_stop()", "zt_install_leave(true)")]
        self.assertEqual(order, sorted(order))
        with open(os.path.join(self.shellui, "src", "prx.cpp"), encoding="utf-8") as f:
            self.assertIn('zt_install_leave(true); /* PS5 Theme Studio: its thread', between(f.read(), "!theme_quitting(); s++", "module thread ends"))
        self.assertIn("Neon/wallpapers/one.png", self.tree())
        self.assertEqual(self.left_over(), [])
        # none begins any more
        os.rename(os.path.join(self.dir, self.pack("a.ztheme", {}, title="Other")), path)
        self.assertIn("menu 'another theme is being installed'", self.run_module("leave", "menu=ps5/Install/a.ztheme"))
        self.assertTrue(os.path.exists(path))

    def test_a_picture_cut_short_is_made_again(self):
        path = os.path.join(self.dir, "pngs.cpp")
        with open(path, "w") as f:
            f.write(PNGS.replace("@@FUNC@@", acp.PNG_FUNCS))
        exe = os.path.join(self.dir, "pngs")
        self.compile([path], exe)
        end = b"\0\0\0\0IEND\xae\x42\x60\x82"
        for n, data in (("whole", self.PNG + b"x" * 100 + end), ("cut", self.PNG + b"x" * 100), ("zeros", self.PNG + b"\0" * 100),
                        ("empty", b""), ("short", end)):
            with open(os.path.join(self.dir, n), "wb") as f:
                f.write(data)
        r = subprocess.run([exe, "whole", "cut", "zeros", "empty", "short", "missing"], cwd=self.dir, capture_output=True, text=True)
        self.assertEqual(r.stdout, "100000")
        with open(os.path.join(self.shellui, "src", "zt_mosaic.cpp"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("&& png_whole("), 3)

    def test_active_theme_is_written_only_when_it_changes(self):
        self.run_module("start", "install=" + self.pack("a.ztheme", {}))
        path = os.path.join(self.dir, "ps5", "active_theme.txt")
        os.utime(path, (1000, 1000))
        before = os.stat(path)
        self.run_module("start", "start")
        self.assertEqual((os.stat(path).st_mtime, os.stat(path).st_ino), (before.st_mtime, before.st_ino))
        out = self.run_module("start", "install=" + self.pack("b.ztheme", {}, title="Other"))
        with open(path) as f:
            self.assertEqual(f.read(), "Other\n", out)
        self.assertFalse(os.path.exists(path + ".part"))
        # nowhere to write: the file keeps its old text
        self.run_module("start", "limit=2", "use=Neon")
        with open(path) as f:
            self.assertEqual(f.read(), "Other\n")

    def test_two_apps_ask_for_the_fonts_at_once(self):
        with open(os.path.join(self.shellui, "src", "homeui_js_inject.cpp"), encoding="utf-8") as f:
            func = between(f.read(), "std::string font_table() {\n", "\n}\n")
        fonts = os.path.join(self.dir, "common", "font")
        os.makedirs(fonts)
        for i in range(60):
            with open(os.path.join(fonts, "SST-%02d.otf" % i), "w") as f:
                f.write("x")
        self.assertIn('"/system", "/system_ex", "/preinst"', func)
        func = func.replace('"/system", "/system_ex", "/preinst"', '"%s"' % self.dir)
        path = os.path.join(self.dir, "fonts.cpp")
        with open(path, "w") as f:
            f.write(FONTS.replace("@@FUNC@@", func))
        exe = os.path.join(self.dir, "fonts")
        self.compile([path, "-lpthread"], exe)
        for _ in range(20):
            r = subprocess.run([exe], capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr[-500:])
            self.assertRegex(r.stdout, r"same 1 fonts \d+")
            self.assertGreaterEqual(int(r.stdout.split()[-1]), 60)

    def test_a_big_file_is_sent_whole(self):
        with open(os.path.join(self.shellui, "src", "theme_web.cpp"), encoding="utf-8") as f:
            web = f.read()
        func = between(web, "bool send_all(int fd, const char *data, size_t size) {\n", "\n}\n") + \
            between(web, "bool g_fd_taken = false;", "\n") + \
            between(web, "pthread_mutex_t g_asset_lock", "void *asset_client(void *arg) {") + \
            between(web, "\n  AssetJob *j = (AssetJob *)arg;", "\n}\n") + acp.WHOLE_FUNCS
        path = os.path.join(self.dir, "whole.cpp")
        with open(path, "w") as f:
            f.write(WHOLE.replace("@@FUNC@@", func))
        exe = os.path.join(self.dir, "whole")
        self.compile([path, "-lpthread"], exe)
        sizes = (700, (1 << 20) + 1, 30 << 20)          # the original stopped at 24 MB
        for n in sizes:
            with open(os.path.join(self.dir, str(n)), "wb") as f:
                f.write(os.urandom(4096) * (n // 4096) + b"e" * (n % 4096))
        open(os.path.join(self.dir, "empty"), "w").close()
        r = subprocess.run([exe] + [str(n) for n in sizes] + ["empty", "missing", "."], cwd=self.dir, capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        lines = r.stdout.splitlines()
        for n, line, thread in zip(sizes, lines, (0, 1, 1)):
            want = 0
            with open(os.path.join(self.dir, str(n)), "rb") as f:
                for b in f.read() if n < 4096 else b"":
                    want = (want * 31 + b) % (1 << 64)
            self.assertIn("there 1 thread %d said %d got %d sum" % (thread, n, n), line)
            if n < 4096:
                self.assertTrue(line.endswith("sum %d" % want), line)
        for line in lines[3:]:
            self.assertIn("there 0 thread 0 said - got 0", line)


if __name__ == "__main__":
    unittest.main()
