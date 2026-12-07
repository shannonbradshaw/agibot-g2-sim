# One documented command each:
#   make test            offline tests (no network, no GPU)
#   make fetch           AgiBot's files into assets/, sha256 checked
#   make module.tar.gz   the registry module archive: binary + assets + licenses
PYTHON ?= python3
STAGE := build/stage

test:
	$(PYTHON) -m pytest -q -m "not live"

fetch:
	$(PYTHON) scripts/fetch_assets.py

fragment:
	$(PYTHON) scripts/build_fragment.py

build/bin/agibot-g2-sim: module/cmd/main.go module/go.mod module/go.sum
	cd module && CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -tags no_cgo -ldflags="-s -w" -o ../build/bin/agibot-g2-sim ./cmd

# Only the USD route's files go in the archive (source g2_usd in assets.lock.json).
module.tar.gz: build/bin/agibot-g2-sim meta.json NOTICE.md LICENSE assets.lock.json
	$(PYTHON) scripts/fetch_assets.py --source g2_usd
	rm -rf $(STAGE)
	mkdir -p $(STAGE)/bin $(STAGE)/assets
	git rev-parse HEAD > $(STAGE)/COMMIT
	git status --porcelain | grep -q . && echo "built from a tree with uncommitted changes" >> $(STAGE)/COMMIT || true
	cp build/bin/agibot-g2-sim $(STAGE)/bin/
	cp -R assets/G2_crsB_omnipicker assets/g2_base_root.usda $(STAGE)/assets/
	cp -R meta.json NOTICE.md LICENSE LICENSES assets.lock.json $(STAGE)/
	tar czf $@ -C $(STAGE) .

.PHONY: test fetch fragment
