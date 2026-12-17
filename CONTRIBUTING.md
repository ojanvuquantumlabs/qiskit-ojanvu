# Contributing to `qiskit-ojanvu`

Contributions, bug reports, transpiler improvements, and benchmark notebooks are welcome.

## Development Setup

```bash
git clone https://github.com/ojanvuquantumlabs/qiskit-ojanvu.git
cd qiskit-ojanvu
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest tests/test_provider_backend.py
```

## Running Live Hardware Tests

Live Planck 2 integration tests are skipped unless `OJANVU_API_KEY` is set:

```bash
export OJANVU_API_KEY="oj_live_..."
pytest tests/test_live_hardware.py
```

## Pull Request Guidelines

- Ensure `pytest` passes cleanly on Qiskit SDK v2.0+.
- Never commit API keys, `.env` files, or credentials.
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md).
- All contributions are licensed under Apache 2.0.
