# How a review pack is chosen

## 1. Bound the input

Git lists paths, base object sizes and modified names. The scanner reads regular text files at the Git root and asks one `git cat-file --batch` process for the necessary old blobs. A rename becomes deletion plus addition. UTF-8 BOMs and CRLF are normalized. Symbolic links, generated directories, common sensitive names, binary data and unsupported extensions are skipped. Patterns are masked on both sides before diffing. A change consisting only of masked values can disappear.

- At most 4,096 files, 192 KiB per revision, 32 MiB of source bytes across the scan.
- Focus and changed files come first. Up to 96 ranked candidates, 64 KiB per variant body and 5 MiB of rendered option text in total.
- Diff generation skips pairs over 16,000 combined lines. A declaration outline contains at most 64 entries. A source variant labels current lines. A deletion can contribute only its patch.
- The summary reports skip counts. Check these before treating a review as complete.

## 2. Rank evidence

Python import edges come from `ast`. JavaScript and TypeScript use relative path resolution, including common index files and compiled extensions. Edges point from the importer to the imported file. Breadth-first search follows either direction up to three hops from focus files and changes. With only a query, the top three lexical matches seed the graph.

A changed file gets 180 points and a focus file gets 220. A direct importer gets 86, a direct dependency 74, and second and third hops 36 and 14. Matching terms contribute a capped, inverse-document-frequency weighted score. A path hit counts as eight extra occurrences. CJK text is split into overlapping bigrams. Relevant tests gain 32 points. These hand-set weights express priorities. They cannot predict bugs.

## 3. Allocate the budget

Each candidate offers mutually exclusive representations. Utility is relevance times a representation weight. A patch gets 100, full source gets 100 for unchanged code and 80 for modified files, matching excerpts get 75 or 41, and outlines get 43 or 20. Omitting an unpinned file costs zero and has zero utility.

The planner subtracts header cost and reserves the cheapest variant for each pin. It tracks the best utility for each achievable cost, discarding dominated states. It is exact under additive block costs with at most 8,192 spare units. Over that, incremental costs round **up** to a quantum of `ceil(spare / 8192)`, so large instances can trade a little quality for bounded work. The CLI counts the complete Markdown and retries with a smaller capacity on overflow.

`--require-patches` pins eligible changed files and restricts those choices to patches. It cannot undo a scan exclusion or recover a masked change.

## 4. Inspect

The local HTML includes candidate text, relevance scores, the initial plan and a browser-side dynamic program. Refit recomputes choices over the existing candidates. No new files are scanned. The impact map displays one shortest route per candidate. The manifest records immediate imports for deeper inspection.
