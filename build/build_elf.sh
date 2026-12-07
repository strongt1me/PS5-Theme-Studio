#!/usr/bin/env bash
# Builds ZhiThemes.elf (PS5 Theme Studio edition) inside WSL with the PS5 payload SDK v0.50.
#
#   build_elf.sh [--editor FILE] [--themejs FILE] [--out FILE] [--clean] [--baseline] [--diag] [--jobs N]
#
#   --diag      ZhiThemes' diagnostic build (CMake ZT_DIAG=ON): every start-up step of the module and the
#               payload is written to the log at once, processes and ShellUI threads are logged around the
#               injection; output defaults to release/ZhiThemes-Creator-diag.elf (own build folder)
#   --editor    the editor page that gets embedded (default: ../app/editor.html)
#   --themejs   the theme script that gets embedded (default: ../app/theme.js)
#   --out       where the ELF is written (default: ../release/ZhiThemes-Creator.elf)
#   --homehider the official HomeHider.elf that gets embedded (default: ~/.ps5-theme-studio/homehider/<v>/,
#               see build/homehider_bundle.py; checked against its SHA-256)
#   --clean     start from an empty CMake build folder
#   --baseline  build the UNMODIFIED upstream tree (no patches, upstream editor/theme.js)
#               to compare against a known ELF; output defaults to release/baseline-ZhiThemes.elf
#
# Environment overrides: PS5_PAYLOAD_SDK, ZT_UPSTREAM, ZT_WORK, ZT_LLVM (18 = clang-18 hybrid, default;
# system = whatever llvm-config is on PATH).  No network, no sudo.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJ="$(cd "${HERE}/.." && pwd)"
# machine-specific settings (not committed): PS5_PAYLOAD_SDK=..., ZT_UPSTREAM=..., ZT_WORK=...
[[ -f "${HERE}/local.env" ]] && . "${HERE}/local.env"
UPSTREAM="${ZT_UPSTREAM:-${PROJ}/upstream/ZhiThemes-0.1.1-alpha}"
export PS5_PAYLOAD_SDK="${PS5_PAYLOAD_SDK:-/opt/ps5-payload-sdk}"
WORK="${ZT_WORK:-${HOME}/ps5-theme-creator-build}"
LLVM_MODE="${ZT_LLVM:-18}"
JOBS=4
CLEAN=0
BASELINE=0
DIAG=0
EDITOR_HTML="${PROJ}/app/editor.html"
THEME_JS="${PROJ}/app/theme.js"
HOMEHIDER=""
OUT=""

log() { printf '\n==> %s\n' "$*"; }
die() { printf '[error] %s\n' "$*" >&2; exit 1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --editor)   EDITOR_HTML="$2"; shift 2 ;;
    --themejs)  THEME_JS="$2"; shift 2 ;;
    --homehider) HOMEHIDER="$2"; shift 2 ;;
    --out)      OUT="$2"; shift 2 ;;
    --clean)    CLEAN=1; shift ;;
    --baseline) BASELINE=1; shift ;;
    --diag)     DIAG=1; shift ;;
    --jobs)     JOBS="$2"; shift 2 ;;
    -h|--help)  sed -n '2,19p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done
[[ "${BASELINE}" -eq 1 && "${DIAG}" -eq 1 ]] && die "--baseline and --diag cannot be combined"

if [[ "${BASELINE}" -eq 1 ]]; then
  FLAVOR=baseline
  OUT="${OUT:-${PROJ}/release/baseline-ZhiThemes.elf}"
else
  FLAVOR=creator
  if [[ "${DIAG}" -eq 1 ]]; then
    OUT="${OUT:-${PROJ}/release/ZhiThemes-Creator-diag.elf}"
  else
    OUT="${OUT:-${PROJ}/release/ZhiThemes-Creator.elf}"
  fi
  [[ -f "${EDITOR_HTML}" ]] || die "editor page not found: ${EDITOR_HTML}"
  [[ -f "${THEME_JS}" ]]    || die "theme script not found: ${THEME_JS}"
  HH_VERSION="$(python3 -c "import sys; sys.path.insert(0, '${HERE}'); import homehider_bundle as h; print(h.VERSION)")"
  HOMEHIDER="${HOMEHIDER:-${HOME}/.ps5-theme-studio/homehider/${HH_VERSION}/HomeHider.elf}"
  [[ -f "${HOMEHIDER}" ]] || die "HomeHider.elf not found: ${HOMEHIDER} (python build/homehider_bundle.py fetch)"
fi

# ---------------------------------------------------------------- preconditions
[[ -d "${UPSTREAM}/src/source" && -d "${UPSTREAM}/theme" ]] || die "upstream source not found: ${UPSTREAM}"
[[ -x "${PS5_PAYLOAD_SDK}/bin/prospero-cmake" ]] || die "prospero-cmake not found in PS5_PAYLOAD_SDK=${PS5_PAYLOAD_SDK}"
for f in libz.a libcurl.a libpsl.a libssl.a libcrypto.a; do
  [[ -f "${PS5_PAYLOAD_SDK}/target/user/homebrew/lib/${f}" ]] || die "SDK lacks homebrew/lib/${f} (no downloads here)"
done
[[ -f "${PS5_PAYLOAD_SDK}/target/lib/libc++.a" && -d "${PS5_PAYLOAD_SDK}/target/include/c++/v1" ]] || die "SDK lacks the C++ runtime"
for c in cmake ninja python3 rsync dos2unix strings sha256sum; do command -v "${c}" >/dev/null || die "missing tool: ${c}"; done
python3 -c "import elftools" 2>/dev/null || die "python3 pyelftools missing (needed by check_dlsym.py)"

# ---------------------------------------------------------------- LLVM selection
# The SDK wrappers find clang/ld.lld/llvm-* through `prospero-llvm-config --bindir`, which honours $LLVM_CONFIG.
# Upstream is built with clang 18. Here only clang-18/lld-18 are installed, so a private bindir mixes them with the
# llvm-ar/nm/objcopy/strip/ranlib of a newer installed LLVM (object-file tools only).
if [[ "${LLVM_MODE}" == "18" ]]; then
  [[ -x /usr/lib/llvm-18/bin/clang ]] || die "clang-18 not installed (set ZT_LLVM=system to use the default LLVM)"
  TOOLS_FROM=""
  for v in 19 20 21 22; do
    [[ -x "/usr/lib/llvm-${v}/bin/llvm-nm" ]] && { TOOLS_FROM="/usr/lib/llvm-${v}/bin"; break; }
  done
  [[ -n "${TOOLS_FROM}" ]] || die "no LLVM with llvm-nm/llvm-ar found next to clang-18"
  SHIM="${WORK}/llvm18-shim"
  mkdir -p "${SHIM}/bin"
  for t in clang clang++ clang-cpp ld.lld lld; do ln -sf "/usr/lib/llvm-18/bin/${t}" "${SHIM}/bin/${t}"; done
  for t in llvm-ar llvm-nm llvm-objcopy llvm-strip llvm-ranlib; do ln -sf "${TOOLS_FROM}/${t}" "${SHIM}/bin/${t}"; done
  CLANG_VER="$(/usr/lib/llvm-18/bin/clang --version | sed -n '1s/.*version \([0-9.]*\).*/\1/p')"
  cat > "${SHIM}/llvm-config" <<EOF
#!/usr/bin/env bash
case "\$1" in
  --bindir) echo "${SHIM}/bin" ;;
  --version) echo "${CLANG_VER}" ;;
  --prefix) echo "/usr/lib/llvm-18" ;;
  *) exit 1 ;;
esac
EOF
  chmod +x "${SHIM}/llvm-config"
  export LLVM_CONFIG="${SHIM}/llvm-config"
  echo "LLVM: clang ${CLANG_VER} + object tools from ${TOOLS_FROM}"
else
  echo "LLVM: system default (${LLVM_CONFIG:-llvm-config on PATH})"
fi
export PATH="${PS5_PAYLOAD_SDK}/bin:${PATH}"

# ---------------------------------------------------------------- working copy
TREE="${WORK}/src-${FLAVOR}"
log "Sync upstream -> ${TREE}"
mkdir -p "${TREE}"
rsync -a --delete --exclude 'src/build/' --exclude 'src/build-diag/' "${UPSTREAM}/" "${TREE}/"
find "${TREE}" \( -name '*.sh' -o -name '*.py' \) -type f -print0 | xargs -0 -r dos2unix -q
chmod +x "${TREE}/src/scripts/"*.sh 2>/dev/null || true

if [[ "${FLAVOR}" == "creator" ]]; then
  log "Patches (brand + self-update)"
  python3 "${HERE}/apply_creator_patches.py" "${TREE}"
  log "Embedded inputs"
  cp -f "${EDITOR_HTML}" "${TREE}/theme/editor.html"
  cp -f "${THEME_JS}"    "${TREE}/theme/theme.js"
  echo "editor : ${EDITOR_HTML} ($(stat -c %s "${EDITOR_HTML}") bytes)"
  echo "theme  : ${THEME_JS} ($(stat -c %s "${THEME_JS}") bytes)"
fi

# ---------------------------------------------------------------- embedded headers (as scripts/build_zhithemes.sh)
THEME="${TREE}/theme"
SRC="${TREE}/src"
log "Generate embedded headers"
python3 "${THEME}/make_factory.py" "${THEME}/theme.js" "${THEME}/theme_factory.js"
python3 "${THEME}/gen_theme_header.py" "${THEME}/theme_factory.js" "${SRC}/source/shellui/include/theme_default_js.hpp" kThemeDefaultJs
python3 "${THEME}/gen_theme_header.py" "${THEME}/editor.html" "${SRC}/source/shellui/include/theme_web_page.hpp" kThemeWebPage
python3 "${THEME}/gen_particles_header.py" "${THEME}/particles" "${SRC}/source/shellui/include/zt_particle_textures.hpp"
if [[ "${FLAVOR}" == "creator" ]]; then
  # Home Hider (Euphoric-Dev, GPL-3.0), unchanged: the payload starts it (apply_creator_patches.py, patch 11)
  python3 "${HERE}/homehider_bundle.py" header "${HOMEHIDER}" "${SRC}/source/zhithemes/source/zt_homehider_elf.hpp"
  # its source goes with every release (GPL-3.0 section 6): it has to be there, next to the ELF
  python3 "${HERE}/homehider_bundle.py" check-source "$(dirname "${HOMEHIDER}")"
fi

# ---------------------------------------------------------------- configure + build
# kstuff.elf is only an input of the OnionHEN bootstrapper; the zhithemes target does not embed it, so a local
# stub file satisfies the cache variable and nothing is downloaded.
mkdir -p "${WORK}/stubs"
[[ -f "${WORK}/stubs/kstuff.elf" ]] || printf 'OnionHEN-STUB:kstuff.elf\0' > "${WORK}/stubs/kstuff.elf"
if [[ "${DIAG}" -eq 1 ]]; then BUILD="${SRC}/build-diag"; DIAG_FLAG=ON; else BUILD="${SRC}/build"; DIAG_FLAG=OFF; fi
[[ "${CLEAN}" -eq 1 ]] && rm -rf "${BUILD}"
# No paths of the build machine in a published ELF: no RUNPATH (the PS5's loaders do not read it; it only named
# the build folders) and __FILE__ in log lines relative to /build and /sdk. CMAKE_PROJECT_INCLUDE runs after every
# project() call, so the option reaches subprojects that set their own CMAKE_C_FLAGS. Not for --baseline.
PATH_ARGS=()
if [[ "${FLAVOR}" == "creator" ]]; then
  PATHS_CMAKE="${WORK}/creator-paths.cmake"
  printf 'add_compile_options("-ffile-prefix-map=%s=/build" "-ffile-prefix-map=%s=/sdk")\n' "${WORK}" "${PS5_PAYLOAD_SDK}" > "${PATHS_CMAKE}"
  PATH_ARGS=(-DCMAKE_SKIP_RPATH=ON "-DCMAKE_PROJECT_INCLUDE=${PATHS_CMAKE}")
fi
# CMake keeps the compiler and SDK of its first run: another SDK or LLVM setting needs a fresh folder
CFG_STAMP="sdk=${PS5_PAYLOAD_SDK} llvm=${LLVM_MODE} paths=${#PATH_ARGS[@]}"
if [[ -f "${BUILD}/.creator-config" && "$(cat "${BUILD}/.creator-config")" != "${CFG_STAMP}" ]]; then
  log "SDK or LLVM setting changed: starting from an empty build folder"
  rm -rf "${BUILD}"
fi
if [[ ! -f "${BUILD}/build.ninja" ]]; then
  log "Configure (Release, ZT_DIAG=${DIAG_FLAG})"
  mkdir -p "${BUILD}"
  prospero-cmake -S "${SRC}/source" -B "${BUILD}" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DZT_DIAG="${DIAG_FLAG}" \
    -DONIONHEN_KSTUFF_ELF="${WORK}/stubs/kstuff.elf" \
    -DPS5_PAYLOAD_SDK="${PS5_PAYLOAD_SDK}" \
    "${PATH_ARGS[@]}"
fi
printf '%s' "${CFG_STAMP}" > "${BUILD}/.creator-config"
log "Build target zhithemes (-j${JOBS})"
cmake --build "${BUILD}" -j"${JOBS}" --target zhithemes

if [[ "${DIAG}" -eq 1 ]]; then ELF="${BUILD}/bin/ZhiThemes-diag.elf"; else ELF="${BUILD}/bin/ZhiThemes.elf"; fi
[[ -f "${ELF}" ]] || die "build finished but ${ELF} is missing"
mkdir -p "$(dirname "${OUT}")"
cp -f "${ELF}" "${OUT}"

# ---------------------------------------------------------------- report
log "Result"
echo "file   : ${OUT}"
echo "size   : $(stat -c %s "${OUT}") bytes"
echo "sha256 : $(sha256sum "${OUT}" | cut -d' ' -f1)"
echo "-- version / brand strings --"
strings -a "${OUT}" | grep -oE '.{0,40}(modified: PS5 Theme Studio|Welcome to (ZhiThemes|PS5 Theme Studio)).{0,40}' | sort -u | head -10
echo "-- update URLs in the ELF (expect PS5-Theme-Studio only, no itsRealZhi) --"
strings -a "${OUT}" | grep -E 'raw\.githubusercontent\.com/|releases/download' | sort -u || true
if [[ "${FLAVOR}" == "creator" ]]; then
  echo "-- paths of this machine in the ELF (expect none) --"
  LEAKS="$(strings -a "${OUT}" | grep -F -e "${WORK}" -e "${HOME}/" -e "${PS5_PAYLOAD_SDK}" | sort -u || true)"
  [[ -z "${LEAKS}" ]] || { printf '%s\n' "${LEAKS}" | head -5; die "the ELF contains paths of the build machine"; }
  echo "none"
  echo "-- Home Hider inside (started by the payload) --"
  sed -n 's/^#define ZT_HH_\(VERSION\|SHA256\) /\1 /p' "${SRC}/source/zhithemes/source/zt_homehider_elf.hpp"
  python3 - "${OUT}" "${HOMEHIDER}" <<'EOF' || die "Home Hider is not inside the ELF"
import sys
out, hh = (open(p, "rb").read() for p in sys.argv[1:3])
at = out.find(hh)
if at < 0:
    sys.exit(1)
print("found at offset 0x%x (%d bytes, unchanged)" % (at, len(hh)))
EOF
fi
echo "done."
