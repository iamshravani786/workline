"""Run the supplied mock_tools.py HTTP server on port 9000."""
import runpy
from pathlib import Path

kit_tool = Path(__file__).resolve().parent.parent / "data" / "kit" / "ps2_mock_company" / "tools" / "mock_tools.py"
if __name__ == "__main__":
    print(f"Starting Meridian mock tools server on http://localhost:9000 using {kit_tool}")
    runpy.run_path(str(kit_tool), run_name="__main__")
