.PHONY: gates gates-fast

gates:
	.venv/bin/pytest
	.venv/bin/mypy --disallow-untyped-defs --disallow-incomplete-defs src test/instruction_gate_test.py scripts/type-gate-check.py
	sh scripts/ratchet.sh

gates-fast:
	.venv/bin/pytest test/instruction_gate_test.py
	.venv/bin/mypy --disallow-untyped-defs --disallow-incomplete-defs src test/instruction_gate_test.py scripts/type-gate-check.py
	sh scripts/ratchet.sh
