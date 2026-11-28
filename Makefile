# All RPM build state stays in build/ so nothing outside this directory is
# touched.
NAME := rgb-off
SPEC := packaging/rgb-off.spec
VERSION := $(shell sed -n 's/^Version: *//p' $(SPEC))
BUILD := $(CURDIR)/build
SRC := $(BUILD)/rgb-off-$(VERSION)
SOURCES := $(BUILD)/rpmbuild/SOURCES
OPENRGB_URL := $(shell rpmspec -P $(SPEC) | sed -n 's/^Source1: *//p')
OPENRGB_SHA256 := $(shell sed -n 's/^%global openrgb_sha256 *//p' $(SPEC))
APPIMAGE := $(SOURCES)/$(notdir $(OPENRGB_URL))

# `make publish` uploads the RPM to the Gitea RPM registry of the infra
# organization. GITEA_PACKAGES_TOKEN (a Gitea token with package: write) comes
# from the environment, for example a CI secret, or else from the git-ignored
# .env file (see .env.example).
ifndef GITEA_PACKAGES_TOKEN
-include .env
endif
export GITEA_PACKAGES_TOKEN
GITEA_PACKAGES_URL ?= https://git.apps.local.slite.org/api/packages/infra/rpm/upload

.PHONY: check fetch tarball rpm publish clean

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
	tar -C $(CURDIR) --exclude=./build --exclude=./.git --exclude=./.env --exclude=__pycache__ -cf - . | tar -C $(SRC) -xf -
	tar -C $(BUILD) -czf $(SOURCES)/rgb-off-$(VERSION).tar.gz rgb-off-$(VERSION)

rpm: fetch tarball
	rpmbuild --define "_topdir $(BUILD)/rpmbuild" -ba $(SPEC)
	@ls $(BUILD)/rpmbuild/RPMS/*/rgb-off-*.rpm

# The token is passed to curl on stdin, never on its command line.
publish: rpm
	@test -n "$$GITEA_PACKAGES_TOKEN" || { echo "GITEA_PACKAGES_TOKEN is not set; see .env.example" >&2; exit 1; }
	@set -e; rpms=$$(ls $(BUILD)/rpmbuild/RPMS/*/$(NAME)-$(VERSION)-*.rpm); \
	if [ $$(printf '%s\n' "$$rpms" | wc -l) -ne 1 ]; then echo "Expected one $(NAME)-$(VERSION) RPM, found: $$rpms" >&2; exit 1; fi; \
	echo "Uploading $$(basename "$$rpms") to $(GITEA_PACKAGES_URL)"; \
	printf 'Authorization: token %s\n' "$$GITEA_PACKAGES_TOKEN" \
		| curl --fail-with-body --silent --show-error --header @- --upload-file "$$rpms" "$(GITEA_PACKAGES_URL)"; \
	echo "Published $$(basename "$$rpms")"

clean:
	rm -rf $(BUILD)
