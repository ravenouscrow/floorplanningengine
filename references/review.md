# Search and review

## Command contract

- `check BRIEF` validates inputs. Add `--plans PLACEMENTS` to run full geometric checks. Include `--option ID` to audit a selection.
- `solve BRIEF --out DIR` searches from scratch. Defaults are `--count 3 --seed 11 --attempts 84 --nodes 225`. Count ranges from 1 to 26. Repeat the same input and seed with the same engine and Python version for repeatable placement results.
- `render BRIEF --plans PLACEMENTS --out DIR` checks existing coordinates and builds the same outputs without a search. Optionally filter with `--option ID`. Use a new or empty directory to keep each revision separate.
- Exit 0 means success, possibly with fewer valid concepts than requested. Exit 2 indicates bad input, invalid geometry or output error. Exit 3 means search returned no passing plans. Inspect diagnostics before changing the brief.

The solver samples connected straight, bent and branched networks, tries candidate room rectangles at eligible edges and backtracks through remaining placements. It aligns stacked rooms and can constrain upper blocks to the floor below. Attempts bound network trials across levels. Nodes bound partial placements per network. The search stops after a bounded pool of valid plans. It groups candidates by room adjacency, relative ordering and walkway direction and favors distinct options when shortlisting. Scores rank the selected options. Heuristics can miss valid arrangements, and small shifts may still appear.

To broaden a search, change the seed or try `--attempts 240 --nodes 800`. To guide a difficult problem, use an approved anchor, circulation path or allowed room zone. Check blocked approaches, minimum area, full tile contact and parent relationships. Report unresolved hard conflicts. A larger search cannot repair inconsistent inputs.

## Outputs and revisions

| File | Use |
| --- | --- |
| study.html | Standalone 2D/3D viewer. Open locally with JavaScript enabled. Choose an option, inspect levels, print all plans, orbit and zoom or download a GLB. |
| ID-level.svg | North-up grid with room names, dimensions, tile IDs, boundary, perimeter and qualifying explicit adjacencies. |
| ID.glb | glTF binary with one mesh per nonempty mass group or intermediate floor. Coordinates in metres along east, up and south. |
| brief.json | Copy of the input document. Use as the next revision’s starting point. |
| plans.json | Editable geometry in physical units. Stable input to check and render. |
| audit.json | Search metadata, per-room access contacts, shared lengths, clear sides, perimeters, areas, scores, model contours and elevations. |

The placements shape is `{"version":1,"options":[{"id":"A","title":"Studio","levels":{"ground":{"rooms":{"studio":[0,0,12,14]},"walk":[[12,4]]}}}]}`. Use every level and room ID exactly once in each option. Each room array gives southwest x, southwest y, width and depth. A walkway array lists tile origins in W1, W2 order. Keep it empty if the level has no tiles. See examples/published.json for three complete examples.

To preserve a room while regenerating its neighbors, copy its placement into the room’s `at` and single `sizes` entry and disable rotation. Use fixed walkways to preserve circulation. To change only heights, retain all placements unchanged. Check the selected ID again after any search.

## Area and ranking

Each program level counts every cell once. Main excludes dedicated walkway cells in the category table. The main 3D volume merges those cells back into the footprint. The enclosed perimeter traces main rooms, walkways and garages, including returns. Outdoor perimeter is excluded. The outline includes all blocks. Trapped gaps are empty cells unreachable by orthogonal moves from the level border or deliberate exclusions.

Lower scores are favored. Multiply the following raw metrics by their weights and add them. Change weights to reflect project priorities and units. These are tunable starting values, not calibrated design judgments.

| Metric | Default | Raw measure |
| --- | ---: | --- |
| perimeter | 1 | Enclosed exterior boundary length |
| circulation | 0.15 | Total tile area |
| voids | 4 | Trapped gap area |
| target | 1 | Absolute difference from the total area target, zero when omitted |
| exposure | 1 | Enclosed perimeter length assigned to rooms flagged limit_exposure |
| views | 4 | Number of missed prefer_side preferences |

## Element & Form benchmark

The Round 3 example uses the nine-room rulebook exercise and a 5–9 tile search window. It keeps the 4 ft living adjacency convention and the garage approach clear. No area cap or wall allowance is assumed for this exercise. The coordinates come from the published Round 3 schedules. Only B originally had a massing study. A and C use the same story instructions for comparison.

| Published option | Exterior wall | Walk tiles | Enclosed level | Outline with porch | Exposed powder wall |
| --- | ---: | ---: | ---: | ---: | ---: |
| A · Rear living and dining | 148 ft | 7 | 1,132 ft² | 152 ft | 0 ft |
| B · Front living, rear kitchen | 152 ft | 8 | 1,148 ft² | 156 ft | 0 ft |
| C · Revised front dining | 164 ft | 6 | 1,116 ft² | 164 ft | 6 ft |

For B the main floor has 860 ft² of main rooms and walkways, 288 ft² of garage and a 48 ft² outdoor porch. The assembly spans 10–12 ft. The upper volume spans 12–22 ft and covers 860 ft². The modeled enclosed total is 2,008 ft², distinct from the 1,148 ft² programmed level.

Run `python3 scripts/test_engine.py` for offline regression checks.
