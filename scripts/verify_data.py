#!/usr/bin/env python3
"""Spot-check generated JSON against known Orange Book / DMF facts."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "public" / "data"


def load_mol(slug: str) -> dict:
    path = DATA / "m" / f"{slug}.json"
    if not path.exists():
        raise SystemExit(f"Missing molecule file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def fail(msg: str) -> None:
    print(f"FAIL: {msg}")
    raise SystemExit(1)


def main() -> None:
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    index = json.loads((DATA / "search-index.json").read_text(encoding="utf-8"))
    if meta["unmatchedPatents"] != 0:
        fail(f"unmatched patents: {meta['unmatchedPatents']}")
    if meta["unmatchedExclusivities"] != 0:
        fail(f"unmatched exclusivities: {meta['unmatchedExclusivities']}")
    if meta["orangeBook"]["asOf"] != "Nov 2026":
        fail("Orange Book as-of date")
    if meta["dmf"]["asOf"] != "Q3 2026":
        fail("DMF as-of date")
    if len(index) < 2000:
        fail(f"too few ingredients: {len(index)}")

    apixaban = load_mol("apixaban")
    patents = {(p["displayNo"], p["expiry"]) for p in apixaban["patents"]}
    if ("6967208", "Nov 21, 2026") not in patents:
        fail("apixaban missing patent 6967208 Nov 21, 2026")
    if ("6967208*PED", "May 21, 2027") not in patents:
        fail("apixaban missing 6967208*PED May 21, 2027")
    ped_dates = [p["expiryIso"] for p in apixaban["patents"] if p["pediatric"] and p["expiryIso"]]
    if not ped_dates or apixaban["summary"]["latestPediatric"] != max(ped_dates):
        fail(f"apixaban latest PED {apixaban['summary']['latestPediatric']}")
    if apixaban["summary"]["latestPediatric"] < "2027-05-21":
        fail("apixaban latest PED should include 6967208*PED or a later extension")
    api_dmfs = [d for d in apixaban["dmfs"] if not d["nonApi"]]
    if len(api_dmfs) < 40:
        fail(f"apixaban API DMF count too low: {len(api_dmfs)}")
    if any(len(d["dmf"]) != 6 or not d["dmf"].isdigit() for d in apixaban["dmfs"]):
        fail("apixaban DMF numbers are not 6-digit")
    print(f"APIXABAN: {len(api_dmfs)} API DMFs, latest base {apixaban['summary']['latestBasePatent']}, PED {apixaban['summary']['latestPediatric']}")

    sita_phos = load_mol("sitagliptin-phosphate")
    sita_base = load_mol("sitagliptin")
    phos_subjects = " | ".join(d["subject"] for d in sita_phos["dmfs"] if not d["nonApi"])
    base_subjects = " | ".join(d["subject"] for d in sita_base["dmfs"] if not d["nonApi"])
    if "PHOSPHATE" not in phos_subjects:
        fail("sitagliptin phosphate DMFs missing phosphate subjects")
    if "SITAGLIPTIN PHOSPHATE" in base_subjects:
        fail("sitagliptin free-base page incorrectly includes phosphate DMFs")
    print(f"SITAGLIPTIN PHOSPHATE: {sita_phos['summary']['activeApiDmfCount']} API DMFs")
    print(f"SITAGLIPTIN: {sita_base['summary']['activeApiDmfCount']} API DMFs")

    rosu = load_mol("rosuvastatin-calcium")
    related = [d for d in rosu["dmfs"] if d["nonApi"]]
    api = [d for d in rosu["dmfs"] if not d["nonApi"]]
    if not any("INTERMEDIATE" in d["subject"].upper() for d in related):
        fail("rosuvastatin calcium intermediates were not flagged")
    if any("INTERMEDIATE" in d["subject"].upper() for d in api):
        fail("rosuvastatin calcium intermediate counted as API DMF")
    print(f"ROSUVASTATIN CALCIUM: {len(api)} API DMFs, {len(related)} related/non-API")

    empa = load_mol("empagliflozin")
    empa_related = [d for d in empa["dmfs"] if d["nonApi"]]
    empa_api = [d for d in empa["dmfs"] if not d["nonApi"]]
    if not any("INTERMEDIATE" in d["subject"].upper() for d in empa_related):
        fail("empagliflozin intermediates were not flagged")
    if any("INTERMEDIATE" in d["subject"].upper() for d in empa_api):
        fail("empagliflozin intermediate counted as API DMF")
    print(f"EMPAGLIFLOZIN: {len(empa_api)} API DMFs, {len(empa_related)} related/non-API")

    # Combination split: metformin+sitagliptin products should appear on sitagliptin phosphate
    combo = [p for p in sita_phos["products"] if "METFORMIN" in p["ingredient"]]
    if not combo:
        fail("combination products were not attached to sitagliptin phosphate")

    print("All verification checks passed.")


if __name__ == "__main__":
    main()
