import json
from pathlib import Path

import click
from dotenv import load_dotenv

from extractor.extract import DEFAULT_MAX_RETRIES, DEFAULT_MODEL, extract_invoice


@click.command()
@click.argument("path", type=click.Path(exists=True, path_type=Path))
@click.option("--model", default=DEFAULT_MODEL, help="Anthropic model name.")
@click.option(
    "--max-retries",
    default=DEFAULT_MAX_RETRIES,
    type=int,
    help="Retry budget for invalid LLM output.",
)
@click.option(
    "--output",
    type=click.Path(path_type=Path),
    help="Write JSON to file instead of stdout.",
)
def main(path: Path, model: str, max_retries: int, output: Path | None) -> None:
    """Extract structured invoice data from a PDF or text file."""
    load_dotenv()
    result = extract_invoice(path, model=model, max_retries=max_retries)
    payload = result.model_dump(mode="json")
    rendered = json.dumps(payload, indent=2, default=str)
    if output:
        output.write_text(rendered, encoding="utf-8")
        click.echo(f"wrote {output}")
    else:
        click.echo(rendered)


if __name__ == "__main__":
    main()
