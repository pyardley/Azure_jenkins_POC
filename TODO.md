# To do

Open work after phase 2, 5 December 2026. Every task in `AZURE-POC-PLAN.md` is done. These items come from that plan, `SECURITY-AUDIT.md`, and the phase 2 run.

## Eval

- [x] Record chat answers for the six staff app builds on Azure (`HwF/staffapp` builds 1 to 6) in `eval/scorecard.md`, scored against `eval/answer-key.md`. The MCP device-code cache was rejected, so the rows use the same formatters on the published blobs. Reloading Cursor's MCP toggle is still a click in the editor.
- [x] Record the public app modes on Azure the same way. Seeded the missing modes. Builds are in `eval/scorecard.md`: 3 none, 4 rspec, 5 cucumber, 6 compile, 7 buried, 8 flaky, and the existing build 2 missing_config.
- [ ] Try the same questions in Claude Code with `.mcp.json` and compare. Claude Code 2.1.283 is installed. `claude -p` stopped with `OAuth session expired and could not be refreshed`, so there is no comparison yet. Sign in with `claude`, then rerun the staff questions.

## MCP

- [x] Fix the contradiction about `HWF_REF` and the change set. `INSTRUCTIONS` and the `get_build` docstring now say a recorded revision is the pinned tree.
- [x] Keep two MCP entries. Each job numbers builds from 1, so one server would mix the two apps. Recorded in the staff-app section of `README.md`.

## Pipeline and repo

- [x] `pipeline/scripts/test_publish_bundle.py` closes its temp file before the subprocess, ignores ambient `BUNDLE_*` variables, and passes on Windows Python.
- [x] Delete the stale `jenkins/casc.yaml`. References now point at `jenkins/casc/`.
- [x] Add the staff job path to `postman/hwf-jenkins-local.postman_environment.json` as `staffJobPath`.
- [x] `check_acceptance.py --app staffapp` and `CHECK_APP=staffapp` on `check-reader.sh`.

## Security (from `SECURITY-AUDIT.md`)

- [x] Finding 17: agent entrypoints reject `169.254.169.254`, and the post step posts to a publisher that is the only container allowed to reach IMDS. Build containers cannot use the VM identity, so they cannot read Key Vault. The host boot unit still can. Not deployed to the VM yet.
- [x] Finding 21: `agent_secret_hwf` and `agent_secret_staff` are separate volumes.
- [ ] Swap `BUNDLE_GITHUB_TOKEN` for a fine-grained token limited to the summary repository, then revoke the old `gh` login. The active `gh` login for `pyardley` still has `repo` and `workflow`. Creating the replacement and revoking it has to happen in GitHub settings, or this PC loses `gh`.
- [x] Add `.cursorignore` for `.env`, Terraform state and tfvars, and the GitHub App key.
- [x] `.github/dependabot.yml` opens a monthly pull request for the Dockerfiles and `mcp-server/requirements.txt`. Review `jenkins/plugins.txt` in that pass. Pins were not bumped in the working images.
- [ ] Before any live rollout: move summaries to an HMCTS-owned store with retention, and get data protection sign-off.

## Possible later steps (out of scope for the POC)

- [ ] The real Entra Application Proxy, using the P1 trial and a private network connector on the VM.
- [ ] Kubernetes agents with workload identity on an AKS free-tier control plane. These would close findings 17 and 21.
- [ ] Option 7 (relay MCP) and option 14 (gateway that swaps the credential) from `LOG-ACCESS-OPTIONS.md`.
- [ ] Move Terraform state to a storage account with role-based access (finding 19).

## Housekeeping

- [x] Stop the local stack when it is not needed: `docker compose down`. Volumes were kept.
- [x] Keep the VM deallocated between demos. `hwfpocpy-vm-swedencentral` was started for the public-app seed and is deallocated again.
