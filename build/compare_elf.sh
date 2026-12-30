#!/usr/bin/env bash
# compare_elf.sh A.elf B.elf : size, ELF header, program headers, sections and brand strings side by side.
set -uo pipefail
[ $# -eq 2 ] || { echo "usage: compare_elf.sh A.elf B.elf" >&2; exit 2; }
A="$1"; B="$2"
for f in "$A" "$B"; do [ -r "$f" ] || { echo "ERROR: cannot read $f" >&2; exit 2; }; done
for c in readelf strings; do command -v "$c" > /dev/null || { echo "ERROR: $c is missing (binutils)" >&2; exit 2; }; done
for f in "$A" "$B"; do readelf -h "$f" > /dev/null 2>&1 || { echo "ERROR: $f is not an ELF" >&2; exit 2; }; done
T=$(mktemp -d) || exit 2
trap 'rm -r "$T"' EXIT
for f in "$A" "$B"; do
  echo "=== $f"
  echo "size   : $(stat -c %s "$f")"
  echo "sha256 : $(sha256sum "$f" | cut -d' ' -f1)"
  readelf -h "$f" | grep -E 'Class|Data:|OS/ABI|Type:|Machine|Entry point|Number of program|Number of section'
done
echo
echo "=== program headers (A vs B)"
diff <(readelf -lW "$A" | sed -E 's/^ +//') <(readelf -lW "$B" | sed -E 's/^ +//') && echo "identical"
echo
echo "=== section list (A vs B): name type size"
diff <(readelf -SW "$A" | sed -nE 's/^ *\[ *[0-9]+\] +([^ ]+) +([A-Z_]+) +[0-9a-f]+ +[0-9a-f]+ +([0-9a-f]+).*/\1 \2 \3/p') \
     <(readelf -SW "$B" | sed -nE 's/^ *\[ *[0-9]+\] +([^ ]+) +([A-Z_]+) +[0-9a-f]+ +[0-9a-f]+ +([0-9a-f]+).*/\1 \2 \3/p') && echo "identical"
echo
echo "=== brand / version strings (A vs B)"
diff <(strings -a "$A" | grep -E '0\.1\.[0-9]+-alpha|ZhiThemes by|Welcome to ZhiThemes|modified|itsRealZhi|ko-fi' | sort -u) \
     <(strings -a "$B" | grep -E '0\.1\.[0-9]+-alpha|ZhiThemes by|Welcome to ZhiThemes|modified|itsRealZhi|ko-fi' | sort -u) && echo "identical"
echo
echo "=== all printable strings only in A / only in B (counts)"
strings -a "$A" | sort -u > "$T/a.txt"; strings -a "$B" | sort -u > "$T/b.txt"
echo "only in A: $(comm -23 "$T/a.txt" "$T/b.txt" | wc -l)   only in B: $(comm -13 "$T/a.txt" "$T/b.txt" | wc -l)   common: $(comm -12 "$T/a.txt" "$T/b.txt" | wc -l)"
echo "--- sample only in A (user ELF):"; comm -23 "$T/a.txt" "$T/b.txt" | head -12 | cut -c1-160
echo "--- sample only in B:"; comm -13 "$T/a.txt" "$T/b.txt" | head -12 | cut -c1-160
