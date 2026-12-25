#!/usr/bin/env bash
# Builds ZhiThemes.elf (PS5 Theme Studio edition) inside WSL with the PS5 payload SDK v0.52 plus the
# firmware 14.42 (build/make_sdk.sh).
#
#   build_elf.sh [--editor FILE] [--themejs FILE] [--out FILE] [--clean] [--baseline] [--diag] [--jobs N]
#                [--sdk DIR] [--work DIR] [--epoch N]
#
#   --diag      ZhiThemes' diagnostic build (CMake ZT_DIAG=ON): every start-up step of the module and the
#               payload is written to the log at once, processes and ShellUI threads are logged around the
#               injection; output defaults to release/ZhiThemes-Creator-diag.elf (own build folder)
#   --editor    the editor page that gets embedded (default: ../app/editor.html)
#   --themejs   the theme script that gets embedded (default: ../app/theme.js)
#   --out       where the ELF is written (default: ../release/ZhiThemes-Creator.elf)
#   --hsm DIR   the folder with the fetched source of Home Screen Manager (and LiveShell), which are built and
#               embedded (default: ~/.ps5-theme-studio/homescreenmanager/<v>/, see build/homescreen_bundle.py)
#   --clean     start from an empty CMake build folder
#   --baseline  build the UNMODIFIED upstream tree (no patches, upstream editor/theme.js)
#               to compare against a known ELF; output defaults to release/baseline-ZhiThemes.elf
#   --sdk DIR   the PS5 payload SDK (default: PS5_PAYLOAD_SDK, else /opt/ps5-payload-sdk)
#   --work DIR  the build folder (default: ZT_WORK, else ~/ps5-theme-creator-build)
#   --epoch N   the build time in the ELF, seconds since 1970 (default: SOURCE_DATE_EPOCH, else BUILD_EPOCH
#               of build/studio_release.py): the same source and the same epoch give the same ELF, byte for byte
#
# Environment overrides: PS5_PAYLOAD_SDK, ZT_UPSTREAM, ZT_WORK, ZT_LLVM (18 = clang-18 hybrid, default;
# system = whatever llvm-config is on PATH), SOURCE_DATE_EPOCH. A value set outside wins over build/local.env,
# an option wins over both.  No network, no sudo.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJ="$(cd "${HERE}/.." && pwd)"
# machine-specific settings (not committed): PS5_PAYLOAD_SDK=..., ZT_UPSTREAM=..., ZT_WORK=...
# A value given from outside (environment) is kept: local.env only fills in what is not set.
OUTSIDE=()
for v in PS5_PAYLOAD_SDK ZT_UPSTREAM ZT_WORK ZT_LLVM SOURCE_DATE_EPOCH; do
  [[ -n "${!v:-}" ]] && OUTSIDE+=("${v}=${!v}")
done
[[ -f "${HERE}/local.env" ]] && . "${HERE}/local.env"
for kv in "${OUTSIDE[@]+"${OUTSIDE[@]}"}"; do printf -v "${kv%%=*}" '%s' "${kv#*=}"; done
UPSTREAM="${ZT_UPSTREAM:-${PROJ}/upstream/ZhiThemes-0.1.1-alpha}"
JOBS=4
CLEAN=0
BASELINE=0
DIAG=0
EDITOR_HTML="${PROJ}/app/editor.html"
THEME_JS="${PROJ}/app/theme.js"
HSM_DIR=""
OUT=""

log() { printf '\n==> %s\n' "$*"; }
die() { printf '[error] %s\n' "$*" >&2; exit 1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --editor)   EDITOR_HTML="$2"; shift 2 ;;
    --themejs)  THEME_JS="$2"; shift 2 ;;
    --hsm)      HSM_DIR="$2"; shift 2 ;;
    --out)      OUT="$2"; shift 2 ;;
    --clean)    CLEAN=1; shift ;;
    --baseline) BASELINE=1; shift ;;
    --diag)     DIAG=1; shift ;;
    --jobs)     JOBS="$2"; shift 2 ;;
    --sdk)      PS5_PAYLOAD_SDK="$2"; shift 2 ;;
    --work)     ZT_WORK="$2"; shift 2 ;;
    --epoch)    SOURCE_DATE_EPOCH="$2"; shift 2 ;;
    -h|--help)  sed -n '2,26p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done
[[ "${BASELINE}" -eq 1 && "${DIAG}" -eq 1 ]] && die "--baseline and --diag cannot be combined"
export PS5_PAYLOAD_SDK="${PS5_PAYLOAD_SDK:-/opt/ps5-payload-sdk}"
WORK="${ZT_WORK:-${HOME}/ps5-theme-creator-build}"
LLVM_MODE="${ZT_LLVM:-18}"

# The build time in the ELF (__DATE__ / __TIME__, shown in the log and on /version): fixed, so that the same
# source gives the same ELF. Without a value: the release's own, BUILD_EPOCH in build/studio_release.py, so that
# building a release tag again gives the published ELF.
if [[ -z "${SOURCE_DATE_EPOCH:-}" ]]; then
  SOURCE_DATE_EPOCH="$(python3 -c "import sys; sys.path.insert(0, '${HERE}'); import studio_release as r; print(r.BUILD_EPOCH)")" \
    || die "no build time: BUILD_EPOCH missing in build/studio_release.py (or pass --epoch N)"
fi
[[ "${SOURCE_DATE_EPOCH}" =~ ^[0-9]+$ ]] || die "--epoch / SOURCE_DATE_EPOCH must be seconds since 1970: ${SOURCE_DATE_EPOCH}"
export SOURCE_DATE_EPOCH
BUILD_DATE="$(LC_ALL=C date -u -d "@${SOURCE_DATE_EPOCH}" '+%b %e %Y')"   # like __DATE__: "Dec 18 2026", "Dec  1 2026"
BUILD_TIME="$(LC_ALL=C date -u -d "@${SOURCE_DATE_EPOCH}" '+%H:%M:%S')"  # like __TIME__, in UTC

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
  HSM_VERSION="$(python3 -c "import sys; sys.path.insert(0, '${HERE}'); import homescreen_bundle as h; print(h.VERSION)")"
  HSM_TAR="$(python3 -c "import sys; sys.path.insert(0, '${HERE}'); import homescreen_bundle as h; print(h.UPSTREAM_TAR)")"
  HSM_DIR="${HSM_DIR:-${HOME}/.ps5-theme-studio/homescreenmanager/${HSM_VERSION}}"
  LS_TAR="$(python3 -c "import sys; sys.path.insert(0, '${HERE}'); import homescreen_bundle as h; print(h.LS_TAR)")"
  for f in "${HSM_TAR}" "${LS_TAR}"; do
    [[ -f "${HSM_DIR}/${f}" ]] || die "the source of Home Screen Manager and LiveShell is not complete in ${HSM_DIR}: ${f} (python build/homescreen_bundle.py fetch)"
  done
fi

# ---------------------------------------------------------------- preconditions
[[ -d "${UPSTREAM}/src/source" && -d "${UPSTREAM}/theme" ]] || die "upstream source not found: ${UPSTREAM}"
HOMEBREW_LIBS=(libz.a libcurl.a libpsl.a libssl.a libcrypto.a)
sdk_complete() {
  [[ -x "$1/bin/prospero-cmake" && -f "$1/target/lib/libc++.a" && -d "$1/target/include/c++/v1" ]] || return 1
  local f; for f in "${HOMEBREW_LIBS[@]}"; do [[ -f "$1/target/user/homebrew/lib/${f}" ]] || return 1; done
}
sdk_trouble() {  # what is wrong with the SDK, and complete SDKs elsewhere on this machine
  local d found=()
  for d in /opt/ps5-payload-sdk* "${HOME}"/ps5-payload-sdk* "${HOME}"/*/ps5-payload-sdk "${HOME}"/*/*/ps5-payload-sdk; do
    [[ -d "${d}" && "$(readlink -f "${d}")" != "$(readlink -f "${PS5_PAYLOAD_SDK}")" ]] && sdk_complete "${d}" && found+=("${d}")
  done
  printf '[error] %s\n' "$1" >&2
  if [[ ${#found[@]} -gt 0 ]]; then
    printf '        complete SDKs on this machine:\n' >&2
    printf '          %s\n' "${found[@]}" >&2
    printf '        use one: PS5_PAYLOAD_SDK=... in build/local.env, or --sdk DIR (build_elf.ps1 -Sdk DIR)\n' >&2
  else
    printf '        no complete SDK found under /opt or %s (no downloads here)\n' "${HOME}" >&2
  fi
  exit 1
}
[[ -x "${PS5_PAYLOAD_SDK}/bin/prospero-cmake" ]] || sdk_trouble "prospero-cmake not found in PS5_PAYLOAD_SDK=${PS5_PAYLOAD_SDK}"
for f in "${HOMEBREW_LIBS[@]}"; do
  [[ -f "${PS5_PAYLOAD_SDK}/target/user/homebrew/lib/${f}" ]] || sdk_trouble "the SDK ${PS5_PAYLOAD_SDK} lacks target/user/homebrew/lib/${f}"
done
[[ -f "${PS5_PAYLOAD_SDK}/target/lib/libc++.a" && -d "${PS5_PAYLOAD_SDK}/target/include/c++/v1" ]] || sdk_trouble "the SDK ${PS5_PAYLOAD_SDK} lacks the C++ runtime"
# the build folder must belong to this user: folders made by root (a build run with sudo, or a backup unpacked
# as root, which creates the missing parent folders as root) cannot be written to
if [[ -d "${WORK}" ]]; then
  FOREIGN="$(find "${WORK}" ! -type l \( ! -user "$(id -u)" -o ! -writable \) -print -quit 2>/dev/null || true)"
  if [[ -n "${FOREIGN}" ]]; then
    printf '[error] the build folder has files this user (%s) cannot replace, e.g.\n          %s\n' "$(id -un)" "${FOREIGN}" >&2
    printf '        give it back (Windows, PowerShell):\n          wsl -d %s -u root -- chown -R %s:%s %s\n' \
      "${WSL_DISTRO_NAME:-<distro>}" "$(id -un)" "$(id -gn)" "${WORK}" >&2
    printf '        or build in another folder: --work DIR (build_elf.ps1 -Work DIR)\n' >&2
    exit 1
  fi
fi
for c in cmake ninja python3 rsync dos2unix strings sha256sum rev; do command -v "${c}" >/dev/null || die "missing tool: ${c}"; done
# upstream's CMake asks for it although the zhithemes target embeds none of the converted icons
command -v rsvg-convert >/dev/null || command -v magick >/dev/null || command -v convert >/dev/null \
  || die "missing tool: rsvg-convert (package librsvg2-bin)"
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
  # Home Screen Manager (lazyboy6791, GPL-3.0), built here from its source with only the fonts that have a free
  # license, and LiveShell (ZiZc3, GPL-3.0), built here from its unchanged source in a copy of the original ZhiThemes
  # tree: the payload starts both (apply_creator_patches.py, patch 11)
  python3 "${HERE}/homescreen_bundle.py" build "${WORK}/hsm" "${HSM_DIR}" "${PS5_PAYLOAD_SDK}"
  python3 "${HERE}/homescreen_bundle.py" build-liveshell "${WORK}/hsm" "${UPSTREAM}" "${HSM_DIR}" "${PS5_PAYLOAD_SDK}"
  python3 "${HERE}/homescreen_bundle.py" header "${WORK}/hsm" "${SRC}/source/zhithemes/source/zt_homescreen_elf.hpp"
  # their source goes with every release (GPL-3.0 section 6): it has to be there
  python3 "${HERE}/homescreen_bundle.py" check-source "${HSM_DIR}"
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
  # and the build time of SOURCE_DATE_EPOCH instead of the clock (clang 18 does not read SOURCE_DATE_EPOCH itself)
  NEW_PATHS="$(printf 'add_compile_options("-ffile-prefix-map=%s=/build" "-ffile-prefix-map=%s=/sdk")\n' "${WORK}" "${PS5_PAYLOAD_SDK}"
               printf 'add_compile_options("-Wno-builtin-macro-redefined" "-D__DATE__=\\"%s\\"" "-D__TIME__=\\"%s\\"")\n' "${BUILD_DATE}" "${BUILD_TIME}")"
  # rewritten only when it changes: CMake configures again when this file is newer than its last run
  [[ -f "${PATHS_CMAKE}" && "$(cat "${PATHS_CMAKE}")" == "${NEW_PATHS}" ]] || printf '%s\n' "${NEW_PATHS}" > "${PATHS_CMAKE}"
  echo "build time in the ELF: ${BUILD_DATE} ${BUILD_TIME} UTC (SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH})"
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
  echo "-- Home Screen Manager and LiveShell inside (started by the payload) --"
  sed -n 's/^#define ZT_\(HH\|LS\)_\(VERSION\|SHA256\) /\1 \2 /p' "${SRC}/source/zhithemes/source/zt_homescreen_elf.hpp"
  python3 - "${OUT}" "${WORK}/hsm/out/HomeScreenManager.elf" "${WORK}/hsm/out/liveshell.elf" <<'EOF' || die "Home Screen Manager or LiveShell is not inside the ELF"
import sys
out = open(sys.argv[1], "rb").read()
for path in sys.argv[2:]:
    part = open(path, "rb").read()
    at = out.find(part)
    if at < 0:
        sys.exit(1)
    print("%s: found at offset 0x%x (%d bytes)" % (path.rsplit("/", 1)[-1], at, len(part)))
EOF
fi
echo "done."
