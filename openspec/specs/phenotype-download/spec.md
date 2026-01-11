# phenotype-download Specification

## Purpose
TBD - created by archiving change add-mbkbase-phenotype-downloader-fastapi. Update Purpose after archive.
## Requirements
### Requirement: Web tool for phenotype table download
The system SHALL provide a single-page web tool with a FastAPI proxy to fetch all pages of the MBKBase phenotype table and export the data as an xlsx file.

#### Scenario: User downloads all pages
- **WHEN** the user opens the page and triggers download
- **THEN** the system fetches all pagination pages from the target table
- **AND THEN** the system returns a single xlsx file containing all rows and columns

### Requirement: Proxy handles cross-origin fetching
The system SHALL use a FastAPI proxy to request the MBKBase table pages to avoid browser cross-origin restrictions.

#### Scenario: Browser triggers proxy fetch
- **WHEN** the browser requests the proxy endpoint
- **THEN** the proxy fetches the MBKBase pages and returns merged data

### Requirement: Error feedback for download failures
The system SHALL present a user-visible error message when the fetch or export fails.

#### Scenario: Fetch fails
- **WHEN** the proxy cannot fetch a page or parse table data
- **THEN** the user sees an error message describing the failure

