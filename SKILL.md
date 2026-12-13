---
name: floor-planning-engine
description: Collect a new project brief with the offline site and room questionnaire. Generate, compare, revise and audit schematic 2D room-block floor plans from a space program, grid, site envelope, access and adjacency constraints. Build offline interactive 3D massing studies and GLB models from selected layouts, including Element & Form Round 3. Use for early design options, coordinate edits or stacked footprints. Do not use for permit or construction drawings, wall or door detailing, code compliance, structural design, photorealistic renders, or general file conversion.
---

# Floor Planning Engine

Turn a design brief into measured options. Keep the chosen coordinates stable during massing revisions. Use Python 3.10+ with the standard library. Resolve paths from this directory, keep the source files intact and write results to a fresh project folder.

## Keep project and skill changes separate

When a project request suggests a reusable capability or a recurring workaround, briefly explain which part belongs to the project and suggest a separate chat for the skill update. Continue the project work where possible. Skip the reminder for routine revisions.

The local installation is a symlink to the Git checkout. When updating the skill, review and test the changes, then commit and push them to GitHub. See the [README](README.md) for paths and examples.

## Start a new project

Before solving a new project, offer [the offline questionnaire](assets/intake.html) as a standalone HTML file in the project folder. Require the area and counting rule, levels, buildable outline, per-level room lists and garage decision. A fixed garage needs a level, southwest point, width and depth. Accept equivalent answers already supplied in chat or a complete brief. Skip intake for revisions and replays.

- A saved `intake.json` records the high-level answers. Reopen it with **Load intake** to add room sizes, or agree on sizes in chat. Never pass intake JSON directly to the solver.
- A downloaded `brief.json` is a v1 starting point. Preserve its area basis, fixed garage and grid exclusions. Report any area lost along slanted edges. Review circulation, stacking, outdoor spaces, exposure and adjacency before solving. Run the check command after edits.

## Build a brief

1. Extract the buildable dimensions, units, orientation, required rooms and levels, sizes, allowable rotations, fixed positions, access, privacy, exterior exposure and area accounting. Use the user's latest explicit instructions. Ask only for essential missing or conflicting information. Identify provisional assumptions when the user gives latitude.
2. Read [the input contract](references/inputs.md) and select a starting point. Use [the grid exercise](references/examples/round-3.json) for the original nine spaces, [garden cottage](references/examples/cottage.json) for metric units, alternative sizes and exclusions, or [two levels](references/examples/two-level.json) for an aligned stair with two room programs. Replace example constraints with the actual project brief. Use the [schema](references/brief.schema.json) for field names and types.
3. Create a project JSON outside this folder. Set hard limits separately from scoring weights. Specify any wall allowance in the supplied planning sizes. Treat an upper mass repeated from below as a volume study only. Use separate levels when the user asks for an upstairs room plan.
4. Run the checks below. Retain a copy of the brief and coordinates with each shortlist.

Use the exact Room_ID names in [room dimensions](references/room-dimensions.json) as room IDs or labels, including numbered bedrooms, baths and closets. Confirm ambiguous mappings and flag unmatched custom rooms when reviewing the brief. Choose grid-aligned sizes within the inclusive width and length ranges in feet, converting to meters for metric briefs. Check every alternative before solving.

## Run

Run these examples from the skill directory. Use absolute paths for project files when operating elsewhere.

```sh
python3 scripts/plan.py check references/examples/round-3.json
python3 scripts/plan.py solve references/examples/round-3.json --count 3 --seed 11 --out ./new-options
python3 scripts/plan.py check ./new-options/brief.json --plans ./new-options/plans.json
```

To reproduce the original A/B/C plans and their derived models, run the following command. Append `--option B` to isolate the published front-living, rear-kitchen design. A fresh search assigns its own IDs.

```sh
python3 scripts/plan.py render references/examples/round-3.json --plans references/examples/published.json --out ./round-3-replay
```

For a revision, copy the relevant JSON, edit the requested constraints or coordinates, and recheck. To retain the exact selected layout and change only its massing, edit `massing` in a copy of the saved brief. Use the corresponding saved plan file.

```sh
python3 scripts/plan.py render revised-brief.json --plans ./new-options/plans.json --option B --out ./revision-02
```

## Review and hand off

- Check `audit.json` for shared edges, clear sides, access paths, tile count, area basis, voids and perimeters. Compare the layout program and modeled stories separately. Read [the output and search notes](references/review.md) for measurements, regression values and recovery steps.
- Inspect the diagrams and massing. State what distinguishes each option and what still needs design judgment. Flag unresolved constraints. Avoid claiming a global optimum or treating a short search as proof of infeasibility. Preserve required rules on retries.
- Deliver `study.html` as the offline comparison with selectable options, level plans, print controls, assembled and exploded views and model downloads. Include the brief, plans, audit, SVGs and GLBs when the user needs editable results or a reusable handoff. Keep selected option IDs in filenames.
- Treat these as rectangular planning blocks. Recheck walls, openings, stair geometry, access clearances, structure, envelope and code separately during development.
