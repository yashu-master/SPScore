.PHONY: install screen pipeline ui test clean

install:
	uv sync

screen:
	uv run python -m sp_score.screen.daily $(TICKERS)

pipeline:
	uv run python -m sp_score.screen.pipeline $(TICKERS)

run: screen pipeline

ui:
	uv run streamlit run src/sp_score/ui/streamlit_app.py

test:
	uv run pytest tests/ -v

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null; true
