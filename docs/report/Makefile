SOURCES = StateLedger-Report.tex StateLedger-Report-ZH.tex StateLedger-Brief.tex StateLedger-Brief-ZH.tex
PDFS = $(SOURCES:.tex=.pdf)
PYTHON ?= python3.11
NODE ?= node

.PHONY: all verify verify-runs trace posters tables preflight
all: $(PDFS)

%.pdf: %.tex layout.tex paper.tex $(wildcard sections/*.tex) $(wildcard generated/*.tex)
	latexmk -xelatex -interaction=nonstopmode -halt-on-error -file-line-error "$<"

verify-runs: FLAGS = --check-runs
verify-runs: verify

verify:
	cd ../.. && $(PYTHON) -S scripts/verify_report.py $(FLAGS)
	cd ../.. && $(PYTHON) -S -m scripts.replay_trace $(FLAGS)
	cd ../.. && $(PYTHON) -S -m scripts.audit_writers
	cd ../.. && $(PYTHON) -S -m scripts.audit_boundaries --check
	cd ../.. && $(PYTHON) -S -m scripts.audit_calendar_trial
	cd ../.. && $(PYTHON) -S -m scripts.audit_policy $(FLAGS)
	cd ../.. && $(PYTHON) -S -m scripts.audit_limits
	cd ../.. && $(PYTHON) -S -m scripts.audit_store_views $(FLAGS)
	cd ../.. && $(PYTHON) -S scripts/build_report_data.py --check
	cd ../.. && $(PYTHON) -S -m scripts.check_storage
	cd ../.. && $(PYTHON) -S -m scripts.audit_recovery $(FLAGS)
	cd ../.. && $(PYTHON) -S -m scripts.recovery_costs
	cd ../.. && $(PYTHON) -S -m scripts.audit_named_answers $(FLAGS)

tables:
	cd ../.. && $(PYTHON) -S scripts/build_report_data.py

trace:
	cd ../.. && $(PYTHON) -S -m scripts.replay_trace --html

posters:
	cd ../.. && $(PYTHON) -S scripts/build_poster.py
	cd ../.. && $(PYTHON) -S scripts/build_poster_a4.py
	cd ../.. && $(NODE) scripts/render_poster.cjs

preflight:
	cd ../.. && $(PYTHON) scripts/check_print.py
