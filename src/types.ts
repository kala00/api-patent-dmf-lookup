export type Meta = {
  title: string;
  orangeBook: {
    label: string;
    asOf: string;
    file: string;
    url: string;
    searchUrl: string;
    products: number;
    patents: number;
    exclusivities: number;
  };
  dmf: {
    label: string;
    asOf: string;
    through: string;
    url: string;
    rows: number;
    activeTypeII: number;
  };
  ingredientCount: number;
  joinNote: string;
};

export type SearchRow = {
  slug: string;
  name: string;
  q: string;
  dmf: number;
  holders: number;
  latestBase: string | null;
  earliestBase: string | null;
  latestPed: string | null;
  latestExcl: string | null;
  activeProducts: number;
  discProducts: number;
};

export type Discover = {
  expiring2026to2028: string[];
  lowDmfCompetition: string[];
  popular: string[];
};

export type PatentRow = {
  patentNo: string;
  displayNo: string;
  pediatric: boolean;
  expiry: string;
  expiryIso: string | null;
  drugSubstance: boolean;
  drugProduct: boolean;
  useCode: string;
  delisted: boolean;
  submissionDate: string;
  applType: string;
  applNo: string;
  productNo: string;
  tradeName: string;
  productType: string;
  combination: boolean;
};

export type ExclusivityRow = {
  code: string;
  label: string;
  expiry: string;
  expiryIso: string | null;
  applType: string;
  applNo: string;
  productNo: string;
  tradeName: string;
  productType: string;
  combination: boolean;
};

export type DmfRow = {
  dmf: string;
  holder: string;
  subject: string;
  submitDate: string;
  status: string;
  type: string;
  nonApi: boolean;
  nonApiReason: string | null;
};

export type ProductRow = {
  ingredient: string;
  dfRoute: string;
  tradeName: string;
  applicant: string;
  applicantFull: string;
  strength: string;
  applType: string;
  applNo: string;
  productNo: string;
  teCode: string;
  approvalDate: string;
  rld: string;
  rs: string;
  type: string;
  combination: boolean;
};

export type Molecule = {
  slug: string;
  name: string;
  aliases: string[];
  summary: {
    activeApiDmfCount: number;
    activeApiDmfHolders: number;
    relatedNonApiDmfCount: number;
    earliestBasePatent: string | null;
    latestBasePatent: string | null;
    latestPediatric: string | null;
    latestExclusivity: string | null;
    activeProductCount: number;
    discontinuedProductCount: number;
    patentCount: number;
    exclusivityCount: number;
  };
  patents: PatentRow[];
  exclusivities: ExclusivityRow[];
  dmfs: DmfRow[];
  products: ProductRow[];
};

export type TabId = "patents" | "exclusivities" | "dmfs" | "products";
