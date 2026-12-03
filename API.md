# Where the MCP tools read build details

The MCP server exposes four read-only tools. Each one reads a failure bundle published in this GitHub repository. The server does not call Jenkins, it does not start a build, and it has no `get_failure_bundle`.

The client is `mcp-server/github_client.py`. The bundle text is split by `mcp-server/bundle.py`. The tools are `mcp-server/server.py`. Every string returned to the model passes through `pipeline/scripts/redact.py` first.

## Connection

| Setting | Value |
| :--- | :--- |
| Host | `https://raw.githubusercontent.com` |
| Repository | `BUNDLE_GITHUB_REPO` in `pipeline/bundle-target.env` |
| Branch | `BUNDLE_GITHUB_BRANCH` in that file |
| Directory | `BUNDLE_GITHUB_DIR` in that file |
| Auth | none when `BUNDLE_GITHUB_READ_TOKEN` is empty. A non-empty value is sent as `Authorization: Bearer` on the same host |
| Timeout | 60 seconds |
| Redirects | not followed |

The file currently names `pyardley/Jenkins_HwF_POC`, branch `main`, directory `bundles`. A non-empty environment variable with the same name overrides the file. The MCP container mounts that file and does not send a Jenkins user or API token.

Leave `BUNDLE_GITHUB_READ_TOKEN` empty for this public repository. The request then stays anonymous, as it does now. Set it, in `.env` or the MCP service environment, when `BUNDLE_GITHUB_REPO` names a private repository. The token needs Contents read on that repository. It is not read from `bundle-target.env`, and it is a different value from the Jenkins `BUNDLE_GITHUB_TOKEN` used to publish. A private file requested with no token comes back as HTTP 404.

## Allowed paths

A path is refused unless it is one of these files on that host, owner, repository, and branch:

```text
/<BUNDLE_GITHUB_REPO>/<BUNDLE_GITHUB_BRANCH>/<BUNDLE_GITHUB_DIR>/README.md
/<BUNDLE_GITHUB_REPO>/<BUNDLE_GITHUB_BRANCH>/<BUNDLE_GITHUB_DIR>/build-<number>.txt
```

With the current file, those paths are `/pyardley/Jenkins_HwF_POC/main/bundles/README.md` and `/pyardley/Jenkins_HwF_POC/main/bundles/build-<number>.txt`.

`<number>` is an integer of at least 1. `/script`, the Jenkins job API, another repository, a path that does not start with `/`, and any path containing `..` or `\` are refused before the request is sent. A 200 response whose content type is HTML is also refused.

## Tools

### `list_recent_builds`

| | |
| :--- | :--- |
| Argument | `limit`, integer, default 10, cap 20. A value below 1 uses the default. |
| GitHub | `GET /<owner>/<repo>/<branch>/<directory>/README.md` |

One line per row in that index, newest first:

```text
number=10 result=FAILURE timestamp=unknown failure_mode=missing_config
```

The published file has no Jenkins timestamp, so the field is `unknown`. An empty index returns `No builds published in the GitHub bundles directory.`

### `get_build`

| | |
| :--- | :--- |
| Argument | `build_number`, integer, at least 1 |
| GitHub | `GET /<owner>/<repo>/<branch>/<directory>/build-<number>.txt` |

The text lists the result, `FAILURE_MODE`, and any runtime flags from the bundle header. Duration, timestamp, culprits, `HWF_REF`, and the change set are not in the file. Those fields say `not recorded` or `not recorded in the GitHub bundle`. Do not fill them in from memory.

### `get_test_report`

| | |
| :--- | :--- |
| Argument | `build_number`, integer, at least 1 |
| GitHub | the same `bundles/build-<number>.txt`, section `Failing tests` |

Passed cases are not stored. Each failed line becomes:

```text
- <class>.<name> [FAILED]: <message>
```

Pass and skip counts are `unknown`. When a failed build recorded no test lines, the tool returns:

```text
build: 7
failed_cases: none
note: no test report. The Unit test and Feature test stages may not have run.
```

### `get_console_tail`

| | |
| :--- | :--- |
| Arguments | `build_number`, integer, at least 1. `lines`, integer, default 200, cap 500. |
| GitHub | the same bundle, the console section after the `---` marker |

The published file already keeps the last 300 console lines. The tool returns the last `lines` of that section:

```text
build: 10
lines: 187
---
<console text>
```

A feature-test log is longer than that. The failing scenario is in `get_test_report`. The stage footer and the `runtime_flags:` block are at the end of the log, so they remain inside the published tail.

## Redaction

Redaction runs on the finished tool text, including error text. The bundles are redacted before they are committed. The tool redacts again. A match is replaced with `[REDACTED]`, keeping a label such as `password=` or `postgres://hwf:` when the pattern has one.

The patterns cover the seeded decoy credential, the fixture token committed in the app's test env, AWS-shaped access-key ids, `Bearer` tokens, values assigned to password, API token, API key, API secret, `submission_token`, and `secret_key_base`, passwords inside Postgres, MySQL, and Redis URLs, and Jenkins-shaped tokens of `11` plus 32 hex characters.

## Errors

A refused path, an invalid repository setting, a non-integer build number, a network failure, or a GitHub status other than 200 is returned as `Error: ...` after redaction. The tool call itself still completes. A missing bundle is HTTP 404.

## Local Jenkins API

The diagnosis tools do not call Jenkins. `pipeline/scripts/publish_bundle.py` pushes the summary the job already wrote. It does not GET the job.

The Postman collection still reads the local controller. Those calls need a user with Overall/Read and Job/Read. `MCP_READER_PASSWORD` is only the Jenkins UI login. Postman sends `MCP_READER_USER` and `MCP_READER_API_TOKEN`.

| Setting | Value |
| :--- | :--- |
| Base URL inside Compose | `http://jenkins:8080` |
| Published on the host | `http://127.0.0.1:8081` |
| Auth | HTTP basic, user plus API token |
| Timeout | 120 seconds |

```text
GET /job/hwf-publicapp/api/json?tree=builds[number,result]{0,20}
GET /job/hwf-publicapp/<build>/api/json?tree=number,result,actions[parameters[name,value]]
GET /job/hwf-publicapp/<build>/testReport/api/json
GET /job/hwf-publicapp/<build>/consoleText
```

A missing test report is HTTP 404. The job's own summary records that as no failing tests. The console in that summary is the last 300 lines, redacted, in `bundles/build-<number>.txt`.
