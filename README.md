# Floor Planning Engine

Generate and compare schematic floor plans, check constraints, and explore selected layouts in 3D. See [SKILL.md](SKILL.md) for the workflow and example commands.

## Project work and skill updates

Use separate chats for project work and skill updates. A useful question when a request could go either way is **Would this change help with a different project?**

- **Project chat** — Keep the brief, constraints, selected layouts, and generated studies in the project folder outside the repository. Moving a kitchen closer to the entrance belongs here.
- **Skill update chat** — Improve capabilities that other projects can use. Adding a way to score walking distance from any room to an entrance belongs here.

When a workaround keeps coming up or a request mixes both kinds of work, briefly point out the distinction. Suggest a separate skill update chat with a one-sentence description of the reusable improvement. Keep the current project moving where possible.

## Local installation and GitHub

On this Mac, the installed skill directory `~/.agents/skills/floor-planning-engine` is a **symlink** to the Git checkout at `~/Documents/GitHub/floorplanningengine`. Editing files through the installed path changes the checkout directly.

After changing the skill, review the diff, run relevant checks, then **commit and push** the skill changes to [ravenouscrow/floorplanningengine](https://github.com/ravenouscrow/floorplanningengine) on GitHub. Keep project files and unrelated edits out of the commit.
