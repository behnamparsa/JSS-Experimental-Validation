# JSS Experimental Validation

Controlled experimental validation of Android
instrumentation testing execution styles in GitHub Actions.

## Execution Styles

- Community
- Custom
- Gradle Managed Devices (GMD)
- Third-Party Device Farms

## Experimental Design

- 26 candidate repositories
- Four execution styles per eligible repository
- Three repetitions per execution style
- Identical project revision and test workload
  across execution styles within each repository

## Current Phase

[Study registry](data/run_registry.csv) · [Telemetry and inclusion rules](data/README.md) · [Project-specific workflows and upstream diffs](experiment/README.md) · [Results by project and API](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/upstream-measurements-v1/data/upstream) · [Dispatch limits and review procedure](experiment/README.md#queue-and-maintenance)

MigrationCodelab and Aegis use workflows adapted from pinned upstream runs. The [shared-controller pilots](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/paired-measurements-v1/data/extension) are separate.

## First Pilot Project

[AndBible/and-bible results](https://github.com/behnamparsa/JSS-Experimental-Validation/tree/study/andbible-measurements-v1/data/extension/andbible-v1)
