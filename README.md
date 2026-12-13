# Floor Planning Engine

Generate and compare schematic floor plans, check constraints, and explore selected layouts in 3D. See [SKILL.md](SKILL.md) for the workflow and example commands.

## Start a project

Open [the questionnaire](assets/intake.html) locally in a browser. From GitHub, download the HTML file first. **Try example** loads a two-level house with a notched footprint. Answers stay in the browser until you download them.

1. Enter total square footage as a target or maximum, the level count, a single buildable polygon in feet, the garage decision and the room list for each level. Use the southwest corner of the bounding box as the origin. A fixed garage needs its own southwest coordinates and dimensions.
2. Select **Review & size rooms**. Use **Save intake** to capture the first step for a project chat or reload it later. Enter room dimensions to download a solver-ready `brief.json`. The intake file excludes these dimensions.
3. Review the brief with the planner and run `python3 scripts/plan.py check /path/to/brief.json`. Add circulation, access, stair alignment, outdoor classifications and adjacency as needed before searching.

The form applies the same boundary to all levels. It converts excluded cells to `keep_out` rectangles and rounds sloped edges inward. Add internal courtyards separately in the brief. The area target scores layouts and cannot resize fixed room dimensions. A hard maximum rejects excess area. Passing input checks does not guarantee a layout.

## Project work and skill updates

Use separate chats for project work and skill updates. A useful question when a request could go either way is **Would this change help with a different project?**

- **Project chat** — Keep the brief, constraints, selected layouts, and generated studies in the project folder outside the repository. Moving a kitchen closer to the entrance belongs here.
- **Skill update chat** — Improve capabilities that other projects can use. Adding a way to score walking distance from any room to an entrance belongs here.

When a workaround keeps coming up or a request mixes both kinds of work, briefly point out the distinction. Suggest a separate skill update chat with a one-sentence description of the reusable improvement. Keep the current project moving where possible.

## Local installation and GitHub

On this Mac, the installed skill directory `~/.agents/skills/floor-planning-engine` is a **symlink** to the Git checkout at `~/Documents/GitHub/floorplanningengine`. Editing files through the installed path changes the checkout directly.

After changing the skill, review the diff, run relevant checks, then **commit and push** the skill changes to [ravenouscrow/floorplanningengine](https://github.com/ravenouscrow/floorplanningengine) on GitHub. Keep project files and unrelated edits out of the commit.
