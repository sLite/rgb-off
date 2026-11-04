# All RPM build state stays in build/ so nothing outside this directory is
# touched.
SPEC := packaging/rgb-off.spec
VERSION := $(shell sed -n 's/^Version: *//p' $(SPEC))
BUILD := $(CURDIR)/build
SRC := $(BUILD)/rgb-off-$(VERSION)
SOURCES := $(BUILD)/rpmbuild/SOURCES
OPENRGB_URL := $(shell rpmspec -P $(SPEC) | sed -n 's/^Source1: *//p')
OPENRGB_SHA256 := $(shell sed -n 's/^%global openrgb_sha256 *//p' $(SPEC))
APPIMAGE := $(SOURCES)/$(notdir $(OPENRGB_URL))

.PHONY: check fetch tarball rpm clean

check:
	python3 -I -m unittest discover -s tests -v

# The AppImage is downloaded once and verified against the pinned checksum.
fetch: $(APPIMAGE)

$(APPIMAGE):
	mkdir -p $(SOURCES)
	curl -fL --proto '=https' -o $@.part $(OPENRGB_URL)
	echo "$(OPENRGB_SHA256)  $@.part" | sha256sum -c -
	mv $@.part $@

tarball:
	rm -rf $(SRC) && mkdir -p $(SRC) $(SOURCES)
	tar -C $(CURDIR) --exclude=./build --exclude=./.git --exclude=__pycache__ -cf - . | tar -C $(SRC) -xf -
	tar -C $(BUILD) -czf $(SOURCES)/rgb-off-$(VERSION).tar.gz rgb-off-$(VERSION)

rpm: fetch tarball
	rpmbuild --define "_topdir $(BUILD)/rpmbuild" -ba $(SPEC)
	@ls $(BUILD)/rpmbuild/RPMS/*/rgb-off-*.rpm

clean:
	rm -rf $(BUILD)
