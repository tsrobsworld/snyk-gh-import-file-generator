#!/usr/bin/env python3
"""
Snyk API Import Wrapper

This script wraps snyk-api-import to handle large import files by splitting
them into chunks of 100 targets and running the import sequentially.
"""

import os
import sys
import json
import argparse
import subprocess
import shutil
import tempfile
from pathlib import Path
from typing import List, Dict, Optional


class SnykImportRunner:
    """Wrapper for snyk-api-import that handles chunking large files."""
    
    def __init__(self, chunk_size: int = 100, verbose: bool = False, dry_run: bool = False):
        self.chunk_size = chunk_size
        self.verbose = verbose
        self.dry_run = dry_run
        self.temp_dir = None
        self.snyk_cmd = self._find_snyk_api_import()
    
    def _find_snyk_api_import(self) -> Optional[str]:
        """
        Find snyk-api-import executable.
        Checks for:
        1. npx (preferred - works around ES module issues)
        2. Executable in PATH (with validation)
        
        Returns:
            Command to run snyk-api-import, or None if not found
        """
        # Prefer npx first (works around ES module compatibility issues)
        if shutil.which("npx"):
            if self.verbose:
                print("✓ Found npx, will use: npx snyk-api-import")
            return "npx"
        
        # Check for executable in PATH
        if shutil.which("snyk-api-import"):
            # Test if it actually works (may have ES module issues)
            try:
                result = subprocess.run(
                    ["snyk-api-import", "help"],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                # If it works, use it
                if result.returncode == 0 or "snyk-api-import" in result.stdout or "snyk-api-import" in result.stderr:
                    if self.verbose:
                        print("✓ Found working snyk-api-import executable in PATH")
                    return "snyk-api-import"
                else:
                    # If it fails, prefer npx if available
                    if self.verbose:
                        print("⚠ Global snyk-api-import found but may have issues, trying npx...")
            except Exception:
                # If validation fails, try npx
                if self.verbose:
                    print("⚠ Global snyk-api-import found but validation failed, trying npx...")
        
        # Fallback: check for npm and suggest npx
        if shutil.which("npm"):
            if self.verbose:
                print("⚠ snyk-api-import not found or has issues. Please use: npx snyk-api-import")
            return None
        
        return None
    
    def _validate_snyk_api_import(self) -> bool:
        """Validate that snyk-api-import is available and working."""
        if not self.snyk_cmd:
            print("✗ Error: snyk-api-import not found.")
            print("  Please install it using one of the following:")
            print("    npm install -g snyk-api-import")
            print("    or download from: https://github.com/snyk/snyk-api-import/releases")
            return False
        
        # Test the command
        try:
            if self.snyk_cmd == "npx":
                cmd = ["npx", "--yes", "snyk-api-import", "help"]
            else:
                cmd = [self.snyk_cmd, "help"]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0 or "snyk-api-import" in result.stdout or "snyk-api-import" in result.stderr:
                if self.verbose:
                    print(f"✓ Validated snyk-api-import command: {self.snyk_cmd}")
                return True
        except subprocess.TimeoutExpired:
            print("✗ Error: snyk-api-import command timed out")
            return False
        except Exception as e:
            if self.verbose:
                print(f"  Warning: Could not validate command: {e}")
            # Still return True as the command might work
            return True
        
        return False
    
    def _split_targets(self, targets: List[Dict]) -> List[List[Dict]]:
        """
        Split targets into chunks.
        
        Args:
            targets: List of target dictionaries
            
        Returns:
            List of target chunks
        """
        chunks = []
        for i in range(0, len(targets), self.chunk_size):
            chunk = targets[i:i + self.chunk_size]
            chunks.append(chunk)
        return chunks
    
    def _write_chunk_file(self, chunk: List[Dict], chunk_num: int) -> Path:
        """
        Write a chunk to a temporary JSON file.
        
        Args:
            chunk: List of targets for this chunk
            chunk_num: Chunk number (for naming)
            
        Returns:
            Path to the temporary file
        """
        if not self.temp_dir:
            self.temp_dir = tempfile.mkdtemp(prefix="snyk-import-chunks-")
        
        chunk_file = Path(self.temp_dir) / f"chunk-{chunk_num:03d}.json"
        
        chunk_data = {"targets": chunk}
        with open(chunk_file, 'w') as f:
            json.dump(chunk_data, f, indent=2)
        
        return chunk_file
    
    def _run_import(self, import_file: Path) -> bool:
        """
        Run snyk-api-import on a file.
        
        Args:
            import_file: Path to the import JSON file
            
        Returns:
            True if successful, False otherwise
        """
        if self.dry_run:
            print(f"[DRY RUN] Would run: {self.snyk_cmd} import --file {import_file}")
            return True
        
        try:
            if self.snyk_cmd == "npx":
                cmd = ["npx", "--yes", "snyk-api-import", "import", "--file", str(import_file)]
            else:
                cmd = [self.snyk_cmd, "import", "--file", str(import_file)]
            
            if self.verbose:
                print(f"  Running: {' '.join(cmd)}")
            
            # Run the command and stream output
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True
            )
            
            # Stream output in real-time
            for line in process.stdout:
                print(f"    {line.rstrip()}")
            
            process.wait()
            
            if process.returncode == 0:
                return True
            else:
                print(f"  ✗ Import failed with exit code {process.returncode}")
                return False
                
        except KeyboardInterrupt:
            print("\n  ✗ Import interrupted by user")
            return False
        except Exception as e:
            print(f"  ✗ Error running import: {e}")
            return False
    
    def run_import(self, import_file: str) -> bool:
        """
        Run import, splitting into chunks if necessary.
        
        Args:
            import_file: Path to the import JSON file
            
        Returns:
            True if all imports succeeded, False otherwise
        """
        import_path = Path(import_file)
        
        if not import_path.exists():
            print(f"✗ Error: Import file not found: {import_file}")
            return False
        
        # Validate snyk-api-import is available
        if not self._validate_snyk_api_import():
            return False
        
        # Read the import file
        try:
            with open(import_path, 'r') as f:
                data = json.load(f)
            
            targets = data.get("targets", [])
            
            if not targets:
                print("✗ Error: No targets found in import file")
                return False
            
            total_targets = len(targets)
            print(f"\n📦 Import file contains {total_targets} target(s)")
            
            # Check if we need to split
            if total_targets <= self.chunk_size:
                print(f"✓ File size is within limit ({self.chunk_size}), running single import...")
                return self._run_import(import_path)
            
            # Split into chunks
            chunks = self._split_targets(targets)
            num_chunks = len(chunks)
            
            print(f"📦 Splitting into {num_chunks} chunk(s) of up to {self.chunk_size} targets each")
            
            if self.dry_run:
                print(f"[DRY RUN] Would process {num_chunks} chunk(s)")
                for i, chunk in enumerate(chunks, 1):
                    chunk_file = self._write_chunk_file(chunk, i)
                    print(f"  Chunk {i}: {len(chunk)} targets -> {chunk_file}")
                return True
            
            # Process each chunk
            success_count = 0
            failed_chunks = []
            
            for i, chunk in enumerate(chunks, 1):
                print(f"\n🔄 Processing chunk {i}/{num_chunks} ({len(chunk)} targets)...")
                
                chunk_file = self._write_chunk_file(chunk, i)
                
                if self.verbose:
                    print(f"  Chunk file: {chunk_file}")
                
                if self._run_import(chunk_file):
                    success_count += 1
                    print(f"  ✓ Chunk {i}/{num_chunks} completed successfully")
                else:
                    failed_chunks.append(i)
                    print(f"  ✗ Chunk {i}/{num_chunks} failed")
                
                # Clean up chunk file immediately after processing
                try:
                    chunk_file.unlink()
                except Exception as e:
                    if self.verbose:
                        print(f"  Warning: Could not delete chunk file: {e}")
            
            # Clean up temp directory
            self.cleanup()
            
            # Summary
            print(f"\n{'='*60}")
            print(f"📊 Import Summary:")
            print(f"  Total targets: {total_targets}")
            print(f"  Chunks processed: {num_chunks}")
            print(f"  Successful: {success_count}")
            print(f"  Failed: {len(failed_chunks)}")
            
            if failed_chunks:
                print(f"  Failed chunks: {failed_chunks}")
                return False
            
            print(f"  ✓ All chunks imported successfully!")
            return True
            
        except json.JSONDecodeError as e:
            print(f"✗ Error: Invalid JSON in import file: {e}")
            return False
        except Exception as e:
            print(f"✗ Error: {e}")
            return False
    
    def cleanup(self):
        """Clean up temporary files and directories."""
        if self.temp_dir and Path(self.temp_dir).exists():
            try:
                shutil.rmtree(self.temp_dir)
                if self.verbose:
                    print(f"  ✓ Cleaned up temporary directory: {self.temp_dir}")
            except Exception as e:
                if self.verbose:
                    print(f"  Warning: Could not clean up temp directory: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Wrapper for snyk-api-import that handles chunking large import files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run import with default chunk size (100)
  python run_import.py github-import-targets.json

  # Run with custom chunk size
  python run_import.py github-import-targets.json --chunk-size 50

  # Dry run to see what would happen
  python run_import.py github-import-targets.json --dry-run

  # Verbose output
  python run_import.py github-import-targets.json --verbose

  # For SSL certificate issues, set environment variable before running:
  # NODE_TLS_REJECT_UNAUTHORIZED=0 python run_import.py github-import-targets.json
  # Or: NODE_EXTRA_CA_CERTS=/path/to/ca-cert.pem python run_import.py github-import-targets.json
        """
    )
    
    parser.add_argument(
        "import_file",
        help="Path to github-import-targets.json file"
    )
    
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=100,
        help="Number of targets per chunk (default: 100)"
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose output"
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Perform a dry run without actually running imports"
    )
    
    args = parser.parse_args()
    
    if args.chunk_size < 1:
        print("✗ Error: chunk-size must be at least 1")
        sys.exit(1)
    
    runner = SnykImportRunner(
        chunk_size=args.chunk_size,
        verbose=args.verbose,
        dry_run=args.dry_run
    )
    
    try:
        success = runner.run_import(args.import_file)
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n✗ Interrupted by user")
        runner.cleanup()
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        runner.cleanup()
        sys.exit(1)


if __name__ == "__main__":
    main()
