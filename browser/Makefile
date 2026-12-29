include upstream.sh
export

cf_source_dir := camoufox-$(version)-$(release)
ff_source_tarball := firefox-$(version).source.tar.xz

.PHONY: help fetch setup-minimal setup ff-dbg revert fetch-fonts fonts-extract fonts-check \
        fonts-clean font-packs dir set-target mozbootstrap setup-macos-sdk bootstrap diff first-checkpoint \
        checkpoint clean distclean build preflight package-linux package-macos package-windows run edit-cfg \
        check-arg grep patch unpatch workspace tests stage-fonts stage-ubo unbusy path \
        generate-assets-car

help:
	@echo "Available targets:"
	@echo "  fetch               - Fetch the Firefox source code"
	@echo "  setup-minimal       - Extract Firefox and copy additions, without a git repo (Docker)"
	@echo "  setup               - Setup Camoufox & local git repo for development"
	@echo "  bootstrap           - Install host dependencies and set up mach"
	@echo "  mozbootstrap        - Sets up mach"
	@echo "  dir                 - Prepare Camoufox source directory with BUILD_TARGET"
	@echo "  revert              - Kill all working changes"
	@echo "  clean               - Remove build artifacts"
	@echo "  distclean           - Remove everything including downloads"
	@echo "  build               - Build Camoufox"
	@echo "  preflight           - Check that BUILD_TARGET builds, without building it"
	@echo "  set-target          - Change the build target with BUILD_TARGET"
	@echo "  setup-macos-sdk     - Download the macOS SDK for cross-compilation"
	@echo "  fetch-fonts         - Download and verify the font bundle"
	@echo "  fonts-extract       - Unpack the font bundle to bundle/fonts/"
	@echo "  fonts-check         - Verify the font bundle against its pin"
	@echo "  fonts-clean         - Remove the downloaded and extracted font bundle"
	@echo "  stage-fonts         - Stage the font bundle into an unpackaged build"
	@echo "  stage-ubo           - Bundle the newest uBlock Origin into an unpackaged build"
	@echo "  package-linux       - Package Camoufox for Linux"
	@echo "  package-macos       - Package Camoufox for macOS"
	@echo "  package-windows     - Package Camoufox for Windows"
	@echo "  run                 - Run Camoufox"
	@echo "  path                - Print the path of the built aliasmode-bin"
	@echo "  edit-cfg            - Edit camoufox.cfg"
	@echo "  ff-dbg              - Setup vanilla Firefox with minimal patches"
	@echo "  patch               - Apply a patch"
	@echo "  unpatch             - Remove a patch"
	@echo "  workspace           - Sets the workspace to a patch, assuming its applied"
	@echo "  first-checkpoint    - Commit the tree and tag it as the base for diff"
	@echo "  checkpoint          - Commit tracked changes in the tree"
	@echo "  diff                - Diff the tree against first-checkpoint"
	@echo "  grep                - Search the patches for a string"
	@echo "  tests               - Runs the Playwright tests"
	@echo "  generate-assets-car - Regenerate the macOS Assets.car icon catalog"

_ARGS := $(wordlist 2,$(words $(MAKECMDGOALS)),$(MAKECMDGOALS))
$(eval $(_ARGS):;@:)

fetch:
	# Fetching the Firefox source tarball...
	aria2c -x16 -s16 -k1M -o $(ff_source_tarball) "https://archive.mozilla.org/pub/firefox/releases/$(version)/source/firefox-$(version).source.tar.xz"; \

setup-minimal:
	# Note: Only docker containers are intended to run this directly.
	# Run this before `make dir` or `make build` to avoid setting up a local git repo.
	if [ ! -f $(ff_source_tarball) ]; then \
		make fetch; \
	fi
	# Create new cf_source_dir
	rm -rf $(cf_source_dir)
	mkdir -p $(cf_source_dir)
	tar -xJf $(ff_source_tarball) -C $(cf_source_dir) --strip-components=1
	# Copy settings & additions
	cd $(cf_source_dir) && bash ../scripts/copy-additions.sh $(version) $(release)

setup: setup-minimal
	# Initialize local git repo for development
	cd $(cf_source_dir) && \
		git init -b main && \
		git add -f -A && \
		git commit -m "Initial commit" && \
		git tag -a unpatched -m "Initial commit"

ff-dbg: setup
	# Only apply patches to help debug vanilla Firefox
	make patch ./patches/chromeutil.patch
	make patch ./patches/camoufox-window-module.patch
	echo "LOCAL_INCLUDES += ['/camoucfg']" >> $(cf_source_dir)/dom/base/moz.build
	touch $(cf_source_dir)/_READY
	make checkpoint
	make build

revert:
	cd $(cf_source_dir) && git reset --hard unpatched

# The font bundle is a release asset, not repo content (see
# scripts/fetch-fonts.py for why). fetch-fonts downloads and verifies the
# archive; fonts-extract unpacks it to bundle/fonts/, which every font tool and
# `make package-*` needs. Both are no-ops once satisfied, so they are cheap to
# depend on.
fetch-fonts:
	python3 scripts/fetch-fonts.py

fonts-extract:
	python3 scripts/fetch-fonts.py --extract

fonts-check:
	python3 scripts/fetch-fonts.py --check

fonts-clean:
	python3 scripts/fetch-fonts.py --clean

dir:
	@if [ ! -d $(cf_source_dir) ]; then \
		make setup; \
	fi
	python3 scripts/patch.py $(version) $(release)
	touch $(cf_source_dir)/_READY

set-target:
	python3 scripts/patch.py $(version) $(release) --mozconfig-only

mozbootstrap:
	cd $(cf_source_dir) && MOZBUILD_STATE_PATH=$$HOME/.mozbuild ./mach --no-interactive bootstrap --application-choice=browser

# Mozilla builds with the 27.2 SDK, whose package Apple no longer serves.
setup-macos-sdk:
	@if [ "$$(uname -s)" != "Darwin" ] && [ ! -f "$$HOME/.mozbuild/MacOSX27.3.sdk/SDKSettings.plist" ]; then \
		echo "Downloading macOS 27.3 SDK..."; \
		cd $(cf_source_dir) && env -u MOZ_AUTOMATION ./mach --no-interactive python --virtualenv build \
			taskcluster/scripts/misc/unpack-sdk.py \
			https://swcdn.apple.com/content/downloads/08/36/142-28105-A_F0FG4R1Z8A/izhlhjech0hbdntjjczgxtbxekul3hbw4l/CLTools_macOSNMOS_SDK.pkg \
			7f35eb3f73b74a8ec729568a4df39e68d7d917da2be21c96c518308c7da9cf3cc10dc20160b00558462423a5040fcac66988b0457c05aaa101df700d45390998 \
			Library/Developer/CommandLineTools/SDKs/MacOSX27.3.sdk \
			"$$HOME/.mozbuild/MacOSX27.3.sdk"; \
	fi

bootstrap: dir
	bash scripts/install-deps.sh
	make mozbootstrap

diff:
	@cd $(cf_source_dir) && git diff first-checkpoint $(_ARGS)

first-checkpoint:
	cd $(cf_source_dir) && \
		git tag -d first-checkpoint || true && \
		git add -A && \
		git reset -q _READY || true && \
		git commit -m "Checkpoint" -uno && \
		git tag -a first-checkpoint -m "Checkpoint"

checkpoint:
	cd $(cf_source_dir) && git commit -m "Checkpoint" -uno

clean:
	@if [ -e "$(cf_source_dir)/.git" ]; then \
		(cd "$(cf_source_dir)" && ./mach clobber && git clean -fdx); \
		$(MAKE) revert; \
	else \
		echo "No git repo found in $(cf_source_dir); re-extracting Firefox source..."; \
		rm -rf "$(cf_source_dir)"; \
		$(MAKE) setup-minimal; \
	fi

distclean:
	rm -rf $(cf_source_dir) $(ff_source_tarball)

build: unbusy
	@if [ ! -f $(cf_source_dir)/_READY ]; then \
		make dir; \
	fi
	buildid=$$(python3 scripts/pgo.py buildid) && cd $(cf_source_dir) && \
		MOZ_BUILD_DATE=$$buildid ./mach build $(_ARGS)

preflight:
	@if [ ! -f $(cf_source_dir)/_READY ]; then \
		make dir; \
	fi
	python3 scripts/preflight.py $(cf_source_dir)

# AliasMode: the packages carry no font sets of other OSes, only what Firefox
# itself ships in fonts/. A profile of another OS reads that OS's font pack,
# which the app downloads on demand (font-packs below, font-pack-dir.patch).
package-linux:
	bash scripts/build-avcodec.sh $(arch) bundle/avcodec
	python3 scripts/package.py linux \
		--includes \
			settings/properties.json \
			bundle/fontconfig \
			bundle/avcodec/libaliasmode-avcodec.so \
		--version $(version) \
		--release $(release) \
		--arch $(arch)

package-macos:
	python3 scripts/package.py macos \
		--includes \
			settings/properties.json \
		--version $(version) \
		--release $(release) \
		--arch $(arch)

package-windows:
	python3 scripts/package.py windows \
		--includes \
			settings/properties.json \
			~/.mozbuild/vs/VC/Redist/MSVC/*/$(vcredist_arch)/Microsoft.VC*.CRT/*.dll \
		--version $(version) \
		--release $(release) \
		--arch $(arch)

# macos_fonts: the files of /System/Library/Fonts of a macOS 15 and its PingFangUI.ttc in one folder;
# macos_fonts_source: its release, for the manifest.
# windows_fonts: C:\Windows\Fonts of a Windows 11; windows_fonts_source: its release.
font-packs:
	python3 scripts/package-font-packs.py --out dist \
		--macos "$(macos_fonts)" --macos-source "$(macos_fonts_source)" \
		--windows "$(windows_fonts)" --windows-source "$(windows_fonts_source)"

run:
	cd $(cf_source_dir) \
	&& rm -rf ~/.aliasmode obj-x86_64-pc-linux-gnu/tmp/profile-default \
	&& CAMOU_CONFIG=$$(python3 -c 'import json, os; print(json.dumps({**json.loads(os.environ.get("CAMOU_CONFIG") or "{}"), "debug": True}))') \
	&& export CAMOU_CONFIG \
	&& ./mach run $(args)

edit-cfg:
	@if [ ! -f $(cf_source_dir)/obj-x86_64-pc-linux-gnu/dist/bin/camoufox.cfg ]; then \
		echo "Error: camoufox.cfg not found. Apply config.patch first."; \
		exit 1; \
	fi
	$(EDITOR) $(cf_source_dir)/obj-x86_64-pc-linux-gnu/dist/bin/camoufox.cfg

check-arg:
	@if [ -z "$(_ARGS)" ]; then \
		echo "Error: No file specified. Usage: make <command> ./patches/file.patch"; \
		exit 1; \
	fi

grep:
	grep "$(_ARGS)" -r ./patches/*.patch

patch:
	@make check-arg $(_ARGS);
	cd $(cf_source_dir) && patch -p1 -i ../$(_ARGS)

unpatch:
	@make check-arg $(_ARGS);
	cd $(cf_source_dir) && patch -p1 -R -i ../$(_ARGS)

workspace:
	@make check-arg $(_ARGS);
	@if (cd $(cf_source_dir) && patch -p1 -R --dry-run --force -i ../$(_ARGS)) > /dev/null 2>&1; then \
		echo "Patch is already applied. Unapplying..."; \
		make unpatch $(_ARGS); \
	else \
		echo "Patch is not applied. Proceeding with application..."; \
	fi
	make first-checkpoint || true
	make patch $(_ARGS)

# The Playwright suite: upstream playwright-python at the tag ci/versions.py
# resolves for this browser, fetched fresh, plus tests/playwright/camoufox/. The
# ci package runs from the repo root. The first run builds a virtualenv under
# .ci-work/ and is slow; later runs reuse it.
tests:
	cd .. && python3 -m ci.run_playwright \
		--binary browser/$(cf_source_dir)/obj-x86_64-pc-linux-gnu/dist/bin/aliasmode-bin \
		$(if $(filter true,$(headful)),--headful,)

# Lets tests/playwright/patches/*.py run against an unpackaged build. A fresh
# checkout has no bundle/fonts/, and fonts-extract is a no-op once it does.
stage-fonts: fonts-extract
	bash scripts/stage-fonts.sh $(version) $(release)

# The launchers load uBlock Origin from addons/UBO/ beside the binary, which only
# scripts/package.py fills; this does the same for an unpackaged build.
stage-ubo:
	python3 scripts/fetch-ubo.py stage $(cf_source_dir)/obj-x86_64-pc-linux-gnu/dist/bin

unbusy:
	rm -rf $(cf_source_dir)/obj-x86_64-pc-linux-gnu/dist/bin/aliasmode-bin \
		$(cf_source_dir)/obj-x86_64-pc-linux-gnu/dist/bin/aliasmode

path:
	@realpath $(cf_source_dir)/obj-x86_64-pc-linux-gnu/dist/bin/aliasmode-bin

generate-assets-car:
	bash ./scripts/generate-assets-car.sh

vcredist_arch := $(shell echo $(arch) | sed 's/x86_64/x64/' | sed 's/i686/x86/')
