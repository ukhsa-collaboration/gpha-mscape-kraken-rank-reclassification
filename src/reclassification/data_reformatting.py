import json
import logging
import subprocess
import sys
from pathlib import Path

import pandas as pd
from taxaplease import TaxaPlease

__version__ = "1.0.1"


ranks = ["Species", "Genus", "Family", "Order", "Kingdom", "Phylum"]
# domain = ["Archaea", "Bacteria", "Eukaryote", "Fungi", "Phage", "Virus"]


def load_report(report_path: str) -> pd.DataFrame:
    columns = ["percent_coverage", "no_reads_covered", "no_reads_assigned", "rank", "taxid", "name"]
    df = pd.read_csv(Path(report_path), sep="\t", names=columns)
    return df


def load_results(results_path: str) -> pd.DataFrame:
    columns = ["isClassified", "header", "taxid", "length", "kmer_map"]
    df = pd.read_csv(Path(results_path), sep="\t", names=columns)
    return df


def search_rank(df: pd.DataFrame, rank: ranks) -> pd.DataFrame:
    df_rank = df[df["rank"].eq(rank[0])]
    return df_rank


def which_microbe(df: pd.DataFrame, choice: str, tp_func) -> pd.DataFrame:
    col = f"is_{choice}"
    df = df.assign(**{col: df["taxid"].apply(tp_func)})
    df = df[df[col].astype(str).str.lower().eq("true")]
    return df


def check_presence(df: pd.DataFrame):
    """check to see if there are any return viral/fungi/etc. reads based on the length of passed DataFrame."""
    if len(df) == 0:
        return False
    elif len(df) > 0:
        return True


def create_json(sample_id: str, rank: str, df_genus: pd.DataFrame, df_species: pd.DataFrame, out_dir: str):
    # Check presence
    genus_presence = check_presence(df_genus)
    species_presence = check_presence(df_species)
    # Handle empty dataframes
    if genus_presence:
        genus_list = ", ".join(df_genus["name"].str.strip())
        genus_taxids = ", ".join(df_genus["taxid"].astype(str))
    else:
        genus_list = "No genera present for selected taxa"
        genus_taxids = "No genera present for selected taxa"
    if species_presence:
        species_list = ", ".join(df_species["name"].str.strip())
        species_taxids = ", ".join(df_species["taxid"].astype(str))
    else:
        species_list = "No species present for selected taxa"
        species_taxids = "No species present for selected taxa"
    # Make json output
    json_setup = {
        f"{rank.lower()}_presence_genus": genus_presence,
        f"{rank.lower()}_presence_species": species_presence,
        "genus": genus_list,
        "genus_taxids": genus_taxids,
        "species": species_list,
        "species_taxids": species_taxids,
    }
    outfile = Path(f"{out_dir}/{sample_id}_data.json")
    outfile.write_text(json.dumps(json_setup), encoding="utf-8")
    return outfile


def run_detection(sample_id: str, report_path: str, database_path: str, microbe: str, out_dir: str, tp_func):
    df = load_report(report_path=report_path)

    df_genus_level_detection = search_rank(df=df, rank="Genus")

    df_genus_level_detection = which_microbe(df=df_genus_level_detection, choice=microbe, tp_func=tp_func)

    df_species_level_detection = search_rank(df=df, rank="Species")

    df_species_level_detection = which_microbe(df=df_species_level_detection, choice=microbe, tp_func=tp_func)

    detection_json = create_json(
        sample_id=sample_id,
        rank=microbe,
        df_genus=df_genus_level_detection,
        df_species=df_species_level_detection,
        out_dir=out_dir,
    )
    return detection_json


####


def reformat_kraken_report(sample_id: str, kraken_report: str, database_path: str, out_dir: str):
    """Replicates:

        cut -f5,3 | tail -n+3 > _taxacounts.txt
        cut -f5   | tail -n+3 > _taxa.txt
        taxonkit lineage -R _taxa.txt > _lineages.txt

    Returns:
        (_taxacounts.txt, _taxa.txt, _lineages.txt)
    """

    out_dir = Path(out_dir)
    taxa_file = out_dir / f"{sample_id}_taxa.txt"
    taxa_counts_file = out_dir / f"{sample_id}_taxacounts.txt"
    lineages_file = out_dir / f"{sample_id}_lineages.txt"

    taxa_counts: dict[str, int] = {}

    with (
        Path(kraken_report).open() as in_file,
        taxa_counts_file.open("w") as counts_out,
        taxa_file.open("w") as taxa_out,
    ):
        for line_number, line in enumerate(in_file):
            if line_number < 2:
                continue

            fields = line.rstrip("\n").split("\t")

            if len(fields) < 5:
                continue

            taxid = fields[4]
            count = fields[2]

            taxa_counts[taxid] = int(count)
            counts_out.write(f"{count}\t{taxid}\n")
            # counts_out.write(f"{taxid}\t{count}\n")
            taxa_out.write(f"{taxid}\n")

    with lineages_file.open("w") as lineage_out:
        subprocess.run(
            [
                "taxonkit",
                "lineage",
                "--data-dir",
                str(database_path),
                "-R",
                str(taxa_file),
            ],
            stdout=lineage_out,
            check=True,
        )

    return taxa_counts_file, taxa_file, lineages_file


"""Script to create an aggregated count from lineage data."""
### taken from epi2ome/wf-metagenomics under the conditions of their license https://github.com/epi2me-labs/wf-metagenomics/blob/master/LICENSE and modified for this use case. copied from scylla https://github.com/artic-network/scylla/blob/2bbc52aa36811d8ab36918e4eda2f83b17d62a13/bin/aggregate_lineages_bracken.py

UNCLASSIFIED = "Unclassified"
UNKNOWN = "Unknown"

RANKS = [
    "superkingdom",
    "clade",
    "kingdom",
    "phylum",
    "subphylum",
    "class",
    "order",
    "family",
    "genus",
    "species",
    "subspecies",
    "serotype",
]


def update_or_create_unclassified(entries, unclassified_count):
    """Handle unclassified entries."""
    entries[UNCLASSIFIED] = {
        "taxid": 0,
        "rank": RANKS[0],
        "count": int(unclassified_count),
        "children": {
            UNKNOWN: {
                "taxid": 0,
                "rank": "species",
                "count": int(unclassified_count),
                "children": {},
            }
        },
    }
    return entries


def update_or_create_count(entry, entries, taxa_counts):
    """Increment lineage counts given entries."""
    taxid, lineage, ranks = entry.rstrip().split("\t")
    lineage_split = lineage.split(";")
    ranks_split = ranks.split(";")
    count = int(taxa_counts[taxid])

    previous = entries
    previous_rank = None
    for [name, rank] in zip(lineage_split, ranks_split, strict=False):
        if rank not in RANKS:
            if previous_rank == "species":
                rank = "subspecies"
            else:
                continue

        current = previous.get(name)
        if not current:
            new_entry = {"taxid": taxid, "rank": rank, "count": count, "children": {}}
            previous[name] = new_entry
            previous = new_entry["children"]
            continue

        current["count"] += count
        previous = current["children"]
        previous_rank = rank

    return entries


def yield_entries(entries, total, indent=0):
    """Get entries in printable form."""
    for i, j in entries.items():
        percent = "{:.2%}".format(j["count"] / total)
        yield (indent, i, j["taxid"], j["count"], percent, j["rank"])
        yield from yield_entries(j["children"], total, indent + 1)


def create_aggregate(sample_id: str, report: str, database_path: str, out_dir: str):
    reformed_kraken, taxa, lineages = reformat_kraken_report(
        sample_id=sample_id, kraken_report=report, database_path=database_path, out_dir=out_dir
    )

    """Run lineage aggregation algorithm."""
    taxa_counts = {}
    entries = {}
    total = 0
    with Path(reformed_kraken).open() as f:
        reformed_kraken = f.readlines()
    if len(reformed_kraken) > 0:
        for i in reformed_kraken:
            taxa_counts[i.split()[1]] = i.split()[0]
        with Path(lineages).open() as f:
            in_file = f.readlines()
        for line in in_file:
            try:
                entries = update_or_create_count(line, entries, taxa_counts)
                total += 1
            except ValueError:
                sys.stderr.write(f"""Lineage for tax id {str(line)} not found in taxonomy database""")
    with Path(report).open() as f:
        report_file = f.readlines()
        for line in report_file:
            if line.split()[4] == "0" and "unclassified" in line:
                unclassified_count = line.split()[2]
                entries = update_or_create_unclassified(entries, unclassified_count)
                total += int(unclassified_count)

    report_path = Path(f"{out_dir}/{sample_id}.lineages.txt")
    json_path = Path(f"{out_dir}/{sample_id}.lineages.json")

    with report_path.open("w") as report_file, json_path.open("w") as json_file:
        for indent, name, taxid, count, perc, rank in yield_entries(entries, total):
            report_file.write(f"{'-' * (indent + 1)} {name} {taxid} {count} {perc} {rank}\n")

        json.dump(entries, json_file)

    return json_path


####


def make_reclassification_methods_dict(methods_info: str) -> dict:
    """Create dict of reclassification methods info from input
    methods_info string.
    Arguments:
        methods_info -- Comma separated string of methods info in format:
            'kraken_version,kraken_confidence,
             kraken_db,ncbi_taxonomy_files,taxaplease_db'
    Returns:
        methods_dict -- Dictionary containing methods information
    """
    methods_list = methods_info.split(",")
    if len(methods_list) == 5:
        methods_dict = {
            "kraken2_settings": {
                "kraken2_confidence": methods_list[1],
                "kraken2_database": methods_list[2],
            },
            "reclassification_settings": {
                "ncbi_taxonomy_files": methods_list[3],
                "taxaplease_database": methods_list[4],
            },
        }
        exitcode = 0
    else:
        methods_dict = None
        exitcode = 1

    return methods_dict, exitcode


def make_versions_dict(methods_info: str, taxaplease: type[TaxaPlease]) -> dict:
    """Create dict of versions of software used in kraken reclassification.
    Arguments:
        methods_info -- Comma separated string of methods info in format:
            'kraken_version,kraken_confidence,
             kraken_db,ncbi_taxonomy_files,taxaplease_db'
        taxaplease -- taxaplease instance
    Returns:
        versions_dict -- Dict containing version information for relevant
            tools.
    """
    kraken_version = methods_info.split(",")[0].replace("\n", "").replace("\\n", "").split(" ")[-1]
    tp_version = taxaplease.get_current_taxonomy_url_from_database().split("/")[-1]
    taxonkit_version = subprocess.run(["taxonkit", "version"], stdout=subprocess.PIPE).stdout.decode("utf-8").split()[1]

    versions_dict = {
        "kraken2_version": kraken_version,
        "taxaplease_database": tp_version,
        "taxonkit_version": taxonkit_version,
    }

    return versions_dict


def create_analysis_fields(
    record_id: str,
    microbe: str,
    methods_dict: dict,
    versions_dict: dict,
    results: dict,  # Optional, needs to be a dictionary
    server: str,
    headline_result: str,  # Required
    result_folder: Path,
) -> dict:
    """Set up fields dictionary used to populate analysis table containing
    QC metrics.
    Arguments:
        record_id -- Climb ID for sample
        microbe -- Organism for reclassification
        kraken_methods -- methods used in kraken reclassification
        headline_result -- Short description of main result/virus presence TRUE or FALSE
        results -- Dictionary containing virus reclassification results
        server -- Server code is running on, one of "mscape" or "synthscape"
    Returns:
        onyx_analysis -- Class containing required fields for input to onyx analysis table
        exitcode -- Exit code for checks - will be 0 if all checks passed, 1 if any checks failed
    """
    from onyx_analysis_helper import onyx_analysis_helper_functions as oa  # type: ignore

    onyx_analysis = oa.OnyxAnalysis()
    onyx_analysis.add_analysis_details(
        analysis_name=f"{microbe}-kraken-reclassification",
        analysis_description=f"Kraken rerun with database designed for better representation of {microbe}",
    )
    onyx_analysis.add_package_metadata(package_name="kraken_reclassification")

    methods_fail = onyx_analysis.add_methods(methods_dict={"pipeline_settings": methods_dict})
    _, onyx_versions, query_exitcode = oa.get_data_and_versions_from_onyx(
        sample_id=record_id, server=server, fields=["climb_id"]
    )
    if query_exitcode == 0:
        versions_fail = onyx_analysis.add_versions_to_methods(
            tool_versions=versions_dict,
            onyx_versions=onyx_versions,
        )
    else:
        versions_fail = False

    results_fail = onyx_analysis.add_results(top_result=headline_result, results_dict=results)
    onyx_analysis.add_server_records(sample_id=record_id, server_name=server)
    onyx_analysis.outputs = "No s3 outputs"  # ty:ignore[invalid-assignment]
    required_field_fail, attribute_fail = onyx_analysis.check_analysis_object(publish_analysis=False)

    if any([methods_fail, versions_fail, results_fail, required_field_fail, attribute_fail]):
        logging.error("Incorrect attribute in analysis object, check logs for details")
        exitcode = 1
    else:
        logging.info("Correct attributes in analysis object")
        exitcode = 0
    return onyx_analysis, exitcode


def create_onyx_json(
    climb_id: str,
    microbe: str,
    methods: dict,
    versions: dict,
    report: str,
    results_json_path: Path,
    results_json_summary_path: Path,
    server: str,
    out_dir: str,
):
    # Convert JSON String to Python dict
    with Path(results_json_path).open() as json_file:
        results_json = json.load(json_file)
    with Path(results_json_summary_path).open() as json_file:
        results_json_summary = json.load(json_file)
    # Extract species and genus keys from summary dict
    result_metrics = {
        "summary_statistics": {},
        "full_results": results_json,
    }
    keys_to_extract = ["genus", "genus_taxids", "species", "species_taxids"]
    for key in keys_to_extract:
        result_metrics["summary_statistics"][key] = results_json_summary.pop(key)
    # Convert headline result to str
    presence_genus = results_json_summary[f"{microbe}_presence_genus"]
    presence_species = results_json_summary[f"{microbe}_presence_species"]
    results_summary = (
        f"Detected {microbe} at genus level: {presence_genus}; Detected {microbe} at species level: {presence_species}"
    )
    # Create analysis fields dict
    analysis_fields_dict, exitcode = create_analysis_fields(
        record_id=climb_id,
        microbe=microbe,
        methods_dict=methods,
        versions_dict=versions,
        results=result_metrics,  # Optional, needs to be a dictionary
        server=server,
        headline_result=results_summary,  # Required
        result_folder="",
    )
    return analysis_fields_dict, exitcode
