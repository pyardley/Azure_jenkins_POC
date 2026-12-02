# Jenkins API used by the MCP tools

The MCP server exposes four read-only tools. Each one is a GET to the Jenkins remote API for the job `hwf-publicapp`. The server does not start, stop, or configure a build, and it has no `get_failure_bundle`.

The client is `mcp-server/jenkins_client.py`. The tools are `mcp-server/server.py`. Every string returned to the model passes through `pipeline/scripts/redact.py` first.

## Connection

| Setting | Value |
| :--- | :--- |
| Base URL inside Compose | `http://jenkins:8080` |
| Published on the host | `http://127.0.0.1:8081` |
| User | `JENKINS_USER`, from `MCP_READER_USER` in `.env`. The default is `mcp-reader`. |
| Credential | `JENKINS_API_TOKEN`, taken from `MCP_READER_API_TOKEN` in `.env` |
| Auth | HTTP basic, user plus API token |
| Timeout | 120 seconds |
| Redirects | not followed |

`MCP_READER_PASSWORD` is the Jenkins UI login for the local user `mcp-reader`. The client does not send it. On this controller that user has Overall/Read and Job/Read on `hwf-publicapp`. A POST that would start a build returns 403.

## An existing Jenkins server

Point the same client at a controller that is already running. The username does not have to be `mcp-reader`, and the token in `.env.example` belongs only to this disposable controller.

1. Choose a user that already exists and set `MCP_READER_USER` in `.env` to that id. Compose passes it to the client as `JENKINS_USER`.
2. Create an API token for that user in Jenkins, under the user's Security settings. Set `MCP_READER_API_TOKEN` in `.env` to the value Jenkins shows once.
3. Give that user Overall/Read, and Job/Read on the one job. Job/Build is not used. The four tools GET the job, one build, its test report, and its console.
4. Set `JENKINS_JOB` to the job name and `JENKINS_URL` to a base URL the MCP process can reach. The client requests `/job/<name>/...`. A job inside a folder, or a branch of a multibranch project, does not match that path.

The test-report call needs the JUnit plugin on that controller. Build JSON and console text come from Jenkins itself. These calls are GETs, so a CSRF crumb is not required. The client still requires a user and a token when anonymous read is enabled.

## Allowed paths

A path is refused unless it matches one of these:

```text
/job/hwf-publicapp/api/json
/job/hwf-publicapp/<build>/api/json
/job/hwf-publicapp/<build>/testReport/api/json
/job/hwf-publicapp/<build>/consoleText
```

`<build>` is a positive integer. `/script`, the credentials store, another job, a path that does not start with `/`, and any path containing `..` or `\` are refused before the request is sent. A 200 response whose content type is HTML is also refused.

## Tools

### `list_recent_builds`

| | |
| :--- | :--- |
| Argument | `limit`, integer, default 10, cap 20. A value below 1 uses the default. |
| Jenkins | `GET /job/hwf-publicapp/api/json` |
| `tree` | `builds[number,result,timestamp,actions[parameters[name,value]]]{0,<limit>}` |

One line per build, newest first:

```text
number=10 result=FAILURE timestamp=2026-12-01T10:49:03Z failure_mode=missing_config
```

`result` is `RUNNING` when Jenkins has not set one. `failure_mode` is the `FAILURE_MODE` build parameter, or `unknown`. An empty build list returns `No builds for hwf-publicapp.`

### `get_build`

| | |
| :--- | :--- |
| Argument | `build_number`, integer, at least 1 |
| Jenkins | `GET /job/hwf-publicapp/<build>/api/json` |
| `tree` | `number,result,duration,timestamp,building,actions[parameters[name,value]],changeSets[items[msg,commitId]],culprits[fullName]` |

The text lists result, whether the build is still running, duration in milliseconds, timestamp, every build parameter, culprits, and change-set messages. No recorded change set is returned as `change_set:` then `- empty`. That empty list is a real answer: these builds copy a pinned tree, so Jenkins has no commit to blame. `HWF_REF` is that pin.

### `get_test_report`

| | |
| :--- | :--- |
| Argument | `build_number`, integer, at least 1 |
| Jenkins | `GET /job/hwf-publicapp/<build>/testReport/api/json` |

The text starts with pass, fail, and skip counts, then one block per case whose status is not `PASSED`, `SKIPPED`, or `FIXED`:

```text
- <className>.<name> [FAILED]: <message>
  frame: <ruby frame>
```

Jenkins often puts a short `failed <scenario>` string in `errorDetails` and the real expectation in `errorStackTrace` after `Message:`. When `errorDetails` is empty or starts with `failed `, the tool uses that message and stops at the first `./`, `features/`, or `spec/` frame. Otherwise it uses `errorDetails`.

Up to five Ruby frames are kept. A frame must contain `.rb` and one of `app/`, `features/`, `spec/`, or `config/`. Each message is clipped at 900 characters and each frame at 300.

HTTP 404, which happens when the Build stage fails before any JUnit file is published, becomes:

```text
build: 7
failed_cases: none
note: no test report. The Unit test and Feature test stages may not have run.
```

### `get_console_tail`

| | |
| :--- | :--- |
| Arguments | `build_number`, integer, at least 1. `lines`, integer, default 200, cap 500. |
| Jenkins | `GET /job/hwf-publicapp/<build>/consoleText` |

This endpoint is plain text, not JSON. The client keeps the last 8 MB of the body, strips ANSI colour and hidden console spans, then returns the last `lines` lines:

```text
build: 10
lines: 187
---
<console text>
```

A feature-test log is longer than 500 lines. The failing scenario is in `get_test_report`. The stage footer `--- stage NAME finished exit=N ---` and the `runtime_flags:` block are at the end of the log, so they remain inside a short tail.

## Redaction

Redaction runs on the finished tool text, including error text. A match is replaced with `[REDACTED]`, keeping a label such as `password=` or `postgres://hwf:` when the pattern has one.

The patterns cover the seeded decoy credential, the fixture token committed in the app's test env, AWS-shaped access-key ids, `Bearer` tokens, values assigned to password, API token, API key, API secret, `submission_token`, and `secret_key_base`, passwords inside Postgres, MySQL, and Redis URLs, and Jenkins-shaped tokens of `11` plus 32 hex characters.

## Errors

A refused path, a missing connection setting, a non-integer build number, a network failure, or a Jenkins status other than 200 is returned as `Error: ...` after redaction. The tool call itself still completes. The 404 from a missing test report is the only HTTP error turned into the `failed_cases: none` note.
