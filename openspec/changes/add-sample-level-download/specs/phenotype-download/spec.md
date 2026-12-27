## MODIFIED Requirements
### Requirement: Web tool for phenotype table download
The system SHALL provide a single-page web tool with a FastAPI proxy that fetches all pages of both the Germplasm Level and Sample Level tables of an MBKBase trait page, and exports each level that has data as its own xlsx file.

#### Scenario: Both levels have data
- **WHEN** the user triggers a download for a trait with Germplasm Level and Sample Level data
- **THEN** the system fetches all pagination pages of both tables
- **AND THEN** the user receives two xlsx files, each containing all rows and the column headers of its own level

#### Scenario: Only one level has data
- **WHEN** the user triggers a download for a trait where only one level has data
- **THEN** the user receives one xlsx file for that level
- **AND THEN** the page states that the other level has no data

#### Scenario: Neither level has data
- **WHEN** the user triggers a download for a trait where neither level has data
- **THEN** no file is produced
- **AND THEN** the page states that the trait has no data to download

### Requirement: Error feedback for download failures
The system SHALL present a user-visible error message when the fetch or export fails, and SHALL still provide the file of a level that succeeded when the other level fails.

#### Scenario: Fetch fails
- **WHEN** the proxy cannot fetch a page or parse table data
- **THEN** the user sees an error message describing the failure

#### Scenario: One level fails
- **WHEN** one level fails and the other level completes with data
- **THEN** the user can download the file of the completed level
- **AND THEN** the page identifies the failed level and describes the failure

## ADDED Requirements
### Requirement: Level availability determined by data API
The system SHALL determine whether a level has data from the record count returned by the MBKBase data API, not from the record counts displayed on the trait page.

#### Scenario: Page count disagrees with the data API
- **WHEN** the trait page shows 0 records for a level but the data API returns records for it
- **THEN** the system downloads that level and produces its xlsx file

### Requirement: Result files identify trait and level
The system SHALL name each result file with the trait name and the level.

#### Scenario: File names for a trait
- **WHEN** the user downloads both levels of trait `PH`
- **THEN** the files are named `PH_Germplasm.xlsx` and `PH_Sample.xlsx`
