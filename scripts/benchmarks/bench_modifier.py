#!/usr/bin/env python3
"""
Code modifier for reinforcement learning loop.
Safely applies optimization suggestions to codebase with backup and rollback support.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


class CodeModifier:
    """Safely modifies code files with backup and version tracking."""
    
    def __init__(self, backup_dir: Path = None):
        self.backup_dir = backup_dir or Path("app/prompts/backups")
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.modification_log: List[Dict[str, Any]] = []
    
    def create_backup(self, filepath: Path) -> Path:
        """Create a backup of the file before modification."""
        if not filepath.exists():
            return None
        
        # Create versioned backup
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"{filepath.name}.v{timestamp}"
        backup_path = self.backup_dir / backup_name
        
        shutil.copy2(filepath, backup_path)
        return backup_path
    
    def apply_optimization(self, optimization: Dict[str, Any]) -> Dict[str, Any]:
        """Apply a single optimization to the target file."""
        
        target_file_str = optimization.get("target_file", "")
        target_section = optimization.get("target_section", "")
        modification_type = optimization.get("modification", "")
        content = optimization.get("content", "")
        
        target_file = Path(target_file_str)
        
        if not target_file.exists():
            return {
                "success": False,
                "error": f"Target file not found: {target_file}",
                "optimization": optimization,
            }
        
        # Create backup
        backup_path = self.create_backup(target_file)
        
        # Read current content
        with open(target_file, "r", encoding="utf-8") as f:
            current_content = f.read()
        
        # Apply modification based on type
        try:
            if modification_type == "add":
                new_content = self._add_content(current_content, target_section, content)
            elif modification_type == "enhance":
                new_content = self._enhance_section(current_content, target_section, content)
            elif modification_type == "replace":
                new_content = self._replace_section(current_content, target_section, content)
            else:
                return {
                    "success": False,
                    "error": f"Unknown modification type: {modification_type}",
                    "optimization": optimization,
                }
            
            # Write modified content
            with open(target_file, "w", encoding="utf-8") as f:
                f.write(new_content)
            
            result = {
                "success": True,
                "target_file": target_file_str,
                "modification_type": modification_type,
                "backup_path": str(backup_path) if backup_path else None,
                "reason": optimization.get("reason", ""),
                "timestamp": datetime.now().isoformat(),
            }
            
            # Log modification
            self.modification_log.append(result)
            
            return result
            
        except Exception as e:
            # Restore from backup on error
            if backup_path and backup_path.exists():
                shutil.copy2(backup_path, target_file)
            
            return {
                "success": False,
                "error": str(e),
                "optimization": optimization,
                "restored_from_backup": True if backup_path else False,
            }
    
    def _add_content(self, content: str, section: str, new_content: str) -> str:
        """Add content after the specified section."""
        # Find the section
        section_pattern = rf'{section}\s*=\s*"""'
        match = re.search(section_pattern, content)
        
        if match:
            # Find the end of the section (closing """)
            start_pos = match.end()
            closing_pos = content.find('"""', start_pos)
            
            if closing_pos != -1:
                # Insert new content after the section
                insert_pos = closing_pos + 3
                return content[:insert_pos] + new_content + "\n" + content[insert_pos:]
        
        # If section not found, append to end
        return content + "\n" + new_content + "\n"
    
    def _enhance_section(self, content: str, section: str, enhancement: str) -> str:
        """Enhance existing section with additional content."""
        section_pattern = rf'{section}\s*=\s*"""'
        match = re.search(section_pattern, content)
        
        if match:
            start_pos = match.end()
            closing_pos = content.find('"""', start_pos)
            
            if closing_pos != -1:
                # Insert enhancement before the closing """
                return content[:closing_pos] + enhancement + "\n" + content[closing_pos:]
        
        # If section not found, append to end
        return content + "\n" + enhancement + "\n"
    
    def _replace_section(self, content: str, section: str, new_content: str) -> str:
        """Replace the entire section."""
        section_pattern = rf'{section}\s*=\s*""".*?"""'
        match = re.search(section_pattern, content, re.DOTALL)
        
        if match:
            # Replace the entire section
            new_section = f'{section} = """{new_content}"""'
            return content[:match.start()] + new_section + content[match.end():]
        
        # If section not found, append as new section
        return content + f"\n{section} = \"\"\"{new_content}\"\"\"\n"
    
    def apply_optimizations(self, optimizations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Apply multiple optimizations in sequence."""
        results = []
        
        for opt in optimizations:
            result = self.apply_optimization(opt)
            results.append(result)
            
            # Stop if a critical modification fails
            if not result.get("success") and opt.get("priority") == "high":
                print(f"Warning: High-priority modification failed: {result.get('error')}", file=sys.stderr)
        
        return results
    
    def save_modification_log(self, output_path: Path) -> None:
        """Save the modification log to a file."""
        log_data = {
            "timestamp": datetime.now().isoformat(),
            "modifications_count": len(self.modification_log),
            "modifications": self.modification_log,
        }
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(log_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    
    def rollback(self, backup_path: Path, target_file: Path) -> bool:
        """Rollback a file to a specific backup."""
        if not backup_path.exists():
            return False
        
        try:
            shutil.copy2(backup_path, target_file)
            return True
        except Exception as e:
            print(f"Rollback failed: {e}", file=sys.stderr)
            return False


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python bench_modifier.py <optimizations_json_file> [--dry-run]", file=sys.stderr)
        print("Example: python bench_modifier.py checkpoints/iter_1/optimizations.json", file=sys.stderr)
        return 1
    
    optimizations_path = sys.argv[1]
    dry_run = "--dry-run" in sys.argv
    
    with open(optimizations_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    optimizations = data.get("optimizations", [])
    iteration = data.get("iteration", 0)
    
    if not optimizations:
        print("No optimizations to apply", file=sys.stderr)
        return 0
    
    print(f"Applying {len(optimizations)} optimizations for iteration {iteration}...", file=sys.stderr)
    
    modifier = CodeModifier()
    
    if dry_run:
        print("DRY RUN MODE - No actual modifications will be made", file=sys.stderr)
        for i, opt in enumerate(optimizations):
            print(f"  {i+1}. {opt.get('target_file')} ({opt.get('modification')}) - {opt.get('reason', '')}", file=sys.stderr)
        return 0
    
    # Apply optimizations
    results = modifier.apply_optimizations(optimizations)
    
    # Save modification log
    log_path = Path(optimizations_path).parent / "modifications.json"
    modifier.save_modification_log(log_path)
    
    # Report results
    successful = sum(1 for r in results if r.get("success"))
    failed = len(results) - successful
    
    print(f"\nApplied {successful}/{len(results)} optimizations successfully", file=sys.stderr)
    
    if failed > 0:
        print(f"Failed: {failed} optimizations", file=sys.stderr)
        for i, result in enumerate(results):
            if not result.get("success"):
                print(f"  {i+1}. {result.get('error')}", file=sys.stderr)
    
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
