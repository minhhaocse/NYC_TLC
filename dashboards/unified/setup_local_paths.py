"""Configure local Gold data folder paths for dashboards/unified/NYC_TLC_Dashboard.pbip.

Usage:
    python dashboards/unified/setup_local_paths.py
or double-click dashboards/unified/setup_local_paths.bat on Windows.
"""

from __future__ import annotations

import re
from pathlib import Path


def main() -> None:
    dash_dir = Path(__file__).resolve().parent
    repo_root = dash_dir.parents[1]
    gold_dir = repo_root / "data" / "gold" / "unified"
    cluster_dir = gold_dir / "clustering"
    expr_path = dash_dir / "NYC_TLC_Dashboard.SemanticModel" / "definition" / "expressions.tmdl"

    if not gold_dir.exists():
        raise FileNotFoundError(f"Unified Gold folder not found: {gold_dir}")
    if not cluster_dir.exists():
        raise FileNotFoundError(f"Clustering Gold folder not found: {cluster_dir}")
    if not expr_path.exists():
        raise FileNotFoundError(f"expressions.tmdl not found: {expr_path}")

    gold_str = str(gold_dir).replace('"', '""')
    clu_str = str(cluster_dir).replace('"', '""')

    txt = expr_path.read_text(encoding="utf-8")
    txt, n1 = re.subn(
        r'^(expression pGoldFolderPath = )"[^"]*"',
        lambda m: f'{m.group(1)}"{gold_str}"',
        txt,
        count=1,
        flags=re.MULTILINE,
    )
    txt, n2 = re.subn(
        r'^(expression pClusterGoldFolderPath = )"[^"]*"',
        lambda m: f'{m.group(1)}"{clu_str}"',
        txt,
        count=1,
        flags=re.MULTILINE,
    )
    assert n1 == 1 and n2 == 1, f"Failed to update parameters (n1={n1}, n2={n2})"
    expr_path.write_text(txt, encoding="utf-8")

    print("Updated Power BI parameters successfully:")
    print(f"  pGoldFolderPath        = {gold_dir}")
    print(f"  pClusterGoldFolderPath = {cluster_dir}")
    print("\nNext step: Open dashboards/unified/NYC_TLC_Dashboard.pbip in Power BI Desktop and click Refresh.")


if __name__ == "__main__":
    main()
