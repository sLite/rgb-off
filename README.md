# rgb-off

Sets the ASUS TUF RTX 4090, Logitech G512, and B550 AORUS ELITE V2 lighting on
`server.local.slite.org` to static black once at boot. The RPM is
self-contained for OpenRGB: it bundles OpenRGB 1.1 (commit `8e16de2`),
extracted at build time from the
[official AppImage](https://codeberg.org/OpenRGB/OpenRGB/releases/download/release_1.1/OpenRGB_1.1_x86_64_8e16de2.AppImage)
with the libraries the AppImage bundles.

## Behaviour

`rgb-off.service` (oneshot, after `systemd-modules-load` and
`nvidia-persistenced`) copies the packaged OpenRGB settings from
`/etc/rgb-off/openrgb/` to `/run/rgb-off/openrgb/`, because OpenRGB rewrites
its settings and writes logs into its config directory. It then selects the
three devices by name and applies black to each in a separate OpenRGB
invocation with that config directory. It waits for all three for up to five
attempts with five-second delays; commands time out after twelve seconds. If
devices are still missing on the fifth attempt (for example the keyboard is
unplugged), it applies black to the detected ones, logs the missing ones as a
warning, and succeeds; it fails only if none were detected or a command fails.
Four commands per attempt plus delays take at most 260 seconds, within the
service's 480-second limit. OpenRGB CLI errors in output are failures even if
it exits zero, because some validation errors exit zero. This per-device method
was physically verified; an earlier combined invocation exited successfully
while lights stayed on, so exit status alone is not evidence of lighting state.

`Configuration.json` sets 120 LEDs for each of D_LED1 and D_LED2.
`OpenRGB.json` is the file OpenRGB 1.1 wrote on the server. Both are
`%config(noreplace)`. The package loads `i2c-dev` and `i2c-piix4` at boot
(`/usr/lib/modules-load.d/rgb-off.conf`) for the motherboard SMBus. The
service runs as root, so no udev rules are needed.

## Build

Requires Python ≥ 3.11, `rpmbuild`, `squashfs` (`unsquashfs`), and `curl`.
Build trees and the downloaded AppImage stay in `build/`.

```sh
make check   # unit tests
make rpm     # build/rpmbuild/RPMS/x86_64/rgb-off-<version>.x86_64.rpm
make publish # build, then upload to the Gitea RPM registry of the infra organization
```

`make publish` needs `GITEA_PACKAGES_TOKEN`, a Gitea token with
*package: write*, from the environment (for example a CI secret) or from a
git-ignored `.env` file (`install -m 600 .env.example .env`, then fill it in).
`.env` is never packaged. The registry rejects an existing version, so raise
`Version` or `Release` in the spec first.

`make rpm` downloads the AppImage once and checks it against the SHA-256
pinned in the spec; `%prep` checks it again and extracts it with `unsquashfs`
at the offset computed by `packaging/appimage-offset`, so the AppImage is never
executed. OpenRGB is installed under `/usr/libexec/rgb-off/openrgb/` without
its desktop files and bundled SDK-server unit. Its bundled libraries are
excluded from the package's provides and automatic requires; the host
libraries it needs (glibc, libstdc++, libglvnd, X11/xcb, fontconfig, freetype,
harfbuzz, libusb, zlib) are declared explicitly. To change the OpenRGB
version, update the `openrgb_*` macros and recheck that list:

```sh
cd build/rpmbuild/BUILD/rgb-off-<version>*/openrgb
for f in usr/bin/OpenRGB usr/lib/*.so* usr/plugins/*/*.so; do readelf -d $f; done \
  | sed -n 's/.*NEEDED.*\[\(.*\)\]/\1/p' | sort -u | grep -vxF "$(ls usr/lib)"
```

Upgrades do not re-run the service; removal disables it.

## Install

Hosts with the zypper repository `infra` (Gitea's RPM registry, see `make
publish` above) install and update with `zypper install --from infra rgb-off`
instead of a local RPM file.

```sh
zypper install --allow-unsigned-rpm ./rgb-off-<version>.x86_64.rpm
systemctl enable rgb-off.service
systemctl start rgb-off.service
journalctl -u rgb-off -b
```

`inactive (dead)` with result `success` after a run is normal. Check the
lighting physically.
