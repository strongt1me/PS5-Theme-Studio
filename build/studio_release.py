"""Version and update source of the PS5 payload of PS5 Theme Studio (one place for both).

apply_creator_patches.py builds them into the payload and the ShellUI module; tools/make_update.py
writes update/latest.json for them. A new release: tools/release.py (bump, build, check, stage, publish;
see README, "Releasing an update").
"""

# shown on the PS5 and in the Studio; tools/release.py bump writes it into every other place that names it
# (tests/test_release.py fails when one differs)
VERSION = "1.0.10"
# what the console compares: an update is a higher BUILD. PS5 Theme Studio builds start at 1000,
# above every ZhiThemes build, and the payload never installs an update below that.
BUILD = 1010
# the build time written into the ELF (__DATE__ / __TIME__), seconds since 1970, UTC: fixed per release, so the
# same source always gives the same ELF, byte for byte (build/build_elf.sh). tools/release.py bump sets it.
BUILD_EPOCH = 1798072064
FIRST_BUILD = 1000
# the ZhiThemes version the payload is based on (kept in the start notification and the logs)
BASE_VERSION = "0.1.1-alpha"

REPO = "strongt1me/PS5-Theme-Studio"
BRANCH = "main"
MANIFEST_URL = "https://raw.githubusercontent.com/%s/%s/update/latest.json" % (REPO, BRANCH)
DOWNLOAD_PREFIX = "https://github.com/%s/releases/download/" % REPO
# the project page: Options > PS5 Theme Studio > About opens it in the PS5 browser
HOMEPAGE = "https://github.com/%s" % REPO
# the ELF of a release, as the payload manager entry and the release asset are named
ASSET = "PS5-Theme-Studio-%s.elf"
# the text that is signed starts with this line (an update signed for ZhiThemes never fits)
SIGNED_TAG = "PS5-Theme-Studio-update"
# the public half of the update key (Ed25519, hex); the private half stays on the publisher's PC
PUBLIC_KEY_FILE = "update_public_key.txt"


def public_key(build_dir):
    import os
    with open(os.path.join(build_dir, PUBLIC_KEY_FILE), encoding="ascii") as f:
        key = bytes.fromhex(f.read().strip())
    if len(key) != 32:
        raise ValueError("%s: an Ed25519 public key has 32 bytes, this one %d" % (PUBLIC_KEY_FILE, len(key)))
    return key
