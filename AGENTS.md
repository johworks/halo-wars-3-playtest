# Working on the playtest

- Read the linked issue and [the development guide](docs/DEVELOPMENT.md) before editing. State which feature or files you are taking on in the issue or PR so work can proceed in parallel.
- Work from current `main` on a feature branch. Use separate checkouts or worktrees for overlapping agent tasks. Keep shared package activation and live Halo Wars 2 input under one operator at a time.
- Keep one change focused on the behavior in its issue. Link the issue in the PR and describe the map, leaders, build, and result if you playtested it. Record local and multiplayer verification accurately.
- Keep retail data, local manifests, and generated builds outside tracked source. A versioned playtest ZIP belongs in GitHub Releases with its exact package and matching manifest.
