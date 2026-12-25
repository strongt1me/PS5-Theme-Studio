#!/usr/bin/env bash
# Makes the PS5 payload SDK the releases are built with: the ready-made SDK v0.52 of EchoStretch/sdk with the start code
# of the official SDK (ps5-payload-dev/sdk, commit dfcd88c, 2026-12-23). That start code knows the firmware 14.42 and has
# three fixes v0.52 lacks: kernel_proc_copyin and kernel_proc_copyout could copy past the end of the data, and closing a
# library left dangling list entries. No ready-made SDK has it yet, so the one file it ends up in, target/lib/crt1.o, is
# built here from the source; every other file is the same in both.
#
# usage: build/make_sdk.sh --sdk DIR --source DIR
#   --sdk DIR     the ready-made SDK v0.52, unzipped; its target/lib/crt1.o is replaced
#   --source DIR  the source of ps5-payload-dev/sdk at the commit below (git checkout or unpacked archive; not changed)
#
# Needs make, clang-22 and lld-22 (Ubuntu 26.04): the compiler v0.52 was made with. Built with it, the source of v0.52
# gives the crt1.o of v0.52 byte for byte. Both files are checked against their SHA-256; run again on a finished SDK,
# the script changes nothing.
# SPDX-License-Identifier: GPL-3.0-or-later
set -euo pipefail

SDK_COMMIT=dfcd88c5b30c6afd60a8ee771e46fef23e6a6aa0
CRT_052=4c7fe24e7d4df7ee07b8ba71ac4a82ef36d3410cd56df65eea1e2e52977d0fc5    # crt1.o of v0.52
CRT_NEW=02bf9b020926914a4d2d2450aca0dc5c616a577cd38f97efaa30159f1b1232d2    # crt1.o of SDK_COMMIT
LLVM="${ZT_SDK_LLVM:-/usr/lib/llvm-22/bin}"

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
sha() { sha256sum "$1" | cut -d' ' -f1; }

SDK= SOURCE=
while [[ $# -gt 0 ]]; do
  case "$1" in
    --sdk)     SDK="${2:?}"; shift 2 ;;
    --source)  SOURCE="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,14p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *)         die "unknown option: $1" ;;
  esac
done
[[ -n "${SDK}" && -n "${SOURCE}" ]] || die "usage: build/make_sdk.sh --sdk DIR --source DIR"

CRT="${SDK}/target/lib/crt1.o"
[[ -f "${CRT}" ]] || die "no PS5 payload SDK in ${SDK} (target/lib/crt1.o is missing)"
case "$(sha "${CRT}")" in
  "${CRT_NEW}") echo "SDK: ${SDK} has the start code of ${SDK_COMMIT:0:7} (firmware 14.42) already"; exit 0 ;;
  "${CRT_052}") ;;
  *) die "${SDK} is not the ready-made SDK v0.52 of EchoStretch/sdk (its crt1.o is another one)" ;;
esac
grep -q 'case 0x14420000:' "${SOURCE}/crt/kernel.c" 2>/dev/null \
  && grep -q 'plen = len - i;' "${SOURCE}/crt/kernel_procio.c" 2>/dev/null \
  || die "${SOURCE} is not the source of ps5-payload-dev/sdk at ${SDK_COMMIT}"
[[ -x "${LLVM}/clang" && -x "${LLVM}/ld.lld" ]] || die "clang-22 and lld-22 are needed (not in ${LLVM})"

TMP="$(mktemp -d)"
trap 'rm -rf "${TMP}"' EXIT
cp -R "${SOURCE}/crt" "${SOURCE}/include" "${SOURCE}/Makefile.inc" "${TMP}/"
# LLVM_CONFIG: Makefile.inc looks for llvm-config, which clang-22 does not bring; the tools are named here instead
make -s -C "${TMP}/crt" clean LLVM_CONFIG=true >/dev/null
make -s -C "${TMP}/crt" crt1.o LLVM_CONFIG=true CC="${LLVM}/clang" LD="${LLVM}/ld.lld" >"${TMP}/log" 2>&1 \
  || { cat "${TMP}/log" >&2; die "crt1.o could not be built"; }
GOT="$(sha "${TMP}/crt/crt1.o")"
[[ "${GOT}" == "${CRT_NEW}" ]] \
  || die "crt1.o came out as ${GOT}, not ${CRT_NEW} (another compiler than clang 22.1.2? $("${LLVM}/clang" --version | head -1))"
install -m 755 "${TMP}/crt/crt1.o" "${CRT}"
echo "SDK: ${SDK} is v0.52 with the start code of ${SDK_COMMIT:0:7} (firmware 14.42) now"
