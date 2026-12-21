import { useEffect, useMemo, useRef, useState } from "react";
import { downloadCsv, moleculeCsv } from "./lib/csv";
import {
  formatIso,
  isExpired,
  maxIso,
  minIso,
  moleculeHref,
  parseRoute,
  shareUrl,
  titleCaseIngredient,
} from "./lib/format";
import type { Discover, DmfRow, Meta, Molecule, SearchRow, TabId } from "./types";

const DATA = "/data";

async function loadJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`Could not load ${path}`);
  return response.json() as Promise<T>;
}

function matchesQuery(row: SearchRow, query: string): boolean {
  const tokens = query
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, " ")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (!tokens.length) return false;
  return tokens.every((token) => row.q.includes(token) || row.name.includes(token));
}

function SourceBar({ meta }: { meta: Meta }) {
  return (
    <p className="source-bar">
      Data as of:{" "}
      <a href={meta.orangeBook.url} target="_blank" rel="noreferrer">
        FDA Orange Book {meta.orangeBook.asOf}
      </a>
      {" · "}
      <a href={meta.dmf.url} target="_blank" rel="noreferrer">
        FDA DMF List {meta.dmf.asOf}
      </a>
      . Name-based joins may be incomplete; verify against FDA directly.
    </p>
  );
}

function Footer({ molecule }: { molecule?: string }) {
  const mailtoHref = molecule
    ? `mailto:info@vikasith.com?subject=${encodeURIComponent(`Enquiry: ${titleCaseIngredient(molecule)}`)}`
    : "mailto:info@vikasith.com";
  return (
    <footer className="footer">
      <p>
        Built by Vikasith Lifesciences. Need custom synthesis or route scouting? Email{" "}
        <a href={mailtoHref}>info@vikasith.com</a>
      </p>
    </footer>
  );
}

function SearchBox({
  index,
  onOpen,
}: {
  index: SearchRow[];
  onOpen: (slug: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const boxRef = useRef<HTMLDivElement>(null);

  const results = useMemo(() => {
    if (query.trim().length < 1) return [];
    return index.filter((row) => matchesQuery(row, query)).slice(0, 12);
  }, [index, query]);

  useEffect(() => {
    setActive(0);
  }, [query]);

  useEffect(() => {
    function onDocClick(event: MouseEvent) {
      if (!boxRef.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  function choose(slug: string) {
    setOpen(false);
    setQuery("");
    onOpen(slug);
  }

  return (
    <div className="search" ref={boxRef}>
      <label className="sr-only" htmlFor="api-search">
        Search Orange Book active ingredients
      </label>
      <input
        id="api-search"
        type="search"
        autoComplete="off"
        spellCheck={false}
        placeholder="Search an active ingredient, e.g. apixaban or sitagliptin phosphate"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown") {
            event.preventDefault();
            setActive((value) => Math.min(value + 1, Math.max(results.length - 1, 0)));
          } else if (event.key === "ArrowUp") {
            event.preventDefault();
            setActive((value) => Math.max(value - 1, 0));
          } else if (event.key === "Enter" && results[active]) {
            event.preventDefault();
            choose(results[active].slug);
          } else if (event.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      {open && query.trim() && (
        <ul className="suggest" role="listbox">
          {results.length === 0 && <li className="suggest-empty">No matching Orange Book ingredient</li>}
          {results.map((row, i) => (
            <li key={row.slug}>
              <button
                type="button"
                className={i === active ? "active" : ""}
                onMouseEnter={() => setActive(i)}
                onClick={() => choose(row.slug)}
              >
                <span className="suggest-name">{row.name}</span>
                <span className="suggest-meta">
                  {row.dmf} active Type II API DMF{row.dmf === 1 ? "" : "s"}
                  {row.latestBase ? ` · latest base patent ${formatIso(row.latestBase)}` : ""}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Metric({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="metric">
      <div className="metric-label">{label}</div>
      <div className="metric-value">{value}</div>
      {hint ? <div className="metric-hint">{hint}</div> : null}
    </div>
  );
}

function HomePage({
  meta,
  index,
  discover,
  onOpen,
}: {
  meta: Meta;
  index: SearchRow[];
  discover: Discover;
  onOpen: (slug: string) => void;
}) {
  const bySlug = useMemo(() => new Map(index.map((row) => [row.slug, row])), [index]);
  const [tab, setTab] = useState<"expiring" | "low" | "popular">("popular");
  const [showAllLow, setShowAllLow] = useState(false);

  const popular = discover.popular.map((slug) => bySlug.get(slug)).filter(Boolean) as SearchRow[];
  const expiring = discover.expiring2026to2028.map((slug) => bySlug.get(slug)).filter(Boolean) as SearchRow[];
  const low = discover.lowDmfCompetition.map((slug) => bySlug.get(slug)).filter(Boolean) as SearchRow[];
  const lowVisible = showAllLow ? low : low.slice(0, 24);

  return (
    <>
      <section className="hero">
        <p className="eyebrow">Public FDA data · no account required</p>
        <h1>API Patent & DMF Lookup</h1>
        <p className="lede">
          Look up Orange Book patents and exclusivities together with active Type II Drug Master File holders for a
          single ingredient. Built from the FDA bulk files, joined by normalized name.
        </p>
        <SearchBox index={index} onOpen={onOpen} />
        <SourceBar meta={meta} />
      </section>

      <section className="discover">
        <div className="tabs" role="tablist" aria-label="Discovery lists">
          <button type="button" className={tab === "popular" ? "on" : ""} onClick={() => setTab("popular")}>
            Popular APIs
          </button>
          <button type="button" className={tab === "expiring" ? "on" : ""} onClick={() => setTab("expiring")}>
            Expiring 2026–2028
          </button>
          <button type="button" className={tab === "low" ? "on" : ""} onClick={() => setTab("low")}>
            Low DMF competition (1–3)
          </button>
        </div>

        {tab === "popular" && (
          <div className="card-grid">
            {popular.map((row) => (
              <a key={row.slug} className="card" href={moleculeHref(row.slug)} onClick={() => onOpen(row.slug)}>
                <h2>{titleCaseIngredient(row.name)}</h2>
                <p>{row.dmf} active Type II API DMFs</p>
                <p>Latest base patent: {formatIso(row.latestBase)}</p>
                <p>Latest exclusivity: {formatIso(row.latestExcl)}</p>
              </a>
            ))}
          </div>
        )}

        {tab === "expiring" && (
          <DiscoverTable
            rows={expiring}
            empty="No active ingredients have a latest base patent expiry in 2026–2028."
            onOpen={onOpen}
          />
        )}

        {tab === "low" && (
          <>
            <DiscoverTable
              rows={lowVisible}
              empty="No active ingredients currently match 1–3 active Type II API DMFs."
              onOpen={onOpen}
            />
            {low.length > 24 && (
              <button type="button" className="text-btn" onClick={() => setShowAllLow((value) => !value)}>
                {showAllLow ? "Show fewer" : `Show all ${low.length} ingredients`}
              </button>
            )}
          </>
        )}
      </section>
    </>
  );
}

function DiscoverTable({
  rows,
  empty,
  onOpen,
}: {
  rows: SearchRow[];
  empty: string;
  onOpen: (slug: string) => void;
}) {
  if (!rows.length) return <p className="empty">{empty}</p>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Ingredient</th>
            <th>Active API DMFs</th>
            <th>Latest base patent</th>
            <th>Latest exclusivity</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.slug}>
              <td>
                <a href={moleculeHref(row.slug)} onClick={() => onOpen(row.slug)}>
                  {row.name}
                </a>
              </td>
              <td>{row.dmf}</td>
              <td>{formatIso(row.latestBase)}</td>
              <td>{formatIso(row.latestExcl)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MoleculePage({
  meta,
  molecule,
}: {
  meta: Meta;
  molecule: Molecule;
}) {
  const [tab, setTab] = useState<TabId>("patents");
  const [showDiscontinued, setShowDiscontinued] = useState(false);
  const [hideDelisted, setHideDelisted] = useState(false);
  const [copied, setCopied] = useState(false);

  const visibleProducts = molecule.products.filter((row) => showDiscontinued || row.type !== "DISCN");
  const visibleKeys = new Set(visibleProducts.map((row) => `${row.applType}|${row.applNo}|${row.productNo}`));
  const visiblePatents = molecule.patents.filter((row) => {
    if (hideDelisted && row.delisted) return false;
    return visibleKeys.has(`${row.applType}|${row.applNo}|${row.productNo}`);
  });
  const visibleExcl = molecule.exclusivities.filter((row) =>
    visibleKeys.has(`${row.applType}|${row.applNo}|${row.productNo}`),
  );
  const apiDmfs = molecule.dmfs.filter((row) => !row.nonApi);
  const relatedDmfs = molecule.dmfs.filter((row) => row.nonApi);

  const basePatents = visiblePatents.filter((row) => !row.pediatric);
  const pedPatents = visiblePatents.filter((row) => row.pediatric);
  const listedBasePatents = basePatents.filter((row) => !row.delisted);
  const earliestBase = minIso(listedBasePatents.map((row) => row.expiryIso));
  const latestBase = maxIso(listedBasePatents.map((row) => row.expiryIso));
  const latestPed = maxIso(pedPatents.map((row) => row.expiryIso));
  const latestExcl = maxIso(visibleExcl.map((row) => row.expiryIso));

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(shareUrl(molecule.slug));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      window.prompt("Copy this link", shareUrl(molecule.slug));
    }
  }

  return (
    <article className="molecule">
      <p className="crumb">
        <a href="#/">All ingredients</a>
      </p>
      <div className="molecule-head">
        <div>
          <p className="eyebrow">Orange Book ingredient</p>
          <h1>{molecule.name}</h1>
          {molecule.aliases.length > 0 && <p className="aliases">Also searched as {molecule.aliases.join(", ")}</p>}
        </div>
        <div className="actions">
          <button
            type="button"
            onClick={() => downloadCsv(`${molecule.slug}-fda-lookup.csv`, moleculeCsv(molecule))}
          >
            Export CSV
          </button>
          <button type="button" className="secondary" onClick={copyLink}>
            {copied ? "Link copied" : "Copy link"}
          </button>
        </div>
      </div>

      {!showDiscontinued &&
        molecule.summary.activeProductCount > 0 &&
        !latestBase &&
        molecule.patents.some((row) => row.productType === "DISCN") && (
          <p className="note">
            Patent listings for this ingredient currently appear only on discontinued Orange Book products. Turn on
            “Include discontinued products” to review them.
          </p>
        )}

      <div className="metrics">
        <Metric
          label="Active Type II API DMF holders"
          value={String(molecule.summary.activeApiDmfHolders)}
          hint={`${molecule.summary.activeApiDmfCount} DMF filing${molecule.summary.activeApiDmfCount === 1 ? "" : "s"}`}
        />
        <Metric
          label="Earliest base patent expiry"
          value={formatIso(earliestBase)}
          hint={isExpired(earliestBase) ? "Listed date has passed" : undefined}
        />
        <Metric label="Latest base patent expiry" value={formatIso(latestBase)} />
        <Metric label="Latest *PED expiry" value={formatIso(latestPed)} />
        <Metric label="Latest exclusivity expiry" value={formatIso(latestExcl)} />
      </div>

      <div className="toolbar">
        <label>
          <input
            type="checkbox"
            checked={showDiscontinued}
            onChange={(event) => setShowDiscontinued(event.target.checked)}
          />
          Include discontinued products
        </label>
        <label>
          <input type="checkbox" checked={hideDelisted} onChange={(event) => setHideDelisted(event.target.checked)} />
          Hide delisted patents
        </label>
      </div>

      <div className="tabs" role="tablist">
        {(
          [
            ["patents", `Patents (${visiblePatents.length})`],
            ["exclusivities", `Exclusivities (${visibleExcl.length})`],
            ["dmfs", `Active Type II DMFs (${apiDmfs.length})`],
            ["products", `Orange Book products (${visibleProducts.length})`],
          ] as Array<[TabId, string]>
        ).map(([id, label]) => (
          <button key={id} type="button" className={tab === id ? "on" : ""} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </div>

      {tab === "patents" && (
        <section>
          <h2>Base patents</h2>
          <PatentTable rows={basePatents} empty="No base patents listed for the products currently shown." />
          <h2>Pediatric extensions (*PED)</h2>
          <PatentTable rows={pedPatents} empty="No pediatric patent extensions listed for the products currently shown." />
        </section>
      )}

      {tab === "exclusivities" && (
        <ExclusivityTable rows={visibleExcl} empty="No exclusivities listed for the products currently shown." />
      )}

      {tab === "dmfs" && (
        <section>
          <h2>Active Type II API DMF holders</h2>
          <DmfTable rows={apiDmfs} empty="No active Type II API DMF subjects matched this ingredient name." />
          <h2>Related Type II filings flagged as non-API</h2>
          <p className="note">
            Intermediates, pellets, tablets, culture media, peptide fragments, and similar Type II subjects are listed
            here and excluded from the API holder count.
          </p>
          <DmfTable rows={relatedDmfs} empty="No related non-API Type II filings matched this ingredient." related />
        </section>
      )}

      {tab === "products" && (
        <ProductTable rows={visibleProducts} empty="No Orange Book products match the current filters." />
      )}

      <SourceBar meta={meta} />
      <p className="note">{meta.joinNote}</p>
    </article>
  );
}

function PatentTable({ rows, empty }: { rows: Molecule["patents"]; empty: string }) {
  if (!rows.length) return <p className="empty">{empty}</p>;
  return (
    <div className="table-wrap">
      <p className="scroll-hint">Scroll sideways to see every column.</p>
      <table>
        <thead>
          <tr>
            <th>Patent</th>
            <th>Expiry</th>
            <th>Flags</th>
            <th>Use code</th>
            <th>Application</th>
            <th>Product</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={`${row.displayNo}-${row.applNo}-${row.productNo}-${row.useCode}-${i}`} className={row.delisted ? "flagged" : ""}>
              <td>
                {row.displayNo}
                {row.delisted ? <span className="badge">Delisted</span> : null}
                {isExpired(row.expiryIso) ? <span className="badge">Expired</span> : null}
              </td>
              <td>{row.expiry}</td>
              <td>
                {[row.drugSubstance ? "DS" : null, row.drugProduct ? "DP" : null].filter(Boolean).join(" · ") || "—"}
              </td>
              <td>{row.useCode || "—"}</td>
              <td>
                {row.applType}
                {row.applNo}-{row.productNo}
              </td>
              <td>
                {row.tradeName}
                {row.combination ? <span className="muted"> · combination</span> : null}
              </td>
              <td>{row.productType}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ExclusivityTable({ rows, empty }: { rows: Molecule["exclusivities"]; empty: string }) {
  if (!rows.length) return <p className="empty">{empty}</p>;
  return (
    <div className="table-wrap">
      <p className="scroll-hint">Scroll sideways to see every column.</p>
      <table>
        <thead>
          <tr>
            <th>Code</th>
            <th>Meaning</th>
            <th>Expiry</th>
            <th>Application</th>
            <th>Product</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={`${row.code}-${row.applNo}-${row.productNo}-${i}`}>
              <td>{row.code}</td>
              <td>{row.label}</td>
              <td>{row.expiry}</td>
              <td>
                {row.applType}
                {row.applNo}-{row.productNo}
              </td>
              <td>{row.tradeName}</td>
              <td>{row.productType}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DmfTable({ rows, empty, related }: { rows: DmfRow[]; empty: string; related?: boolean }) {
  if (!rows.length) return <p className="empty">{empty}</p>;
  return (
    <div className="table-wrap">
      <p className="scroll-hint">Scroll sideways to see every column.</p>
      <table>
        <thead>
          <tr>
            <th>DMF</th>
            <th>Holder</th>
            <th>Subject</th>
            <th>Submitted</th>
            {related ? <th>Flag</th> : null}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.dmf} className={related ? "flagged" : ""}>
              <td>{row.dmf}</td>
              <td>{row.holder}</td>
              <td>{row.subject}</td>
              <td>{row.submitDate}</td>
              {related ? <td>{row.nonApiReason || "Non-API"}</td> : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ProductTable({ rows, empty }: { rows: Molecule["products"]; empty: string }) {
  if (!rows.length) return <p className="empty">{empty}</p>;
  return (
    <div className="table-wrap">
      <p className="scroll-hint">Scroll sideways to see every column.</p>
      <table>
        <thead>
          <tr>
            <th>Trade name</th>
            <th>Ingredient</th>
            <th>Strength</th>
            <th>Dosage form; route</th>
            <th>Applicant</th>
            <th>Application</th>
            <th>TE</th>
            <th>Approval</th>
            <th>Type</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.applType}-${row.applNo}-${row.productNo}`} className={row.type === "DISCN" ? "flagged" : ""}>
              <td>{row.tradeName}</td>
              <td>{row.ingredient}</td>
              <td>{row.strength}</td>
              <td>{row.dfRoute}</td>
              <td>{row.applicantFull || row.applicant}</td>
              <td>
                {row.applType}
                {row.applNo}-{row.productNo}
              </td>
              <td>{row.teCode || "—"}</td>
              <td>{row.approvalDate}</td>
              <td>{row.type}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [index, setIndex] = useState<SearchRow[] | null>(null);
  const [discover, setDiscover] = useState<Discover | null>(null);
  const [slug, setSlug] = useState<string | null>(() => parseRoute());
  const [molecule, setMolecule] = useState<Molecule | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadingMolecule, setLoadingMolecule] = useState(false);

  useEffect(() => {
    Promise.all([
      loadJson<Meta>(`${DATA}/meta.json`),
      loadJson<SearchRow[]>(`${DATA}/search-index.json`),
      loadJson<Discover>(`${DATA}/discover.json`),
    ])
      .then(([nextMeta, nextIndex, nextDiscover]) => {
        setMeta(nextMeta);
        setIndex(nextIndex);
        setDiscover(nextDiscover);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    const onHash = () => setSlug(parseRoute());
    window.addEventListener("hashchange", onHash);
    window.addEventListener("popstate", onHash);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("popstate", onHash);
    };
  }, []);

  useEffect(() => {
    if (!slug) {
      setMolecule(null);
      setLoadingMolecule(false);
      document.title = "API Patent & DMF Lookup";
      return;
    }
    let cancelled = false;
    setLoadingMolecule(true);
    loadJson<Molecule>(`${DATA}/m/${encodeURIComponent(slug)}.json`)
      .then((data) => {
        if (cancelled) return;
        setMolecule(data);
        setError(null);
        document.title = `${data.name} · API Patent & DMF Lookup`;
      })
      .catch(() => {
        if (cancelled) return;
        setMolecule(null);
        setError(`No Orange Book ingredient found for “${slug}”.`);
      })
      .finally(() => {
        if (!cancelled) setLoadingMolecule(false);
      });
    return () => {
      cancelled = true;
    };
  }, [slug]);

  function openSlug(next: string) {
    window.location.hash = `/m/${encodeURIComponent(next)}`;
    setSlug(next);
  }

  return (
    <div className="page">
      <header className="top">
        <a className="brand" href="#/" onClick={() => setSlug(null)}>
          API Patent & DMF Lookup
        </a>
        {meta && (
          <span className="top-meta">
            Orange Book {meta.orangeBook.asOf} · DMF {meta.dmf.asOf}
          </span>
        )}
      </header>

      <main>
        {error && !molecule && <p className="banner">{error}</p>}
        {!meta || !index || !discover ? (
          <p className="empty">Loading FDA datasets…</p>
        ) : slug ? (
          loadingMolecule || !molecule ? (
            <p className="empty">Loading molecule…</p>
          ) : (
            <MoleculePage meta={meta} molecule={molecule} />
          )
        ) : (
          <HomePage meta={meta} index={index} discover={discover} onOpen={openSlug} />
        )}
      </main>

      <Footer molecule={molecule?.name} />
    </div>
  );
}
