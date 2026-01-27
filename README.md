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
  
- `--no-branch`: Exclude branch information from targets (use if Snyk custom-branch feature is not enabled)
  - Note: Branch information is included by default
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

**Snyk API Regions:**
The `snyk-api-import` tool uses the `SNYK_API` environment variable to determine which API region to use. **This is required** for non-default regions (US-02, EU-01, AU-01). Set this to match the region you used when generating the import file:

```bash
# For US-02 region (api.us.snyk.io)
export SNYK_API=https://api.us.snyk.io/v1
python run_import.py github-import-targets.json

# For EU-01 region (api.eu.snyk.io)
export SNYK_API=https://api.eu.snyk.io/v1
python run_import.py github-import-targets.json

# For AU-01 region (api.au.snyk.io)
export SNYK_API=https://api.au.snyk.io/v1
python run_import.py github-import-targets.json

# Or set it inline with other environment variables
SNYK_API=https://api.us.snyk.io/v1 python run_import.py github-import-targets.json
```

**SSL Certificate Issues:**
If you encounter SSL certificate errors, set environment variables before running:
```bash
# Disable SSL verification (for self-signed certificates)
NODE_TLS_REJECT_UNAUTHORIZED=0 SNYK_API=https://api.us.snyk.io/v1 python run_import.py github-import-targets.json

# Or use custom CA certificate
NODE_EXTRA_CA_CERTS=/path/to/ca-cert.pem SNYK_API=https://api.us.snyk.io/v1 python run_import.py github-import-targets.json
```

Or use `snyk-api-import` directly:
```bash
# Set SNYK_API for the correct region (required for US-02, EU-01, AU-01)
DEBUG=* NODE_TLS_REJECT_UNAUTHORIZED=0 SNYK_API=https://api.us.snyk.io/v1 snyk-api-import import --file github-import-targets.json

# Or set it separately
export SNYK_API=https://api.us.snyk.io/v1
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

**"404 NotFoundError" or "Request failed with status code 404"**
- This usually means the `SNYK_API` environment variable is not set correctly
- Ensure `SNYK_API` includes the `/v1` path prefix: `https://api.us.snyk.io/v1` (not just `https://api.us.snyk.io`)
- The region in `SNYK_API` must match the region used when generating the import file
- Example for US-02: `SNYK_API=https://api.us.snyk.io/v1`
- Example for EU-01: `SNYK_API=https://api.eu.snyk.io/v1`
- Example for AU-01: `SNYK_API=https://api.au.snyk.io/v1`
