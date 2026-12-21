import type { Molecule } from "../types";

function csvEscape(value: string | number | boolean | null | undefined): string {
  const text = value == null ? "" : String(value);
  if (/[",\n]/.test(text)) return `"${text.replace(/"/g, '""')}"`;
  return text;
}

function row(values: Array<string | number | boolean | null | undefined>): string {
  return values.map(csvEscape).join(",");
}

export function moleculeCsv(molecule: Molecule): string {
  const lines: string[] = [];
  lines.push(row(["record_type", "molecule", "field_1", "field_2", "field_3", "field_4", "field_5", "field_6", "field_7", "field_8", "field_9", "field_10"]));

  for (const patent of molecule.patents) {
    lines.push(
      row([
        "patent",
        molecule.name,
        patent.displayNo,
        patent.expiry,
        patent.pediatric ? "PED" : "base",
        patent.delisted ? "delisted" : "listed",
        patent.drugSubstance ? "DS" : "",
        patent.drugProduct ? "DP" : "",
        patent.useCode,
        `${patent.applType}${patent.applNo}-${patent.productNo}`,
        patent.tradeName,
        patent.productType,
      ]),
    );
  }

  for (const excl of molecule.exclusivities) {
    lines.push(
      row([
        "exclusivity",
        molecule.name,
        excl.code,
        excl.label,
        excl.expiry,
        `${excl.applType}${excl.applNo}-${excl.productNo}`,
        excl.tradeName,
        excl.productType,
        "",
        "",
        "",
        "",
      ]),
    );
  }

  for (const dmf of molecule.dmfs) {
    lines.push(
      row([
        dmf.nonApi ? "dmf_related_non_api" : "dmf_type_ii_api",
        molecule.name,
        dmf.dmf,
        dmf.holder,
        dmf.subject,
        dmf.submitDate,
        dmf.status,
        dmf.type,
        dmf.nonApiReason ?? "",
        "",
        "",
        "",
      ]),
    );
  }

  for (const product of molecule.products) {
    lines.push(
      row([
        "product",
        molecule.name,
        product.tradeName,
        product.ingredient,
        product.strength,
        product.dfRoute,
        product.applicantFull || product.applicant,
        `${product.applType}${product.applNo}-${product.productNo}`,
        product.teCode,
        product.approvalDate,
        product.type,
        product.rld,
      ]),
    );
  }

  return lines.join("\n") + "\n";
}

export function downloadCsv(filename: string, csv: string): void {
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
