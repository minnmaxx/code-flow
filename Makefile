.PHONY: gates gates-fast

gates:
	uv run pytest
	uv run mypy src test/instruction_gate_test.py
	sh scripts/ratchet.sh

gates-fast:
	uv run pytest test/instruction_gate_test.py
	uv run mypy src test/instruction_gate_test.py
	sh scripts/ratchet.sh
