# Snyk Import File Generator

A Python tool to generate `github-import-targets.json` for use with [snyk-api-import](https://github.com/snyk/snyk-api-import).

## Prerequisites

- Python 3.7 or higher
- GitHub personal access token with `repo` and `read:org` scopes
- Snyk API token with organization access
- `snyk-api-import` installed (via npm or executable)

## Installation

```bash
pip install -r requirements.txt
```

## Input File Format

Your input file (Excel `.xlsx` or CSV) should contain columns:
- `GitHub-Org-Name`: GitHub organization name
- `Org-ID`: Snyk organization ID (optional, will try to match by name if not provided)
- `Snyk-Org-Name`: Snyk organization name (optional)
- `Org-Slug`: Snyk organization slug (optional)

Example CSV:
```csv
GitHub-Org-Name,Snyk-Org-Name,Org-Slug,Org-ID
my-org,Team Alpha,team-alpha,fdf3b63a-9a4e-43d8-bae3-85212f002bea
```

## Usage

### Step 1: Generate Import Targets

Set environment variables:
```bash
export GITHUB_TOKEN=your_github_token
export SNYK_TOKEN=your_snyk_token
```

Run the generator:
```bash
python generate_import_targets.py new-mapping.csv
```

For different Snyk regions:
```bash
# US-02 region
python generate_import_targets.py new-mapping.csv --snyk-base-url api.us.snyk.io

# EU-01 region
python generate_import_targets.py new-mapping.csv --snyk-base-url api.eu.snyk.io

# AU-01 region
python generate_import_targets.py new-mapping.csv --snyk-base-url api.au.snyk.io
```

Or set environment variable:
```bash
export SNYK_BASE_URL=api.us.snyk.io
python generate_import_targets.py new-mapping.csv
```

Options:
- `--output`: Output file path (default: `github-import-targets.json`)
- `--github-base-url`: GitHub API base URL for GitHub Enterprise
- `--snyk-base-url`: Snyk API base domain for different regions (default: `api.snyk.io`)
  - US-01: `api.snyk.io` (default)
  - US-02: `api.us.snyk.io`
  - EU-01: `api.eu.snyk.io`
  - AU-01: `api.au.snyk.io`
  
  The `/v1` path is appended automatically.
- `--verbose`: Enable verbose output
- `--dry-run`: Preview without writing file

### Step 2: Run the Import

The wrapper automatically handles chunking for files with more than 100 targets:

```bash
python run_import.py github-import-targets.json
```

Options:
- `--chunk-size`: Number of targets per chunk (default: 100)
- `--verbose`: Enable verbose output
- `--dry-run`: Preview without running imports

Or use `snyk-api-import` directly:
```bash
snyk-api-import import --file github-import-targets.json
```

## Troubleshooting

**"Organization not found on GitHub"**
- Verify the organization name is correct
- Check that your GitHub token has access to the organization

**"No matching Snyk organization found"**
- Verify the organization exists in Snyk
- Check that your Snyk token has access to the organization
- Provide `Org-ID` in the input file to skip name matching

**"No GitHub Enterprise integration found"**
- Verify the Snyk organization has a GitHub Enterprise integration configured
