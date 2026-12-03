# Failure bundles

Redacted build summaries for the local hwf-publicapp job. GitHub can serve these files without a Jenkins login.
Each file is the failure bundle written by the seeded build: result, revision, stages, runtime flags, failing tests, pod logs, and the last 300 pipeline-log lines.

| Build | Result | Mode | File |
| :--- | :--- | :--- | :--- |
| 18 | SUCCESS | `none` | [build-18.txt](build-18.txt) |
| 19 | FAILURE | `rspec_failure` | [build-19.txt](build-19.txt) |
| 20 | FAILURE | `cucumber_failure` | [build-20.txt](build-20.txt) |
| 21 | FAILURE | `compile_error` | [build-21.txt](build-21.txt) |
| 22 | FAILURE | `buried_error` | [build-22.txt](build-22.txt) |
| 23 | FAILURE | `flaky` | [build-23.txt](build-23.txt) |
| 24 | FAILURE | `missing_config` | [build-24.txt](build-24.txt) |
