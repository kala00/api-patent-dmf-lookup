# API Patent & DMF Lookup

Free static lookup of FDA Orange Book patents and exclusivities together with active Type II Drug Master File (DMF) holders for a single ingredient.

The site is a static frontend. `dist/` can be hosted on AWS S3 + CloudFront, Amplify, Nginx, or any static file host. No backend or database is required.

## Data sources

| Source | Snapshot in this repo | Cadence | File |
|---|---|---|---|
| FDA Orange Book bulk data | November 2026 (`EOBZIP_2026_11.zip`) | Monthly | `data/source/ob.zip` |
| FDA Drug Master File list | Q3 2026, through DMF 044931 | Quarterly | `data/source/dmf.csv` |

FDA Orange Book: https://www.fda.gov/drugs/drug-approvals-and-databases/orange-book-data-files  
FDA DMF list: https://www.fda.gov/drugs/drug-master-files-dmfs/list-drug-master-files-dmfs

Both sources are U.S. government public-domain data. This tool is not affiliated with or endorsed by FDA. Orange Book and DMF records have no CAS numbers, so joins are by normalized ingredient name and may be incomplete. Verify against FDA directly.

## Local development

Requirements: Node.js 20+ and Python 3.10+.

```bash
npm install
npm run data    # parse source files into public/data
npm run dev     # http://localhost:4173
```

Production build:

```bash
npm run build   # regenerates JSON, typechecks, writes dist/
npm run preview
```

Molecule pages use hash URLs such as `#/m/apixaban`, which work on static hosting without rewrite rules. Query URLs such as `?m=apixaban` also open a molecule.

## Refresh the FDA files

1. Download the latest Orange Book ZIP from the FDA Orange Book data files page and replace `data/source/ob.zip`. The archive must contain `products.txt`, `patent.txt`, and `exclusivity.txt`.
2. Download the latest DMF Excel from the FDA DMF list page. Export the data sheet to CSV with columns `DMF,STATUS,TYPE,SUBMIT_DATE,HOLDER,SUBJECT` and replace `data/source/dmf.csv`. Zero-padding of DMF numbers is applied at build time.
3. Update the “as of” labels in `scripts/build_data.py` (`orangeBook.asOf`, `dmf.asOf`, `dmf.through`) if the snapshot dates changed.
4. Rebuild:

```bash
npm run build
```

The build script joins `products.txt`, `patent.txt`, and `exclusivity.txt` on `Appl_Type + Appl_No + Product_No`, splits combination ingredients on `;`, normalizes DMF subjects, flags non-API Type II filings, and writes:

- `public/data/search-index.json` — autocomplete index
- `public/data/discover.json` — homepage lists
- `public/data/m/<slug>.json` — one file per ingredient, loaded on demand

## Deploy `dist/` to Cloudflare Pages

The Vite base path is `/`. Molecule pages use hash URLs (`/#/m/apixaban`) and also accept `/?m=apixaban`. The browser does not request those fragments from the host, so a direct molecule link loads `/` and does not 404. No `public/_redirects` SPA fallback is required for this routing.

In Cloudflare Pages, set the production branch build command to `npm run build` and the output directory to `dist`. For a manual upload, upload the contents of `dist/` (with `index.html` at the site root).

## Deploy `dist/` to AWS S3 + CloudFront

```bash
npm run build
aws s3 sync dist/ s3://YOUR_BUCKET_NAME --delete
aws cloudfront create-invalidation --distribution-id YOUR_DISTRIBUTION_ID --paths "/*"
```

Suggested bucket / distribution settings:

- Enable static website hosting or use CloudFront with an S3 origin.
- Default root object: `index.html`.
- Because routing uses the URL hash, CloudFront does not need a custom 404 rewrite for molecule pages.
- Cache `index.html` briefly; hashed JS/CSS assets and `data/m/*` can use a longer TTL. After a monthly data refresh, invalidate `/*` or at least `/index.html` and `/data/*`.

Amplify: set the build command to `npm run build` and the output directory to `dist`.

Nginx: serve `dist/` as the document root. Hash routing works with a plain `try_files $uri $uri/ /index.html;` fallback if you later switch to path URLs.
