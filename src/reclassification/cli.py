import logging
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from taxaplease.taxaplease import TaxaPlease

from reclassification.data_reformatting import (
    create_aggregate,
    create_onyx_json,
    make_reclassification_methods_dict,
    make_versions_dict,
    run_detection,
)

app = typer.Typer(name="Kraken2 reclassification", help="Kraken2 output creation of json files")


def normalize_choice(value: str) -> str:
    return value.strip().lower()


class Server(StrEnum):
    DEVSCAPE = "devscape"
    MSCAPE = "mscape"
    SYNTHSCAPE = "synthscape"


def check_server(server):
    if server is None:
        typer.echo("Please specify --server")
        typer.echo(f"Valid values: {', '.join(s.value for s in Server)}")
        raise typer.Exit(code=1)


# Logger set up
def set_up_logger(stdout_file):
    """Example logger set up which can be amended as required. In this example,
    all logging messages go to a stdout log file, and error messages also go to
    stderr log. If the component runs correctly, stderr is empty. The logger is
    set to append mode so logs from older runs are not overwritten.
    """
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)
    formatter = logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s")

    out_handler = logging.FileHandler(stdout_file, mode="a")
    out_handler.setFormatter(formatter)
    logger.addHandler(out_handler)

    return logger


@app.command("run-reclassification")
def run_reclassification(
    server: Annotated[
        Server,
        typer.Option(
            "--server",
            help=f"Server ({', '.join(s.value for s in Server)})",
        ),
    ],
    sample_id: str = typer.Option(..., help="Sequence sample ID", exists=True),
    report: str = typer.Option(..., help="Path to Kraken2 reports file", exists=True),
    results: str = typer.Option(..., help="Path to Kraken2 results file", exists=True),
    microbe: str = typer.Option(..., help="Microbe to search for", exists=True, callback=normalize_choice),
    tp_database: str = typer.Option(..., help="Path to the TaxaPlease database", exists=True),
    ncbi_database: str = typer.Option(..., help="Path to the NCBI taxonomy directory.", exists=True),
    out_dir: str = typer.Option(..., help="Path to the output directory", exists=False),
    methods_info: str = typer.Option(
        ...,
        help="Comma separated str of methods info in format: 'kraken_db', 'kraken_params', 'kraken_version'",
        exists=True,
    ),
):
    check_server(server)

    Path(out_dir).mkdir(parents=True, exist_ok=True)
    log_file = Path(f"{out_dir}/{sample_id}_{microbe}_reclassification_log.txt")
    set_up_logger(log_file)

    # Convert methods into dict format and check format is correct
    methods_dict, exitcode = make_reclassification_methods_dict(methods_info)
    if exitcode == 1:
        logging.error("Incorrect number of items provided from command line in methods information.")
        return exitcode

    taxaPlease = TaxaPlease(database=tp_database)

    microbe_choices, tp_func = validate_microbe(microbe=microbe, taxaPlease=taxaPlease)

    detection_json = run_detection(
        sample_id=sample_id,
        report_path=report,
        database_path=tp_database,
        microbe=microbe,
        out_dir=out_dir,
        tp_func=tp_func,
    )

    scylla_json = create_aggregate(
        sample_id=sample_id,
        report=report,
        database_path=ncbi_database,
        out_dir=out_dir,
    )

    versions_dict = make_versions_dict(methods_info, taxaPlease)

    analysis_fields_dict, exitcode = create_onyx_json(
        climb_id=sample_id,
        microbe=microbe,
        methods=methods_dict,
        versions=versions_dict,
        report=report,
        results=results,
        results_json=scylla_json,
        results_json_summary=detection_json,
        server=server,
        out_dir=out_dir,
    )

    if exitcode == 1:
        logging.error("Invalid attribute in analysis fields, check logs for details")

        return exitcode

    analysis_fields_dict.write_analysis_to_json(
        f"{out_dir}/{sample_id}.{microbe}_reclassification.analysis_fields.json"
    )

    return exitcode


def validate_microbe(microbe: str, taxaPlease):
    allowed_choices = {
        method[2:].lower(): getattr(taxaPlease, method)
        for method in dir(taxaPlease)
        if method.startswith("is") and callable(getattr(taxaPlease, method))
    }

    choice = microbe.lower()

    if choice not in allowed_choices:
        raise typer.BadParameter(f"Invalid choice '{choice}'. Allowed values: {', '.join(sorted(allowed_choices))}")

    tp_func = allowed_choices[choice]
    return allowed_choices, tp_func


@app.command("aggregate-results")
def aggregate_results_commands(
    sample_id: str = typer.Option(..., help="Sequence sample ID.", exists=True),
    report: str = typer.Option(..., help="Path to Kraken2 reports file.", exists=True),
    database_path: str = typer.Option(..., help="Path to the NCBI taxonomy directory.", exists=True),
    out_dir: str = typer.Option(..., help="Path to the output directory.", exists=False),
):
    """Parse command line arguments and run main."""

    Path(out_dir).mkdir(parents=True, exist_ok=True)

    create_aggregate(
        sample_id=sample_id,
        report=report,
        database_path=database_path,
        out_dir=out_dir,
    )


if __name__ == "__main__":
    app()
