%global openrgb_version 1.1
%global openrgb_commit 8e16de2
%global openrgb_appimage OpenRGB_%{openrgb_version}_x86_64_%{openrgb_commit}.AppImage
%global openrgb_sha256 d556c2273b0ef863dbee7ffdb438304b382add5d685c93c60758b42de3b0268d
%global openrgb_dir %{_libexecdir}/rgb-off/openrgb

# The bundled OpenRGB libraries are private: do not export them as provides or
# derive requires from them. Host libraries the bundle needs are listed below.
%global __provides_exclude_from ^%{openrgb_dir}/.*$
%global __requires_exclude_from ^%{openrgb_dir}/.*$
# Prebuilt binaries; no debuginfo.
%global debug_package %{nil}

Name:           rgb-off
Version:        1.1.0
Release:        1
Summary:        Turn off RGB lighting at boot with a bundled OpenRGB
License:        LicenseRef-Private AND GPL-2.0-or-later
URL:            https://server.local.slite.org
Source0:        %{name}-%{version}.tar.gz
Source1:        https://codeberg.org/OpenRGB/OpenRGB/releases/download/release_%{openrgb_version}/%{openrgb_appimage}
ExclusiveArch:  x86_64
BuildRequires:  python3 >= 3.11
BuildRequires:  squashfs
BuildRequires:  systemd-rpm-macros
Requires:       /usr/bin/bash
Requires:       /usr/bin/python3
Requires:       kmod
# Host libraries the OpenRGB AppImage expects (its NEEDED entries that it
# does not bundle). Update this list when changing the AppImage.
Requires:       libc.so.6()(64bit)
Requires:       libEGL.so.1()(64bit)
Requires:       libfontconfig.so.1()(64bit)
Requires:       libfreetype.so.6()(64bit)
Requires:       libgcc_s.so.1()(64bit)
Requires:       libGLX.so.0()(64bit)
Requires:       libharfbuzz.so.0()(64bit)
Requires:       libICE.so.6()(64bit)
Requires:       libOpenGL.so.0()(64bit)
Requires:       libSM.so.6()(64bit)
Requires:       libstdc++.so.6()(64bit)
Requires:       libusb-1.0.so.0()(64bit)
Requires:       libX11.so.6()(64bit)
Requires:       libX11-xcb.so.1()(64bit)
Requires:       libxcb.so.1()(64bit)
Requires:       libz.so.1()(64bit)
Provides:       bundled(openrgb) = %{openrgb_version}
%{?systemd_requires}

%description
Sets the ASUS TUF RTX 4090, Logitech G512, and B550 AORUS ELITE V2 lighting to
static black once at boot. Includes OpenRGB %{openrgb_version} (commit
%{openrgb_commit}) extracted from the official AppImage, with the libraries it
bundles, under %{openrgb_dir}.

%prep
%autosetup
echo "%{openrgb_sha256}  %{SOURCE1}" | sha256sum -c -
unsquashfs -quiet -no-xattrs -d openrgb -offset "$(packaging/appimage-offset %{SOURCE1})" %{SOURCE1}

%build

%check
python3 -I -m unittest discover -s tests -v

%install
install -D -m 0755 rgb-off %{buildroot}%{_sbindir}/rgb-off
install -D -m 0644 systemd/rgb-off.service %{buildroot}%{_unitdir}/rgb-off.service
install -D -m 0644 packaging/rgb-off.modules-load %{buildroot}%{_modulesloaddir}/rgb-off.conf
install -d -m 0755 %{buildroot}%{_sysconfdir}/rgb-off/openrgb
install -m 0644 config/openrgb/Configuration.json config/openrgb/OpenRGB.json \
  %{buildroot}%{_sysconfdir}/rgb-off/openrgb/
install -d -m 0755 %{buildroot}%{openrgb_dir}
cp -a openrgb/AppRun openrgb/AppRun.wrapped openrgb/apprun-hooks openrgb/usr \
  %{buildroot}%{openrgb_dir}/
# Not used: desktop integration and the bundle's own SDK-server unit.
rm -r %{buildroot}%{openrgb_dir}/usr/lib/systemd \
  %{buildroot}%{openrgb_dir}/usr/lib/tmpfiles.d \
  %{buildroot}%{openrgb_dir}/usr/share/applications \
  %{buildroot}%{openrgb_dir}/usr/share/icons \
  %{buildroot}%{openrgb_dir}/usr/share/metainfo

%pre
%service_add_pre rgb-off.service

%post
%service_add_post rgb-off.service

%preun
%service_del_preun rgb-off.service

%postun
# Oneshot at boot; an upgrade must not re-run it.
%service_del_postun_without_restart rgb-off.service

%files
%doc README.md
%{_sbindir}/rgb-off
%{_unitdir}/rgb-off.service
%{_modulesloaddir}/rgb-off.conf
%dir %{_sysconfdir}/rgb-off
%dir %{_sysconfdir}/rgb-off/openrgb
%config(noreplace) %{_sysconfdir}/rgb-off/openrgb/Configuration.json
%config(noreplace) %{_sysconfdir}/rgb-off/openrgb/OpenRGB.json
%dir %{_libexecdir}/rgb-off
%{openrgb_dir}

%changelog
* Fri Dec 04 2026 Daniel Selinger <d.selinger@sourcy.io> - 1.1.0-1
- Wait at most five attempts for all devices, then apply static black to the
  devices that were detected instead of failing without changing any lighting

* Wed Nov 04 2026 Daniel Selinger <d.selinger@sourcy.io> - 1.0.0-1
- Initial package, moved from the local-server repository
- Bundles OpenRGB 1.1 (8e16de2) from the official AppImage instead of a
  manually extracted copy in /opt/openrgb
- OpenRGB settings live in /etc/rgb-off/openrgb and are copied to
  /run/rgb-off/openrgb for each run
