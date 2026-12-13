# Input contract v1

Use UTF-8 JSON with unique keys. Run `python3 scripts/plan.py check BRIEF` to check fields, cross-references and obvious geometric conflicts. The CLI reads the bundled JSON Schema. Unknown fields fail. A valid brief may still have no solution.

## Small complete brief

```json
{
  "version": 1, "title": "Guest studio", "units": "ft",
  "site": [24, 22], "grid": 1, "contact": 4,
  "levels": [{
    "id": "ground", "walk": {"size": 4, "min": 1, "max": 3},
    "rooms": [
      {"id": "living", "sizes": [[12, 14], [12, 12]], "exterior": true},
      {"id": "entry", "sizes": [[6, 6]], "clear": ["S"]},
      {"id": "bath", "sizes": [[6, 8]], "via": "living"}
    ]
  }],
  "massing": [{"source": "ground", "height": 10}]
}
```

## Coordinates and project fields

Use the southwest corner as (0, 0). X increases east, Y north. Use physical dimensions everywhere, including placements. A point is [x, y], a size is [east–west width, north–south depth], and a rectangle is [x, y, width, depth]. Coordinates are nonnegative. Sizes are positive. Horizontal dimensions and coordinates must be multiples of the grid. Shared-edge minimums round up to the next grid step. Heights and areas are independent of grid spacing.

| Field | Meaning |
| --- | --- |
| `version`, `title`, `units` | Required. Use 1, a project title and either ft or m. |
| `site`, `grid`, `levels` | Required. Use a rectangular envelope size, cell spacing and bottom-up array of level programs. Crop large parcels to the working envelope. Limit is 100,000 cells. |
| `contact` | Default shared length for adjacency and parent access. Defaults to one grid step. Specify explicitly for meaningful access checks. Direct tile contact always uses a full tile side. |
| `count_area` | Choose any of main, walk, garage and outdoor. Defaults to main + walk + garage. Applies to both level and project area controls. |
| `max_area`, `target_area`, `tolerance` | Maximum is binding. A target alone contributes a score. Add tolerance in square units for a binding ± band, including 0 for an exact total. Only the programmed levels count. |
| `no_voids` | Set true to reject enclosed unassigned grid cells. Defaults to false. |
| `weights` | Nonnegative costs for ranking. See review.md. |
| `massing` | Optional bottom-up story array, described below. |

## Levels and rooms

Give each level an `id` and a nonempty `rooms` array. IDs start with a letter and use up to 48 letters, digits, underscores or hyphens. Level IDs must be distinct even ignoring case. Room IDs must be unique within each level. Reserve `walk`, `none` and W followed by digits. Use optional `label` for display.

- A level `zone` is a rectangle inside the site. `keep_out` is an array of forbidden rectangles, useful for notches, setbacks or a courtyard. Every room and tile must fit. These exclusions constrain placement only. They do not obstruct a view. Convert an irregular boundary to conservative grid exclusions and disclose that approximation.
- Use level `max_area` for a local cap. Set `within_below` true to require every upper block and tile inside the enclosed union immediately below, garage included. Default false permits overhangs. These checks are geometric.
- The [dimension table](room-dimensions.json) stores Room Specifications columns C–F from Floor Plan Tool as `[min width, max width, min length, max length]` in feet. Match Room_ID against `id` or `label` ignoring case and surrounding spaces. Conflicting matches fail. Use distinct IDs with the same standard label for repeats. Unmatched rooms use only their project sizes. For example, use `Bed_1` for the first bedroom. A label like “Master bedroom” alone has no automatic mapping.
- Each proposed size must fit both inclusive ranges in one orientation. A Kitchen can be 10 × 14 or 14 × 10 ft. The existing rotate flag controls whether the solver may swap the supplied axes. Metric briefs use 0.3048 m per foot. The offline intake embeds the same table for standalone use. Update both copies together and run the intake test.
- Each room needs `id` and `sizes`, a list of allowed planning sizes. Use one row per room, including repeated bedrooms. Set `rotate` false to preserve axis order. Default true adds swapped alternatives. Supply explicit size alternatives to represent acceptable ranges. Add any agreed allowances for walls before rounding sizes up to grid multiples.
- Set `kind` to main (default), garage or outdoor. Main and garage count as enclosed. An outdoor block reserves clear space and forms a separate mass. Set `at` to pin a southwest point. For a completely locked footprint provide one size and disable rotation. Room `zone` restricts the entire block to a rectangle within the level zone.
- Use a common `stack` ID across levels to require identical x, y, width and depth, for example a stair. Only one member per level. Give each stair a direct access route. A landing side or actual stair run is a separate design decision.
- Set `exterior` true to require at least one whole side free of intervening blocks all the way to the site edge. `clear` lists specific required directions like ["S","E"]. `free_any` requires one of the listed sides to have no immediate neighbor. Blocks further away are allowed for this last test. All rooms and tiles obstruct exposure.
- `"foremost":{"side":"S","except":["garage"]}` requires a strictly smaller south coordinate than every other room and every tile except the named rooms. N, E and W work in the corresponding directions.
- `prefer_side` names one preferred clear direction. `limit_exposure` true penalizes the room’s contribution to the enclosed perimeter. Both are soft preferences.

## Access, adjacency and circulation

On each level, add `"walk":{"size":4,"min":4,"max":8}` to generate a continuous network of square tiles. The default range is 1–12, up to 256. All tiles join through full sides. Optional `patterns` selects search families from line, bend and branch. A short path can degenerate to a line. For a specific network use `"walk":{"size":4,"fixed":[[8,4],[8,8]]}` with every tile origin. Fixed tiles imply their own count unless bounds are supplied.

- With walkways, each room defaults to `"via":"walk"` and must touch a full edge of at least one tile. Give the entrance this rule to root the network. An explicit parent such as `"via":"suite"` designates access only through that room. Parent chains must be acyclic and reach the walkway. Set room `contact` to override the shared-edge minimum for parent access.
- Omit `walk` for adjacency-only studies. Access then defaults to `none`. Explicit parent connections remain enforced, but there is no global circulation guarantee.
- Use level `"adjacent":[{"room":"living","any_of":["kitchen","dining"],"min":4}]` for at least one qualifying neighbor per entry. To require both, use two entries. One continuous shared segment must meet the minimum. A corner contributes zero. Adjacency alone creates no door or access route.
- Use `"separate":[["bath","dining"]]` to prohibit any shared edge. Corner contact is permitted.

## Stories

Each `massing` entry needs a `source` level ID and positive `height`. Add a `label`, `floor` thickness **below** that story (zero by default) and `exclude` list of room IDs as needed. The first base is zero. Use `walk` in the exclusion list to remove all tiles. The floor system uses the full filtered footprint of the story above. No roof geometry is added.

```json
[
  {"source":"main","height":10,"label":"First floor"},
  {"source":"main","height":10,"floor":2,"exclude":["GAR","FPO"],"label":"Second floor"}
]
```

This repeats the selected main footprint above the 2 ft floor system without the garage and porch. The upstairs volume has no independent upstairs program. Omitting the entire massing field generates one story per level with provisional heights of 10 ft or 3 m and intermediate floors of 1 ft or 0.3 m. Set explicit heights for a design study.
