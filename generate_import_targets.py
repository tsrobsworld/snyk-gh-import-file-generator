#!/usr/bin/env python3
"""
Snyk Import File Generator

This script generates github-import-targets.json for use with snyk-api-import.
It reads an Excel or CSV file with GitHub organization names, queries GitHub
for non-archived repositories, and matches them with Snyk organizations and
GitHub Enterprise integration IDs.
"""

import os
import sys
import json
import argparse
import requests
import time
from typing import List, Dict, Optional
from pathlib import Path
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

try:
    import pandas as pd
except ImportError:
    print("Error: pandas is required. Install it with: pip install pandas openpyxl")
    sys.exit(1)


class GitHubAPI:
    """GitHub API client for fetching repositories."""
    
    def __init__(self, token: str, base_url: str = "https://api.github.com", verbose: bool = False):
        self.token = token
        self.base_url = base_url
        self.verbose = verbose
        self.headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json"
        }
        # Setup session with retries
        self.session = requests.Session()
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504]
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
    
    def get_org_repositories(self, org_name: str) -> List[Dict]:
        """
        Get all non-archived repositories for a GitHub organization.
        
        Args:
            org_name: GitHub organization name
            
        Returns:
            List of repository dictionaries with name, default_branch, and fork status
        """
        repos = []
        page = 1
        per_page = 100
        
        while True:
            url = f"{self.base_url}/orgs/{org_name}/repos"
            params = {
                "type": "all",
                "per_page": per_page,
                "page": page,
                "sort": "updated",
                "direction": "desc"
            }
            
            try:
                response = self.session.get(url, headers=self.headers, params=params, timeout=30)
                
                # Handle rate limiting
                if response.status_code == 403 and 'X-RateLimit-Remaining' in response.headers:
                    remaining = int(response.headers.get('X-RateLimit-Remaining', 0))
                    if remaining == 0:
                        reset_time = int(response.headers.get('X-RateLimit-Reset', time.time()))
                        wait_time = max(0, reset_time - int(time.time()))
                        if self.verbose:
                            print(f"  Rate limit reached. Waiting {wait_time} seconds...")
                        time.sleep(wait_time + 1)
                        continue
                
                response.raise_for_status()
                page_repos = response.json()
                
                if not page_repos:
                    break
                
                # Filter out archived repositories
                for repo in page_repos:
                    if not repo.get("archived", False):
                        # Use the owner from the API response to get correct capitalization
                        repo_owner = repo.get("owner", {}).get("login", org_name)
                        repos.append({
                            "name": repo["name"],
                            "owner": repo_owner,
                            "branch": repo.get("default_branch", "main"),
                            "fork": repo.get("fork", False)
                        })
                
                # Check if there are more pages
                if len(page_repos) < per_page:
                    break
                    
                page += 1
                
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 404:
                    print(f"Warning: Organization '{org_name}' not found on GitHub")
                    break
                elif e.response.status_code == 403:
                    print(f"Warning: Access denied for organization '{org_name}'. Check token permissions.")
                    break
                else:
                    raise
            except Exception as e:
                print(f"Error fetching repos for {org_name}: {e}")
                break
        
        return repos


class SnykAPI:
    """Snyk API client for fetching organization and integration information."""
    
    def __init__(self, token: str, base_url: str = "https://api.snyk.io", verbose: bool = False):
        self.token = token
        # Add https:// prefix if not present
        if not base_url.startswith('http://') and not base_url.startswith('https://'):
            base_url = f"https://{base_url}"
        # Ensure base_url doesn't already have /v1, then append it
        base_url = base_url.rstrip('/')
        if not base_url.endswith('/v1'):
            base_url = f"{base_url}/v1"
        self.base_url = base_url
        self.verbose = verbose
        self.headers = {
            "Authorization": f"token {token}",
            "Content-Type": "application/json"
        }
        # Setup session with retries
        self.session = requests.Session()
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504]
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
    
    def get_organizations(self) -> List[Dict]:
        """
        Get all organizations accessible by the Snyk token.
        
        Returns:
            List of organization dictionaries
        """
        url = f"{self.base_url}/orgs"
        
        try:
            response = self.session.get(url, headers=self.headers, timeout=30)
            response.raise_for_status()
            return response.json().get("orgs", [])
        except Exception as e:
            print(f"Error fetching Snyk organizations: {e}")
            return []
    
    def get_org_integrations(self, org_id: str) -> Dict[str, str]:
        """
        Get all integrations for a Snyk organization.
        
        Args:
            org_id: Snyk organization ID
            
        Returns:
            Dictionary mapping integration types to integration IDs
        """
        url = f"{self.base_url}/org/{org_id}/integrations"
        
        try:
            response = self.session.get(url, headers=self.headers, timeout=30)
            response.raise_for_status()
            # The v1 API returns a dict where keys are integration types and values are IDs
            integrations_dict = response.json()
            # Convert to list of dicts for backward compatibility
            return integrations_dict
        except Exception as e:
            if self.verbose:
                print(f"Error fetching integrations for org {org_id}: {e}")
            return {}
    
    def find_github_enterprise_integration(self, org_id: str) -> Optional[str]:
        """
        Find the GitHub integration ID for an organization.
        Checks in order: github-enterprise, github-cloud-app, then github.
        
        Args:
            org_id: Snyk organization ID
            
        Returns:
            Integration ID if found, None otherwise
        """
        integrations = self.get_org_integrations(org_id)
        
        if not integrations:
            return None
        
        # The v1 API returns a dict: {"github-enterprise": "id", "github-cloud-app": "id", ...}
        # Look for GitHub Enterprise integration first
        if "github-enterprise" in integrations:
            if self.verbose:
                print(f"  Found github-enterprise integration: {integrations['github-enterprise']}")
            return integrations["github-enterprise"]
        
        # Fall back to GitHub Cloud App if no Enterprise found
        if "github-cloud-app" in integrations:
            if self.verbose:
                print(f"  Found github-cloud-app integration: {integrations['github-cloud-app']}")
            return integrations["github-cloud-app"]
        
        # Fall back to regular GitHub integration if neither found
        if "github" in integrations:
            if self.verbose:
                print(f"  Found github integration: {integrations['github']}")
            return integrations["github"]
        
        return None
    
    def find_org_by_name(self, org_name: str) -> Optional[Dict]:
        """
        Find a Snyk organization by name (case-insensitive partial match).
        
        Args:
            org_name: Organization name to search for
            
        Returns:
            Organization dict with id and name, or None if not found
        """
        organizations = self.get_organizations()
        org_name_lower = org_name.lower()
        
        # Try exact match first
        for org in organizations:
            if org.get("name", "").lower() == org_name_lower:
                return org
        
        # Try partial match
        for org in organizations:
            if org_name_lower in org.get("name", "").lower():
                return org
        
        return None


class ImportTargetGenerator:
    """Main class for generating import targets JSON."""
    
    def __init__(self, github_token: str, snyk_token: str, github_base_url: str = None, snyk_base_url: str = None, verbose: bool = False, dry_run: bool = False, include_branch: bool = True):
        self.github = GitHubAPI(github_token, github_base_url or "https://api.github.com", verbose)
        self.snyk = SnykAPI(snyk_token, snyk_base_url or "api.snyk.io", verbose)
        self.verbose = verbose
        self.dry_run = dry_run
        self.include_branch = include_branch
        self.org_cache = {}  # Cache org lookups
    
    def read_input_file(self, file_path: str) -> Dict[str, Dict]:
        """
        Read GitHub organization names and Snyk organization mappings from Excel or CSV file.
        
        Args:
            file_path: Path to input file
            
        Returns:
            Dictionary mapping GitHub org names to Snyk org info (org_id, snyk_org_name, org_slug)
        """
        file_path_obj = Path(file_path)
        
        if not file_path_obj.exists():
            raise FileNotFoundError(f"Input file not found: {file_path}")
        
        try:
            # Try to read as Excel first
            if file_path.endswith(('.xlsx', '.xls')):
                df = pd.read_excel(file_path)
            else:
                df = pd.read_csv(file_path)
            
            # Look for required columns
            github_org_col = None
            org_id_col = None
            snyk_org_col = None
            org_slug_col = None
            
            for col in df.columns:
                col_lower = col.lower().strip()
                if "github" in col_lower and "org" in col_lower and "name" in col_lower:
                    github_org_col = col
                elif "org-id" in col_lower or "org_id" in col_lower or col_lower == "org-id":
                    org_id_col = col
                elif "snyk" in col_lower and "org" in col_lower and "name" in col_lower:
                    snyk_org_col = col
                elif "org-slug" in col_lower or "org_slug" in col_lower or col_lower == "org-slug":
                    org_slug_col = col
            
            # GitHub-Org-Name is required
            if github_org_col is None:
                # Fallback: try first column
                github_org_col = df.columns[0]
                print(f"Warning: 'GitHub-Org-Name' column not found. Using '{github_org_col}' instead.")
            
            # Build mapping dictionary
            org_mapping = {}
            
            for _, row in df.iterrows():
                github_org = str(row[github_org_col]).strip() if pd.notna(row[github_org_col]) else None
                if not github_org or github_org == 'nan':
                    continue
                
                # Get Org-ID if available
                org_id = None
                if org_id_col and pd.notna(row[org_id_col]):
                    org_id = str(row[org_id_col]).strip()
                
                # Get Snyk org name if available
                snyk_org_name = None
                if snyk_org_col and pd.notna(row[snyk_org_col]):
                    snyk_org_name = str(row[snyk_org_col]).strip()
                
                # Get org slug if available
                org_slug = None
                if org_slug_col and pd.notna(row[org_slug_col]):
                    org_slug = str(row[org_slug_col]).strip()
                
                org_mapping[github_org] = {
                    "org_id": org_id,
                    "snyk_org_name": snyk_org_name,
                    "org_slug": org_slug
                }
            
            return org_mapping
            
        except Exception as e:
            raise Exception(f"Error reading input file: {e}")
    
    def generate_targets(self, org_mapping: Dict[str, Dict]) -> List[Dict]:
        """
        Generate import targets for all organizations.
        
        Args:
            org_mapping: Dictionary mapping GitHub org names to Snyk org info
            
        Returns:
            List of target dictionaries
        """
        targets = []
        
        for github_org_name, snyk_info in org_mapping.items():
            print(f"\nProcessing organization: {github_org_name}")
            
            # Get repositories from GitHub
            repos = self.github.get_org_repositories(github_org_name)
            print(f"  Found {len(repos)} non-archived repositories")
            
            if not repos:
                continue
            
            # Use Org-ID from mapping if available, otherwise try to find by name
            org_id = snyk_info.get("org_id")
            
            if org_id:
                # Validate the org_id exists and is accessible
                org_id = org_id.strip()
                print(f"  Using Snyk organization ID from mapping: {org_id}")
                if snyk_info.get("snyk_org_name"):
                    print(f"  Snyk organization name: {snyk_info.get('snyk_org_name')}")
            else:
                # Fallback: try to find by name
                print(f"  Warning: No Org-ID found in mapping for '{github_org_name}'. Trying to find by name...")
                snyk_org = self.snyk.find_org_by_name(github_org_name)
                
                if not snyk_org:
                    print(f"  Warning: No matching Snyk organization found for '{github_org_name}'. Skipping.")
                    continue
                
                org_id = snyk_org.get("id")
                print(f"  Found Snyk organization: {snyk_org.get('name')} (ID: {org_id})")
            
            # Get GitHub integration ID (checks github-enterprise, github-cloud-app, then github)
            integration_id = self.snyk.find_github_enterprise_integration(org_id)
            
            if not integration_id:
                print(f"  Warning: No GitHub integration found for org {org_id}. Skipping.")
                continue
            
            if self.verbose:
                print(f"  Using GitHub integration: {integration_id}")
            
            # Generate targets for each repository
            for repo in repos:
                target_data = {
                    "fork": repo["fork"],
                    "name": repo["name"],
                    "owner": repo["owner"]
                }
                
                # Include branch by default (unless --no-branch flag is set)
                if self.include_branch:
                    target_data["branch"] = repo["branch"]
                
                target = {
                    "target": target_data,
                    "integrationId": integration_id,
                    "orgId": org_id
                }
                targets.append(target)
                
                if self.verbose or self.dry_run:
                    branch_info = f" ({repo['branch']})" if self.include_branch else ""
                    print(f"    Added: {repo['owner']}/{repo['name']}{branch_info}")
        
        return targets
    
    def write_output_file(self, targets: List[Dict], output_path: str):
        """
        Write targets to JSON file.
        
        Args:
            targets: List of target dictionaries
            output_path: Path to output JSON file
        """
        output_data = {"targets": targets}
        
        if self.dry_run:
            print(f"\n[DRY RUN] Would generate {len(targets)} import targets")
            print(f"[DRY RUN] Would write to: {output_path}")
            # Still write the file in dry-run mode for inspection
            print(f"[DRY RUN] Writing file anyway for inspection...")
        
        with open(output_path, 'w') as f:
            json.dump(output_data, f, indent=2)
        
        if not self.dry_run:
            print(f"\n✓ Generated {len(targets)} import targets")
            print(f"✓ Output written to: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate github-import-targets.json for snyk-api-import",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Using environment variables
  export GITHUB_TOKEN=your_github_token
  export SNYK_TOKEN=your_snyk_token
  python generate_import_targets.py mapping-example.xlsx

  # Using command-line arguments
  python generate_import_targets.py mapping-example.xlsx \\
    --github-token $GITHUB_TOKEN \\
    --snyk-token $SNYK_TOKEN \\
    --output github-import-targets.json

  # For GitHub Enterprise
  python generate_import_targets.py mapping-example.xlsx \\
    --github-base-url https://github.enterprise.com/api/v3

  # For Snyk US-02 region
  python generate_import_targets.py mapping-example.xlsx \\
    --snyk-base-url api.us.snyk.io

  # For Snyk EU-01 region
  python generate_import_targets.py mapping-example.xlsx \\
    --snyk-base-url api.eu.snyk.io

  # For Snyk AU-01 region
  python generate_import_targets.py mapping-example.xlsx \\
    --snyk-base-url api.au.snyk.io

  # Exclude branch information (if custom-branch feature is not enabled)
  python generate_import_targets.py mapping-example.xlsx \\
    --no-branch
        """
    )
    
    parser.add_argument(
        "input_file",
        help="Path to input Excel (.xlsx) or CSV file with GitHub-Org-Name column"
    )
    
    parser.add_argument(
        "--github-token",
        help="GitHub personal access token (or set GITHUB_TOKEN env var)",
        default=os.getenv("GITHUB_TOKEN")
    )
    
    parser.add_argument(
        "--snyk-token",
        help="Snyk API token (or set SNYK_TOKEN env var)",
        default=os.getenv("SNYK_TOKEN")
    )
    
    parser.add_argument(
        "--github-base-url",
        help="GitHub API base URL (for GitHub Enterprise, default: https://api.github.com)",
        default=os.getenv("GITHUB_BASE_URL", "https://api.github.com")
    )
    
    parser.add_argument(
        "--snyk-base-url",
        help="Snyk API base domain (for different regions, default: api.snyk.io). Examples: api.us.snyk.io (US-02), api.eu.snyk.io (EU-01), api.au.snyk.io (AU-01). The /v1 path will be appended automatically.",
        default=os.getenv("SNYK_BASE_URL", "api.snyk.io")
    )
    
    parser.add_argument(
        "--output",
        help="Output JSON file path (default: github-import-targets.json)",
        default="github-import-targets.json"
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose output"
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Perform a dry run without writing the output file"
    )
    
    parser.add_argument(
        "--no-branch",
        action="store_false",
        dest="include_branch",
        help="Exclude branch information from targets (use if Snyk custom-branch feature is not enabled)"
    )
    
    args = parser.parse_args()
    
    # Validate tokens
    if not args.github_token:
        print("Error: GitHub token is required. Set GITHUB_TOKEN env var or use --github-token")
        sys.exit(1)
    
    if not args.snyk_token:
        print("Error: Snyk token is required. Set SNYK_TOKEN env var or use --snyk-token")
        sys.exit(1)
    
    try:
        # Initialize generator
        generator = ImportTargetGenerator(
            github_token=args.github_token,
            snyk_token=args.snyk_token,
            github_base_url=args.github_base_url,
            snyk_base_url=args.snyk_base_url,
            verbose=args.verbose,
            dry_run=args.dry_run,
            include_branch=args.include_branch
        )
        
        # Read input file
        print(f"Reading input file: {args.input_file}")
        org_mapping = generator.read_input_file(args.input_file)
        print(f"Found {len(org_mapping)} organization(s) to process")
        
        # Generate targets
        targets = generator.generate_targets(org_mapping)
        
        # Write output file
        generator.write_output_file(targets, args.output)
        
        print("\n✓ Success!")
        
    except Exception as e:
        print(f"\n✗ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
