#!/usr/bin/env python3
"""Build compact static JSON from FDA Orange Book and DMF source files.

Reads:
  data/source/ob.zip   (products.txt, patent.txt, exclusivity.txt)
  data/source/dmf.csv

Writes:
  public/data/meta.json
  public/data/search-index.json
  public/data/discover.json
  public/data/m/<slug>.json
"""

from __future__ import annotations

import csv
import json
import re
import shutil
import sys
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from normalize import (  # noqa: E402
    classify_non_api,
    names_match_tokens,
    normalize_display,
    parent_tokens,
    search_blob,
    slugify,
    tokenize,
)

SOURCE_DIR = ROOT / "data" / "source"
OUT_DIR = ROOT / "public" / "data"
MOL_DIR = OUT_DIR / "m"

OB_ZIP = SOURCE_DIR / "ob.zip"
DMF_CSV = SOURCE_DIR / "dmf.csv"

DATE_FMT = "%b %d, %Y"
ISO = "%Y-%m-%d"

POPULAR = [
    "APIXABAN",
    "SITAGLIPTIN PHOSPHATE",
    "SEMAGLUTIDE",
    "ROSUVASTATIN CALCIUM",
    "EMPAGLIFLOZIN",
]

EXCLUSIVITY_LABELS = {
    "NCE": "New chemical entity",
    "NCE*": "New chemical entity",
    "NP": "New product",
    "NPP": "New patient population",
    "NS": "New strength",
    "PED": "Pediatric exclusivity",
    "ODE": "Orphan drug exclusivity",
    "ODE*": "Orphan drug exclusivity",
    "PC": "Patent challenge",
    "GAIN": "GAIN antibiotic exclusivity",
    "CGT": "Competitive generic therapy",
    "NDF": "New dosage form",
    "RTO": "Prescription to OTC switch",
    "W": "Waiver",
    "I": "New indication",
    "M": "Miscellaneous exclusivity",
    "D": "Other exclusivity",
}


def parse_ob_date(text: str) -> str | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, DATE_FMT).strftime(ISO)
    except ValueError:
        return None


def read_tilde_zip(zf: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    raw = zf.read(name).decode("latin-1")
    lines = raw.splitlines()
    header = lines[0].split("~")
    rows = []
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = line.split("~")
        if len(parts) < len(header):
            parts = parts + [""] * (len(header) - len(parts))
        rows.append({header[i]: parts[i].strip() for i in range(len(header))})
    return rows


def product_key(row: dict[str, str]) -> tuple[str, str, str]:
    return (row["Appl_Type"], row["Appl_No"].zfill(6), row["Product_No"].zfill(3))


def split_ingredients(ingredient: str) -> list[str]:
    return [normalize_display(part) for part in ingredient.split(";") if part.strip()]


def exclusivity_label(code: str) -> str:
    code = (code or "").strip()
    if code in EXCLUSIVITY_LABELS:
        return EXCLUSIVITY_LABELS[code]
    prefix = code.split("-")[0].rstrip("*")
    if prefix in EXCLUSIVITY_LABELS:
        return EXCLUSIVITY_LABELS[prefix]
    if code.startswith("I-"):
        return "New indication"
    if code.startswith("M-"):
        return "Miscellaneous exclusivity"
    if code.startswith("D-"):
        return "Other exclusivity"
    return code


def unique_preserve(items: list[dict], key_fn) -> list[dict]:
    seen = set()
    out = []
    for item in items:
        key = key_fn(item)
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def max_date(values: list[str | None]) -> str | None:
    dates = [v for v in values if v]
    return max(dates) if dates else None


def min_date(values: list[str | None]) -> str | None:
    dates = [v for v in values if v]
    return min(dates) if dates else None


def load_dmfs() -> list[dict]:
    rows = []
    with DMF_CSV.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for raw in reader:
            dmf_raw = (raw.get("DMF") or "").strip()
            if not dmf_raw:
                continue
            try:
                dmf_no = f"{int(dmf_raw):06d}"
            except ValueError:
                dmf_no = dmf_raw.zfill(6)
            subject = (raw.get("SUBJECT") or "").strip()
            rows.append(
                {
                    "dmf": dmf_no,
                    "status": (raw.get("STATUS") or "").strip().upper(),
                    "type": (raw.get("TYPE") or "").strip().upper(),
                    "submitDate": (raw.get("SUBMIT_DATE") or "").strip(),
                    "holder": (raw.get("HOLDER") or "").strip(),
                    "subject": subject,
                    "tokens": tokenize(subject),
                    "nonApiReason": classify_non_api(subject),
                }
            )
    return rows


def index_dmfs(active_type_ii: list[dict]) -> dict[str, list[dict]]:
    by_token: dict[str, list[dict]] = defaultdict(list)
    for dmf in active_type_ii:
        keys = set(dmf["tokens"][:1])
        keys.update(dmf["tokens"])
        for tok in keys:
            by_token[tok].append(dmf)
    return by_token


def match_dmfs_for_ingredient(
    ingredient: str,
    dmf_index: dict[str, list[dict]],
    allow_parent_non_api: bool = True,
) -> list[dict]:
    ing_tokens = tokenize(ingredient)
    if not ing_tokens:
        return []
    candidates: dict[str, dict] = {}
    lookup_tokens = {ing_tokens[0], *parent_tokens(ing_tokens)[:1]}
    for tok in lookup_tokens:
        for dmf in dmf_index.get(tok, []):
            candidates[dmf["dmf"]] = dmf

    matched = []
    for dmf in candidates.values():
        ok, kind = names_match_tokens(
            ing_tokens,
            dmf["tokens"],
            dmf["subject"],
            dmf["nonApiReason"],
            allow_parent_non_api=allow_parent_non_api,
        )
        if not ok:
            continue
        reason = dmf["nonApiReason"] or (
            classify_non_api(dmf["subject"], ing_tokens) if kind == "non_api" else None
        )
        matched.append(
            {
                "dmf": dmf["dmf"],
                "holder": dmf["holder"],
                "subject": dmf["subject"],
                "submitDate": dmf["submitDate"],
                "status": dmf["status"],
                "type": dmf["type"],
                "nonApi": kind == "non_api" or bool(reason),
                "nonApiReason": reason if (kind == "non_api" or reason) else None,
            }
        )
    matched.sort(key=lambda r: (r["nonApi"], r["holder"], r["dmf"]))
    return matched


def build() -> None:
    if not OB_ZIP.exists() or not DMF_CSV.exists():
        raise SystemExit(f"Missing source files in {SOURCE_DIR}")

    with zipfile.ZipFile(OB_ZIP) as zf:
        products = read_tilde_zip(zf, "products.txt")
        patents = read_tilde_zip(zf, "patent.txt")
        exclusivities = read_tilde_zip(zf, "exclusivity.txt")

    products_by_key = {product_key(p): p for p in products}
    patents_by_key: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    excl_by_key: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    unmatched_patents = 0
    unmatched_excl = 0
    for row in patents:
        key = product_key(row)
        if key not in products_by_key:
            unmatched_patents += 1
            continue
        patents_by_key[key].append(row)
    for row in exclusivities:
        key = product_key(row)
        if key not in products_by_key:
            unmatched_excl += 1
            continue
        excl_by_key[key].append(row)

    # Map each split ingredient to the product rows that contain it.
    ingredient_products: dict[str, list[dict]] = defaultdict(list)
    for product in products:
        for ingredient in split_ingredients(product["Ingredient"]):
            ingredient_products[ingredient].append(product)

    dmfs = load_dmfs()
    active_type_ii = [d for d in dmfs if d["type"] == "II" and d["status"] == "A"]
    dmf_index = index_dmfs(active_type_ii)

    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    MOL_DIR.mkdir(parents=True)

    search_index = []
    discover_expiring = []
    discover_low_dmf = []
    slug_by_name: dict[str, str] = {}
    used_slugs: dict[str, str] = {}
    ingredient_names = set(ingredient_products)
    free_base_names = {
        name
        for name in ingredient_names
        if parent_tokens(tokenize(name)) == tokenize(name)
    }

    for ingredient in sorted(ingredient_products):
        base_slug = slugify(ingredient)
        slug = base_slug
        n = 2
        while slug in used_slugs:
            slug = f"{base_slug}-{n}"
            n += 1
        used_slugs[slug] = ingredient
        slug_by_name[ingredient] = slug

        prod_rows = ingredient_products[ingredient]
        product_payload = []
        patent_payload = []
        excl_payload = []
        seen_patent = set()
        seen_excl = set()

        for product in prod_rows:
            key = product_key(product)
            product_payload.append(
                {
                    "ingredient": product["Ingredient"],
                    "dfRoute": product["DF;Route"],
                    "tradeName": product["Trade_Name"],
                    "applicant": product["Applicant"],
                    "applicantFull": product["Applicant_Full_Name"],
                    "strength": product["Strength"],
                    "applType": product["Appl_Type"],
                    "applNo": product["Appl_No"].zfill(6),
                    "productNo": product["Product_No"].zfill(3),
                    "teCode": product["TE_Code"],
                    "approvalDate": product["Approval_Date"],
                    "rld": product["RLD"],
                    "rs": product["RS"],
                    "type": product["Type"],
                    "combination": ";" in product["Ingredient"],
                }
            )
            for patent in patents_by_key.get(key, []):
                patent_no = patent["Patent_No"]
                is_ped = patent_no.endswith("*PED")
                rec = {
                    "patentNo": patent_no.replace("*PED", ""),
                    "displayNo": patent_no,
                    "pediatric": is_ped,
                    "expiry": patent["Patent_Expire_Date_Text"],
                    "expiryIso": parse_ob_date(patent["Patent_Expire_Date_Text"]),
                    "drugSubstance": patent["Drug_Substance_Flag"] == "Y",
                    "drugProduct": patent["Drug_Product_Flag"] == "Y",
                    "useCode": patent["Patent_Use_Code"],
                    "delisted": patent["Delist_Flag"] == "Y",
                    "submissionDate": patent["Submission_Date"],
                    "applType": patent["Appl_Type"],
                    "applNo": patent["Appl_No"].zfill(6),
                    "productNo": patent["Product_No"].zfill(3),
                    "tradeName": product["Trade_Name"],
                    "productType": product["Type"],
                    "combination": ";" in product["Ingredient"],
                }
                dedupe = (
                    rec["displayNo"],
                    rec["expiry"],
                    rec["applType"],
                    rec["applNo"],
                    rec["productNo"],
                    rec["useCode"],
                    rec["delisted"],
                )
                if dedupe not in seen_patent:
                    seen_patent.add(dedupe)
                    patent_payload.append(rec)
            for excl in excl_by_key.get(key, []):
                rec = {
                    "code": excl["Exclusivity_Code"],
                    "label": exclusivity_label(excl["Exclusivity_Code"]),
                    "expiry": excl["Exclusivity_Date"],
                    "expiryIso": parse_ob_date(excl["Exclusivity_Date"]),
                    "applType": excl["Appl_Type"],
                    "applNo": excl["Appl_No"].zfill(6),
                    "productNo": excl["Product_No"].zfill(3),
                    "tradeName": product["Trade_Name"],
                    "productType": product["Type"],
                    "combination": ";" in product["Ingredient"],
                }
                dedupe = (
                    rec["code"],
                    rec["expiry"],
                    rec["applType"],
                    rec["applNo"],
                    rec["productNo"],
                )
                if dedupe not in seen_excl:
                    seen_excl.add(dedupe)
                    excl_payload.append(rec)

        product_payload.sort(key=lambda r: (r["type"] == "DISCN", r["tradeName"], r["applNo"], r["productNo"]))
        patent_payload.sort(key=lambda r: (r["pediatric"], r["delisted"], r["expiryIso"] or "", r["displayNo"]))
        excl_payload.sort(key=lambda r: (r["expiryIso"] or "", r["code"]))

        parent_name = " ".join(parent_tokens(tokenize(ingredient)))
        allow_parent = ingredient in free_base_names or parent_name not in ingredient_names
        dmf_payload = match_dmfs_for_ingredient(
            ingredient, dmf_index, allow_parent_non_api=allow_parent
        )
        api_dmfs = [d for d in dmf_payload if not d["nonApi"]]
        related_dmfs = [d for d in dmf_payload if d["nonApi"]]
        holders = sorted({d["holder"] for d in api_dmfs})

        active_products = [p for p in product_payload if p["type"] in {"RX", "OTC"}]
        active_keys = {(p["applType"], p["applNo"], p["productNo"]) for p in active_products}

        def on_active(row: dict) -> bool:
            return (row["applType"], row["applNo"], row["productNo"]) in active_keys

        active_base_patents = [
            p for p in patent_payload if (not p["pediatric"]) and (not p["delisted"]) and on_active(p)
        ]
        active_ped_patents = [p for p in patent_payload if p["pediatric"] and on_active(p)]
        active_excl = [e for e in excl_payload if on_active(e)]

        # If every product is discontinued, fall back to all rows so the page
        # still shows historical patent dates.
        if not active_products:
            active_base_patents = [p for p in patent_payload if (not p["pediatric"]) and (not p["delisted"])]
            active_ped_patents = [p for p in patent_payload if p["pediatric"]]
            active_excl = list(excl_payload)

        aliases = []
        if "HYDROCHLORIDE" in ingredient:
            aliases.append(ingredient.replace("HYDROCHLORIDE", "HCL"))
        if "SULFATE" in ingredient:
            aliases.append(ingredient.replace("SULFATE", "SULPHATE"))

        summary = {
            "activeApiDmfCount": len(api_dmfs),
            "activeApiDmfHolders": len(holders),
            "relatedNonApiDmfCount": len(related_dmfs),
            "earliestBasePatent": min_date([p["expiryIso"] for p in active_base_patents]),
            "latestBasePatent": max_date([p["expiryIso"] for p in active_base_patents]),
            "latestPediatric": max_date([p["expiryIso"] for p in active_ped_patents]),
            "latestExclusivity": max_date([e["expiryIso"] for e in active_excl]),
            "activeProductCount": len(active_products),
            "discontinuedProductCount": sum(1 for p in product_payload if p["type"] == "DISCN"),
            "patentCount": len({p["displayNo"] for p in patent_payload}),
            "exclusivityCount": len({(e["code"], e["expiry"]) for e in excl_payload}),
        }

        molecule = {
            "slug": slug,
            "name": ingredient,
            "aliases": aliases,
            "summary": summary,
            "patents": patent_payload,
            "exclusivities": excl_payload,
            "dmfs": dmf_payload,
            "products": product_payload,
        }
        (MOL_DIR / f"{slug}.json").write_text(json.dumps(molecule, separators=(",", ":")), encoding="utf-8")

        index_row = {
            "slug": slug,
            "name": ingredient,
            "q": search_blob(ingredient, aliases),
            "dmf": summary["activeApiDmfCount"],
            "holders": summary["activeApiDmfHolders"],
            "latestBase": summary["latestBasePatent"],
            "earliestBase": summary["earliestBasePatent"],
            "latestPed": summary["latestPediatric"],
            "latestExcl": summary["latestExclusivity"],
            "activeProducts": summary["activeProductCount"],
            "discProducts": summary["discontinuedProductCount"],
        }
        search_index.append(index_row)

        latest = summary["latestBasePatent"]
        if latest and summary["activeProductCount"] > 0 and "2026-01-01" <= latest <= "2028-12-31":
            discover_expiring.append(slug)
        if 1 <= summary["activeApiDmfCount"] <= 3 and summary["activeProductCount"] > 0:
            discover_low_dmf.append(slug)

    search_index.sort(key=lambda r: r["name"])
    discover_expiring.sort(
        key=lambda slug: next(r["latestBase"] or "9999" for r in search_index if r["slug"] == slug)
    )
    discover_low_dmf.sort(
        key=lambda slug: (
            next(r["dmf"] for r in search_index if r["slug"] == slug),
            next(r["name"] for r in search_index if r["slug"] == slug),
        )
    )

    popular = []
    for name in POPULAR:
        slug = slug_by_name.get(name)
        if slug:
            popular.append(slug)

    meta = {
        "title": "API Patent & DMF Lookup",
        "orangeBook": {
            "label": "FDA Orange Book",
            "asOf": "Nov 2026",
            "file": "EOBZIP_2026_11.zip",
            "url": "https://www.fda.gov/drugs/drug-approvals-and-databases/orange-book-data-files",
            "searchUrl": "https://www.accessdata.fda.gov/scripts/cder/ob/index.cfm",
            "products": len(products),
            "patents": len(patents),
            "exclusivities": len(exclusivities),
        },
        "dmf": {
            "label": "FDA Drug Master Files",
            "asOf": "Q3 2026",
            "through": "044931",
            "url": "https://www.fda.gov/drugs/drug-master-files-dmfs/list-drug-master-files-dmfs",
            "rows": len(dmfs),
            "activeTypeII": len(active_type_ii),
        },
        "ingredientCount": len(search_index),
        "unmatchedPatents": unmatched_patents,
        "unmatchedExclusivities": unmatched_excl,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "joinNote": (
            "Orange Book and DMF records are joined by normalized ingredient name. "
            "Neither source publishes CAS numbers, so matches may be incomplete or "
            "include closely related salt, hydrate, or intermediate names. Verify "
            "against FDA directly before making sourcing or legal decisions."
        ),
    }

    (OUT_DIR / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (OUT_DIR / "search-index.json").write_text(json.dumps(search_index, separators=(",", ":")), encoding="utf-8")
    (OUT_DIR / "discover.json").write_text(
        json.dumps(
            {
                "expiring2026to2028": discover_expiring,
                "lowDmfCompetition": discover_low_dmf,
                "popular": popular,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"Wrote {len(search_index)} molecules to {OUT_DIR}")
    print(f"Unmatched patents: {unmatched_patents}; unmatched exclusivities: {unmatched_excl}")
    print(f"Active Type II DMFs: {len(active_type_ii)}")
    print(f"Expiring 2026-2028: {len(discover_expiring)}; low DMF: {len(discover_low_dmf)}")


if __name__ == "__main__":
    build()
