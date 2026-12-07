"""Build the public release zip: everything except the restricted ETAP reports and the internal working notes."""
import zipfile, pathlib
root = pathlib.Path(__file__).resolve().parents[2]
EXCL_DIR = {root / "data" / "etap_reports"}
EXCL_NAMES = {"اقرأني_أولاً.md", "ETAP_NEEDS.md", "THESIS_VS_PAPER_CHANGES.md", "REVIEWER_QA.md", "DECLARATIONS_DRAFT.md", "REFERENCES_CHECK.csv", "UTILITY_LETTER_TEMPLATE.md", "__pycache__"}
out = root.parent / "RNS_Public_Release.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for p in sorted(root.rglob("*")):
        if p.is_dir() or any(d in p.parents for d in EXCL_DIR) or p.name in EXCL_NAMES or "__pycache__" in p.parts:
            continue
        z.write(p, "RNS_Public_Release/" + str(p.relative_to(root)))
    z.writestr("RNS_Public_Release/data/etap_reports/README_RESTRICTED.txt",
               "The ETAP network model and the raw ETAP reports (load flow, short-circuit) contain transmission-utility network data and are not released.\n"
               "Summary results used in the paper are in data/outputs_python/ (etap_kpis_by_year.csv, short_circuit_by_bus.csv, breaker_duty_by_stage.csv, supply_loss_cases_2055.csv).\n"
               "The raw reports are available on reasonable request and with the utility's permission.\n")
print(out)
