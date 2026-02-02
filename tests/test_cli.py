import json
import subprocess
import sys
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "src" / "skysat_latest.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        check=True,
        capture_output=True,
        text=True,
    )


def test_skysat_demo_outputs_json():
    result = run_cli("--provider", "skysat-demo")
    payload = json.loads(result.stdout)
    assert payload["id"] == "skysat_demo_2025_02_01"
    assert payload["item_type"] == "SkySatScene"


def test_maxar_demo_outputs_json():
    result = run_cli("--provider", "maxar-demo")
    payload = json.loads(result.stdout)
    assert payload["id"] == "maxar_demo_2025_02_03"
    assert payload["collection"] == "maxar-demo"


def test_demo_downloads(tmp_path: Path):
    output_file = tmp_path / "skysat_demo.jpg"
    run_cli("--provider", "skysat-demo", "--download", str(output_file))
    assert output_file.exists()
    assert output_file.stat().st_size > 0
