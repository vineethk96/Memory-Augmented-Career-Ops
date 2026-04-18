# Graph Report - .  (2026-04-14)

## Corpus Check
- 11 files · ~1,286,171 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 124 nodes · 191 edges · 12 communities detected
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_Community 0|Community 0]]
- [[_COMMUNITY_Community 1|Community 1]]
- [[_COMMUNITY_Community 2|Community 2]]
- [[_COMMUNITY_Community 3|Community 3]]
- [[_COMMUNITY_Community 4|Community 4]]
- [[_COMMUNITY_Community 5|Community 5]]
- [[_COMMUNITY_Community 6|Community 6]]
- [[_COMMUNITY_Community 7|Community 7]]
- [[_COMMUNITY_Community 8|Community 8]]
- [[_COMMUNITY_Community 9|Community 9]]
- [[_COMMUNITY_Community 10|Community 10]]
- [[_COMMUNITY_Community 11|Community 11]]

## God Nodes (most connected - your core abstractions)
1. `PipelineModel` - 30 edges
2. `ViewerModel` - 12 edges
3. `ProgressModel` - 12 edges
4. `appModel` - 5 edges
5. `ParseApplications()` - 5 edges
6. `NormalizeStatus()` - 4 edges
7. `computeColumnWidths()` - 4 edges
8. `statusLabel()` - 4 edges
9. `enrichFromScanHistory()` - 3 edges
10. `normalizeCompany()` - 3 edges

## Surprising Connections (you probably didn't know these)
- None detected - all connections are within the same source files.

## Communities

### Community 0 - "Community 0"
Cohesion: 0.16
Nodes (2): NewPipelineModel(), PipelineModel

### Community 1 - "Community 1"
Cohesion: 0.2
Nodes (6): ViewerClosedMsg, ViewerModel, computeColumnWidths(), isTableLine(), isTableSeparator(), parseTableCells()

### Community 2 - "Community 2"
Cohesion: 0.21
Nodes (16): cleanTableCell(), ComputeMetrics(), ComputeProgressMetrics(), enrichAppURLsByCompany(), enrichFromScanHistory(), loadBatchInputURLs(), loadJobURLs(), LoadReportSummary() (+8 more)

### Community 3 - "Community 3"
Cohesion: 0.14
Nodes (11): statusLabel(), truncateRunes(), PipelineClosedMsg, PipelineLoadReportMsg, PipelineOpenProgressMsg, PipelineOpenReportMsg, PipelineOpenURLMsg, PipelineRefreshMsg (+3 more)

### Community 4 - "Community 4"
Cohesion: 0.2
Nodes (2): ProgressClosedMsg, ProgressModel

### Community 5 - "Community 5"
Cohesion: 0.29
Nodes (2): appModel, viewState

### Community 6 - "Community 6"
Cohesion: 0.29
Nodes (6): CareerApplication, FunnelStage, PipelineMetrics, ProgressMetrics, ScoreBucket, WeekActivity

### Community 7 - "Community 7"
Cohesion: 0.4
Nodes (0): 

### Community 8 - "Community 8"
Cohesion: 0.67
Nodes (0): 

### Community 9 - "Community 9"
Cohesion: 0.67
Nodes (1): Theme

### Community 10 - "Community 10"
Cohesion: 1.0
Nodes (0): 

### Community 11 - "Community 11"
Cohesion: 1.0
Nodes (0): 

## Knowledge Gaps
- **20 isolated node(s):** `viewState`, `batchEntry`, `ViewerClosedMsg`, `PipelineClosedMsg`, `PipelineOpenReportMsg` (+15 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **Thin community `Community 10`** (2 nodes): `newCatppuccinMocha()`, `catppuccin.go`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.
- **Thin community `Community 11`** (2 nodes): `newCatppuccinLatte()`, `catppuccin_latte.go`
  Too small to be a meaningful cluster - may be noise or needs more connections extracted.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `PipelineModel` connect `Community 0` to `Community 3`?**
  _High betweenness centrality (0.086) - this node is a cross-community bridge._
- **What connects `viewState`, `batchEntry`, `ViewerClosedMsg` to the rest of the system?**
  _20 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Community 3` be split into smaller, more focused modules?**
  _Cohesion score 0.14 - nodes in this community are weakly interconnected._