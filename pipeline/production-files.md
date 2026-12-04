# Production pipeline files

These are the files a live Help with Fees job needs to write `build-summary.txt` after a build. Copy them with this layout. `publish_bundle.py` loads `bundle-target.env` from the directory above `scripts/`.

```text
pipeline/bundle-target.env
pipeline/scripts/bundle-post.sh
pipeline/scripts/write_summary.py
pipeline/scripts/redact.py
pipeline/scripts/publish_bundle.py
```

The agent needs Python 3. The scripts use the standard library only. No extra packages.

## What each file does

| File | Role |
| :--- | :--- |
| `pipeline/scripts/bundle-post.sh` | The post step. Requires `BUILD_NUMBER` and `BUILD_RESULT`. Writes `build-summary.txt` in `WORKSPACE`, then publishes it. |
| `pipeline/scripts/write_summary.py` | Builds that summary from the job workspace. |
| `pipeline/scripts/redact.py` | Removes tokens and passwords from the summary. `write_summary.py` imports it from the same directory. |
| `pipeline/scripts/publish_bundle.py` | Pushes `build-summary.txt` and updates the bundle index when publishing is on. |
| `pipeline/bundle-target.env` | Sets `PUBLISH_FAILURE_BUNDLE`, `BUNDLE_GITHUB_REPO`, `BUNDLE_GITHUB_BRANCH`, and `BUNDLE_GITHUB_DIR`. |

`BUNDLE_GITHUB_TOKEN` is a Jenkins secret. It is not stored in `bundle-target.env`. Leave `PUBLISH_FAILURE_BUNDLE` false until that secret and the private repository are in place. With the flag false, the script keeps the summary as a Jenkins artifact and does not call GitHub.

The MCP reads a private repository with a separate `BUNDLE_GITHUB_READ_TOKEN` in its own environment. An empty value leaves the public repository on an anonymous request. That read token is not one of the files above.

## GitHub App as the writer

`hmcts-jenkins-d-to-i` can supply the credential that writes the summary. It cannot replace the private repository. A GitHub App has no files of its own. The [HMCTS Jenkins GitHub Apps runbook](https://hmcts.github.io/ops-runbooks/jenkins/jenkins-github-apps.html) says Jenkins already uses this app to scan the D–I organisation folder, which is how it discovers repositories such as `hwf-staffapp`. The result shown on a commit is a short status on that application repository, plus a link back to Jenkins. That status is not the summary.

`publish_bundle.py` writes with `Authorization: Bearer` to `PUT /repos/{owner}/{repo}/contents/{path}` on `api.github.com`. An installation token from the app can make that same call when the app has Contents write on the destination repository. The runbook does not record that permission. PlatOps have to confirm it, or grant it, before this replaces `BUNDLE_GITHUB_TOKEN`.

The files still land in a repository. For the staff app that directory is `HwF/staffapp`, set with `BUNDLE_GITHUB_DIR`. The MCP keeps using `BUNDLE_GITHUB_READ_TOKEN` to read them. The application repository is a poor destination, because every build would add a summary to the staff-app history.

## Post step

Run this on the agent, in the job workspace, after the tests have finished. Jenkins already sets `BUILD_NUMBER`. `WORKSPACE` defaults to the current directory.

```groovy
post {
    always {
        withCredentials([string(credentialsId: 'bundle-writer', variable: 'BUNDLE_GITHUB_TOKEN')]) {
            sh "export BUILD_RESULT='${currentBuild.currentResult}'; bash pipeline/scripts/bundle-post.sh"
        }
        archiveArtifacts artifacts: 'build-summary.txt'
    }
}
```

Bind the writer credential here only. Do not put it in the agent or folder environment, where every build, test, and dependency step can read it. `bundle-writer` should have Contents read and write on the summary repository and nothing else.

Set `BUNDLE_SCRIPT_DIR` if `bundle-post.sh` is not at `pipeline/scripts/bundle-post.sh` relative to the workspace.

## What the job already has

The five files above are enough for the post step to finish. The summary names a failure from records the build already left in the workspace:

- JUnit XML anywhere in the workspace. `tmp/test` is used when it contains a real suite.
- A git checkout, or `git-metadata.txt` with `revision`, `repository`, and `branch`.
- `pipeline-log.txt` for the last 300 console lines.
- Pod logs under `pods-logs-functional/` or `pods-logs-smoke/`.
- `stage-results.txt`, one `name|result|seconds` line per stage. The shared library does not write this file, so stage results stay "not recorded" until the pipeline does.
- `failure-mode.txt` or `.failure_env` when the job set them. A live job usually has neither.

A missing record is written as "not recorded". The script does not call Jenkins to fill the gap.
