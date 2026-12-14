# Contributing to MOV2RIG

Read the [licensing guide](docs/licensing.md) before adding a feature, dependency, model, asset or export path. Follow the [implementation plan](docs/plan/licensing.md) when changing how releases are built. Apply the same checks to direct commits and pull requests.

1. List what the change reads, executes, downloads, bundles and exports. Trace dependencies inside wheels, installers, browser bundles and model archives. An optional feature may still ship code or assets.
2. Record new or changed components in [the inventory](THIRD_PARTY_NOTICES.md). Cite the version, original terms and intended use. Review source, weights, sample media and output restrictions separately. Never infer model permissions from the repository license.
3. Keep Blender API calls inside the adapter. Keep vendor binaries, weights, private footage, comparison jobs and customer assets out of Git. Use synthetic fixtures for public tests.
4. Exercise each changed output path. Inspect the final artifact for required notices, embedded references, audio and extractable models. Record the command, artifact type and outcome in the change summary.
5. If evidence is missing, identify the affected feature and keep it out of the relevant release. Continue unrelated work. Flag changes to licensing scope or a new distribution model for maintainer review.

For a change with no licensing impact, explain briefly why the dependency set, distribution and artifact contents are unchanged. Do not treat a passing motion test as a rights review.

Run `python -m unittest discover -s tests -p 'test_licensing.py' -v` from the repository root. These checks cover the viewer template, adapter notice and direct Blender imports in Python scripts. They cannot assess legal compatibility, dynamic imports, downloaded weights or the final bundle.
