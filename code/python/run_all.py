"""Run the complete Python pipeline: baseline check -> projection -> ETAP summary -> scenarios -> figures -> manuscript numbers.

Usage:  python run_all.py          (about 2-4 minutes on a laptop)
Then build the Word file with:  cd ../../paper && node build_paper.js
"""
import subprocess, sys, pathlib
here = pathlib.Path(__file__).parent
for step in ["build_baseline.py", "build_data_dictionary.py", "narx_projection.py", "etap_summary.py", "etap_sc_summary.py", "scenarios_sensitivity.py", "indicative_adequacy.py", "make_figures.py", "paper_numbers.py"]:
    print(f"\n=== {step} ===", flush=True)
    r = subprocess.run([sys.executable, step], cwd=here)
    if r.returncode:
        sys.exit(f"{step} failed")
print("\nAll steps completed.")
