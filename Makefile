PYTHON ?= python3

.PHONY: run units check-in summary answer complete clean

run:
	$(PYTHON) app.py check-in

units:
	$(PYTHON) app.py units

check-in:
	$(PYTHON) app.py check-in

summary:
	$(PYTHON) app.py summary

answer:
	@echo "Usage (optional vars): make answer UNIT=unit-1 Q=0 TEXT='Your reflection answer'"
	@u="$(UNIT)"; \
	q="$(Q)"; \
	t="$(TEXT)"; \
	if [ -z "$$u" ]; then printf "Unit (e.g. unit-1): "; read u; fi; \
	if [ -z "$$q" ]; then printf "Question index (0-based): "; read q; fi; \
	if [ -z "$$t" ]; then printf "Answer text: "; read t; fi; \
	$(PYTHON) app.py answer-question --unit "$$u" --question-index "$$q" --text "$$t"

complete:
	@echo "Usage (optional vars): make complete UNIT=unit-1 A=0 NOTES='What you completed'"
	@u="$(UNIT)"; \
	a="$(A)"; \
	n="$(NOTES)"; \
	if [ -z "$$u" ]; then printf "Unit (e.g. unit-1): "; read u; fi; \
	if [ -z "$$a" ]; then printf "Action index (0-based): "; read a; fi; \
	if [ -z "$$n" ]; then printf "Notes (optional, press Enter to skip): "; read n; fi; \
	$(PYTHON) app.py complete-action --unit "$$u" --action-index "$$a" --notes "$$n"

clean:
	rm -rf __pycache__ .pytest_cache
