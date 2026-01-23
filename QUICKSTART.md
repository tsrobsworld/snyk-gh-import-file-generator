# Quick Start Guide

## Installation

```bash
pip install -r requirements.txt
```

## Basic Usage

1. **Set up your tokens:**
   ```bash
   export GITHUB_TOKEN=your_github_token
   export SNYK_TOKEN=your_snyk_token
   ```

2. **Prepare your input file:**
   - Create an Excel (`.xlsx`) or CSV file with a column named `GitHub-Org-Name`
   - List the GitHub organizations you want to import

3. **Run the generator:**
   ```bash
   python generate_import_targets.py mapping-example.xlsx
   ```

4. **Use with snyk-api-import:**
   ```bash
   snyk-api-import import --file github-import-targets.json
   ```

## Example Input File

Create `orgs.csv`:
```csv
GitHub-Org-Name
my-organization
another-org
```

Or use Excel with the same column name.

## What It Does

1. Reads organization names from your input file
2. Queries GitHub API for all non-archived repositories in each organization
3. Matches organizations with Snyk organizations
4. Finds GitHub Enterprise integration IDs
5. Generates `github-import-targets.json` in the correct format

## Tips

- Use `--dry-run` to preview what will be generated
- Use `--verbose` to see detailed progress
- The tool automatically handles rate limiting and retries
- Archived repositories are automatically excluded
