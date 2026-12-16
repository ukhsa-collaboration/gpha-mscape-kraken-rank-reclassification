# GPHA mSCAPE Kraken Rank Reclassification

## v1.0.10 - Fix checking of version information retrieval from onyx
### Fixed
- Version fail check changed so if there is an error retrieving version info
  from onyx, this is correctly handled and an error raised.

## v1.0.9 - Add onyx versions to analysis json
### Added
- Onyx versions to analysis json in create_analysis_fields

## v1.0.8 - Update package name and other minor amends
### Changed
- Rename package in pyproject.toml from "detect_rank" to "kraken_reclassification"
- Convert headline result from dict to string in create_onyx_json()
- Shorten analysis_name submitted to onyx in create_analysis_fields()
- Fixed json type hints and arg names in create_onyx_json()


## v1.0.7 - Fix onyx error caused by result field being greater than 200 characters in length
### Changed
- Move species and genus summary dict from result to result_metrics dict as a summary_statistics sub-dict in create_onyx_json()
- Move scylla style results to sub-dict in result_metrics dict

### Removed
- Remove unused results argument from CLI and create_onyx_json function


## v1.0.6 - Add versions to analysis json
### Changed
- Moved kraken version from methods dict into versions dict
- Renamed kraken_settings to pipeline_settings in
  methods.
- Split methods into two sub-dictionaries, one for kraken
  settings, one for the reclassification tool.

### Added
- Added function to create versions dict for tools used in the
  reclassification pipeline.
- Added versions to onyx analysis json creation.

## v1.0.5 - Remove capitalistion from taxonomic group
### Changed
- Removed capitalisation from normalise_choice() function in cli.py. This ensures
  references to taxonomic group within files and in file names is consistent and
  always the lower case version.

## v1.0.4 - Add error handling for empty taxon dataframes
### Fixed
- Add if/else logic to create_json() so a json with a null entry is still written
  to file when no species or genera are present for the taxonomic group of
  interest. This fixes an issue encountered where the code would error out when
  taxa dataframes were empty.

## v1.0.3 - Update Docker container
### Changed
- Updated Dockerfile to use miniforge3 container as base image
- Updated Dockerfile to include conda commands to install taxonkit and python 3.14

## 30.11.2026 - Kraken reclassification - v1.0.2
Updating code to be compatible with onyx and orange box requirements. Also
some general chores and tidying such as ruff fixes and bumping python versions.

### Changed
- Path to version in pyproject.toml
- Updated pipeline metadata to be taken from package metadata for the codebase
- Updated existing functions to add methods to onyx analysis object
- Updated PR template to new version.

### Added
- Project urls to pyproject.toml
- Function to make methods dict containing kraken methods, params, and versions

### Fixed
- Updated codebase to return an exitcode of 1 if any invalid attributes in the
  onyx analysis object. If all correct, an analysis json is made and exitcode
  of 0 returned.
- Applied pre-commit checks including ruff fixes to formatting in various files.

### Removed
- Removed unused functions in data_reformatting module

### Security
- Bumped python versions to 3.14 in pyproject.toml, Dockerfile, test-build.yml workflow
- Bumped onyx analysis helper version in pyproject.toml to version using python 3.14
---
---

## 13.11.2026 Version: 1.0.1

About: takes in Kraken report (and reformated report) files and creates collapsible json files for mSCAPE:

1. copy of Scylla reporting
2. cropped rank search presence

Features:

- aggregate-results function
- detect-rank function
  - uses TaxaPlease to search for microorganism family in Kraken report file
