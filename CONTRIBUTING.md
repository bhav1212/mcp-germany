# Contributing

Pick a `good first issue` or open an issue to discuss a change. Work in a branch and open a pull request with the behavior change and a reproducible example. Keep unimplemented ideas under Roadmap.

```sh
uv sync --locked --python 3.12
uv run ruff check .
uv run pytest -q
```

Use synthetic inputs. Never include API keys, `.env`, private documents, personal data or employer data in fixtures, screenshots, logs or issues.
