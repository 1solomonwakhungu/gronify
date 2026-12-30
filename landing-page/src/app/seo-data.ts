import { benchmarkFaqAnswer, benchmarkView } from "./benchmark-data";
import {
  cliVersion,
  harloUrl,
  homeUpdatedIsoDate,
  homebrewTapUrl,
  lastReleaseIsoDate,
  nodeRequirement,
  npmPackageUrl,
  repositoryUrl,
  siteUrl,
  skillsUrl,
} from "./site-config";

export {
  cliVersion,
  harloUrl,
  homeUpdatedIsoDate,
  lastReleaseIsoDate,
  npmPackageUrl,
  repositoryUrl,
  siteUrl,
};

/** The home page <title> and meta description, shared with the JSON-LD below. */
export const homeTitle =
  "Gronify: grep multi-GB JSON & JSONL in constant memory";
export const homeDescription =
  "Streaming gron alternative for large JSON and NDJSON files. Flatten, regex-search, and unflatten nested JSON from npm or Homebrew without loading it all.";

export type FaqItem = {
  question: string;
  answer: string;
};

const facts = benchmarkView.comparisonFacts;

export const faqs: FaqItem[] = [
  {
    question: "What is Gronify?",
    answer:
      "Gronify is an open source command-line tool that flattens JSON into one line per value, each with its full path, so you can search nested data with plain text or a regex. It is modeled on gron, has search and unflatten built in, and streams its input, so multi-gigabyte files work.",
  },
  {
    question: "How do I grep or search a JSON file from the command line?",
    answer:
      "Run gronify search file.json term. Gronify flattens the file and prints each matching line as path = value, so you see where the match sits. A plain term is a case-insensitive substring match on the whole line. Add --regex for a JavaScript regular expression, -c for exact case, or --count for a total. From a pipe, pass only the term: curl -s URL | gronify search status.",
  },
  {
    question: "Is Gronify a drop-in replacement for gron?",
    answer:
      "No. Gronify uses the same path = value lines, but the commands and the output differ. The commands are gronify flatten and gronify unflatten, where gron uses gron and gron --ungron. Lines have no trailing semicolon. Keys stay in document order unless you pass --sort, while gron sorts by default. --sort compares keys by UTF-16 code unit; gron puts bare keys before bracketed ones and compares UTF-8 bytes. Gronify unflatten reads gron's output and fills in parents missing from grep-filtered lines, just as gron --ungron does. gron --ungron does not read Gronify's output, which lacks the semicolons.",
  },
  {
    question: "Is Gronify an alternative to jq?",
    answer:
      "For finding data, yes. For transforming it, no. jq can report paths too, but you have to write a filter for it. Gronify shows you the path when all you have is a key name or a value. It also streams large files without extra flags. Gronify has no query language, so keep jq for reshaping, arithmetic, and building new JSON.",
  },
  {
    question: "Does Gronify work on Windows, macOS, and Linux?",
    answer:
      "Yes. Gronify is a Node.js program, so npm install -g gronify works on all three with Node.js 20 or newer. Search is built in, so PowerShell and cmd users do not need grep. Homebrew, a GitHub release archive, and a source build are also available. CI runs the test suite on Linux, macOS, and Windows.",
  },
  {
    question: "How large a JSON file can Gronify handle?",
    answer: `Gronify has no built-in size limit, because flatten, search, and unflatten read their input in chunks and write output as they go. In the benchmark, ${facts.unflatten} (${facts.measuredOn}). Memory depends on the document and the flags. One string or number must fit in memory. --sort holds each object's lines and spills to a temp file past 64 MiB. Unflatten input that is out of document order is rebuilt in memory only when the problem shows up in the first 16 MiB; after that it fails. Colored unflatten output builds the whole document, so pass --no-color for very large input.`,
  },
  {
    question: "Does Gronify round large numbers the way JSON.parse does?",
    answer:
      "No. Gronify checks that each number is valid JSON and prints it exactly as written, so 12345678901234567890, 1.10, -0, and 1e-7 come through flatten, search, and unflatten unchanged. JSON.parse rounds integers above 2^53 (9007199254740992) to the nearest double. jq 1.7 and later keeps a number as written when it passes through untouched, but rounds it once a filter does arithmetic on it.",
  },
  {
    question: "How do I compare two JSON files from the command line?",
    answer:
      "Flatten both files with --sort and give the output to your system's diff. In bash or zsh: diff <(gronify --no-color flatten --sort old.json) <(gronify --no-color flatten --sort new.json). --sort puts object keys in the same order on both sides and leaves arrays in index order, so reordered keys produce no output. Gronify has no diff command of its own. In PowerShell or cmd, write each side to a file with -o and compare the files.",
  },
  {
    question: "How do AI coding agents use Gronify on large JSON files?",
    answer:
      "They count first, then read a capped sample. gronify --no-color search file.json term --count prints how many lines match. search -m 20 prints the first 20 matches and stops reading the file, and flatten --limit 50 shows the shape of the document. A large file never enters the model's context whole. The Gronify agent skills on skills.sh (gronify-json-flatten-search, large-json-search, and four task-focused skills) teach supported agents this routine.",
  },
  {
    question: "Does Gronify send my JSON data anywhere?",
    answer:
      "No. Gronify reads files and stdin on your machine and writes to stdout or a local file. It makes no network requests and has no telemetry.",
  },
  {
    question: "What does Gronify do with invalid JSON?",
    answer:
      "It stops with exit code 1 (2 with search --exit-status) and an error that names the byte offset, line, and column, such as: Unexpected '}' after ',' (trailing commas are not allowed) at byte offset 7 (line 1, column 8). Gronify accepts strict JSON only, so trailing commas, comments, single quotes, and invalid UTF-8 are errors. By default each run expects one JSON document; pass -s, --stream, or --jsonl to read JSON Lines (NDJSON). Lines before the error may already be printed, so check the exit code in scripts.",
  },
  {
    question: "How fast is Gronify compared with gron and fastgron?",
    answer: benchmarkFaqAnswer,
  },
  {
    question:
      "How does Gronify compare to fx, jless, yq, and ripgrep (rg) on raw JSON?",
    answer:
      "Each solves a different job. fx and jless are interactive terminal viewers that load a document into RAM so you can fold and browse it by hand; fx also runs JavaScript transforms. yq extends jq-style queries to YAML, TOML, and XML (you can pipe yq -o=json into gronify search). ripgrep (rg) excels at searching across thousands of files in a repo, but on minified single-line JSON it prints the entire multi-MB line and on pretty JSON it cannot show parent paths. Gronify streams JSON and JSONL in constant memory, prints every match with its full path, and stops reading immediately with -m or --limit.",
  },
  {
    question: "Can Gronify search JSONL / NDJSON logs in constant memory?",
    answer:
      "Yes. Pass -s, --stream, or --jsonl to gronify flatten or gronify search to stream JSON Lines / NDJSON one record at a time under json[0], json[1], and so on. Combine --jsonl with -m 20 or --count to inspect huge log files or agent transcripts without loading the file into RAM, and pipe matching lines into gronify unflatten to rebuild a valid JSON array.",
  },
  {
    question: "Is Gronify free and open source?",
    answer:
      "Yes. Gronify is free and open source under the MIT license; the CLI runs locally with zero telemetry and zero network requests. Install it via npm (npm install -g gronify), run it without installing via npx (npx gronify search payload.json error), or install via Homebrew (brew install 1solomonwakhungu/tap/gronify).",
  },
];

const websiteId = `${siteUrl}/#website`;
const authorId = `${siteUrl}/#author`;
const softwareId = `${siteUrl}/#software`;
const homePageId = `${siteUrl}/#webpage`;

/** Rendered by the root layout, so every route carries it. */
export const siteStructuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "WebSite",
      "@id": websiteId,
      url: siteUrl,
      name: "Gronify",
      description:
        "Documentation, benchmarks, and interactive playground for Gronify — a free, open-source streaming JSON grep, constant memory JSON flattener, and JSONL CLI tool.",
      inLanguage: "en",
      publisher: {
        "@id": authorId,
      },
    },
    {
      "@type": "Person",
      "@id": authorId,
      name: "Solomon Wakhungu",
      url: harloUrl,
      sameAs: [harloUrl, "https://github.com/1solomonwakhungu"],
    },
    {
      "@type": ["SoftwareApplication", "SoftwareSourceCode"],
      "@id": softwareId,
      name: "Gronify",
      alternateName: ["gronify CLI", "gron alternative"],
      url: siteUrl,
      image: `${siteUrl}/opengraph-image`,
      description:
        "Streaming gron-style CLI for flattening, searching, and unflattening nested JSON and JSONL/NDJSON in constant memory. Supports plain text and JavaScript regex search with early-stop caps (-m, --limit), preserves 64-bit numbers verbatim, and rebuilds filtered lines back into JSON.",
      keywords:
        "gron alternative, streaming JSON grep, JSONL CLI tool, constant memory JSON flattener, grep nested JSON, AI agent JSON tool, ungron, NDJSON, early-stop",
      applicationCategory: "DeveloperApplication",
      applicationSubCategory: "Command Line Interface",
      operatingSystem: "macOS, Linux, Windows",
      programmingLanguage: "TypeScript",
      runtimePlatform: "Node.js",
      softwareVersion: cliVersion,
      softwareRequirements: `Node.js ${nodeRequirement}`,
      featureList: [
        "Constant-memory byte-level streaming across flatten, search, and document-order unflatten (about 53-135 MiB peak RSS across tested shapes up to 1 GiB)",
        "Flatten nested JSON into one path = value line per value in document order",
        "Stream JSON Lines / NDJSON with -s, --stream, or --jsonl on flatten and search",
        "Built-in plain text and JavaScript regex search (--regex, -c, -v, --count, --exit-status) with no external grep",
        "Early-stop result caps (-m / --max-count, --limit) for AI coding agents that stop reading immediately on hit",
        "Streaming unflatten (ungron) with automatic missing-parent synthesis for filtered gron lines",
        "Print numbers verbatim without float rounding, including 64-bit integers above 2^53 and trailing zeros",
        "Sort object keys with --sort (UTF-16 order) so two JSON files compare cleanly with system diff",
      ],
      dateModified: homeUpdatedIsoDate,
      license: `${repositoryUrl}/blob/main/LICENSE`,
      codeRepository: repositoryUrl,
      downloadUrl: npmPackageUrl,
      releaseNotes: `${repositoryUrl}/releases/tag/v${cliVersion}`,
      sameAs: [
        repositoryUrl,
        npmPackageUrl,
        homebrewTapUrl,
        skillsUrl,
        harloUrl,
      ],
      isAccessibleForFree: true,
      offers: {
        "@type": "Offer",
        price: "0",
        priceCurrency: "USD",
        availability: "https://schema.org/InStock",
      },
      author: {
        "@id": authorId,
      },
    },
  ],
};

/** Rendered by the home page only: other routes must not carry the home FAQ. */
export const homeStructuredData = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "WebPage",
      "@id": homePageId,
      url: siteUrl,
      name: homeTitle,
      description: homeDescription,
      dateModified: homeUpdatedIsoDate,
      inLanguage: "en",
      isPartOf: {
        "@id": websiteId,
      },
      about: {
        "@id": softwareId,
      },
      primaryImageOfPage: {
        "@type": "ImageObject",
        url: `${siteUrl}/opengraph-image`,
      },
    },
    {
      "@type": "FAQPage",
      "@id": `${siteUrl}/#faq`,
      name: "Gronify frequently asked questions",
      url: siteUrl,
      inLanguage: "en",
      isPartOf: {
        "@id": homePageId,
      },
      about: {
        "@id": softwareId,
      },
      mainEntity: faqs.map((faq) => ({
        "@type": "Question",
        name: faq.question,
        acceptedAnswer: {
          "@type": "Answer",
          text: faq.answer,
        },
      })),
    },
  ],
};
