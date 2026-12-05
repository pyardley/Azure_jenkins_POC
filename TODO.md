# To do

Open work after phase 2, 5 December 2026. Every task in `AZURE-POC-PLAN.md` is done. These items come from that plan, `SECURITY-AUDIT.md`, and the phase 2 run.

## Eval

- [ ] Reload the MCP servers and record chat answers for the six staff app builds on Azure (`HwF/staffapp` builds 1 to 6) in `eval/scorecard.md`, scored against `eval/answer-key.md`.
- [ ] Record the public app modes on Azure the same way. Only builds 1 and 2 are published there, so seed the other modes first.
- [ ] Try the same questions in Claude Code with `.mcp.json` and compare.

## MCP

- [ ] Fix the contradiction about `HWF_REF` and the change set. `INSTRUCTIONS` and the `get_build` docstring in `mcp-server/server.py` say they are not in the bundle, but `get_build` returns both. A model may report "not recorded" for a value it was given.
- [ ] Decide whether one MCP server should read both directories, taking the app as a tool argument, instead of two entries.

## Pipeline and repo

- [ ] `pipeline/scripts/test_publish_bundle.py` fails on Windows Python because of its temporary-file handling. It passes on Linux. Make it portable or document that it runs in a container.
- [ ] Delete the stale `jenkins/casc.yaml`. Nothing mounts it, and it still defines the old top-level `hwf-publicapp` job.
- [ ] Add the staff job path to `postman/hwf-jenkins-local.postman_environment.json`.
- [ ] Give `check_acceptance.py` and `check-reader.sh` a staff app variant.

## Security (from `SECURITY-AUDIT.md`)

- [ ] Finding 17: block IMDS from the build containers, and take the Key Vault role away from the identity that builds can reach. Do this before the Azure design carries real builds.
- [ ] Finding 21: give each agent its own secret volume.
- [ ] Swap `BUNDLE_GITHUB_TOKEN` for a fine-grained token limited to the summary repository, then revoke the old `gh` login.
- [ ] Add `.cursorignore`.
- [ ] Refresh the pins in `jenkins/plugins.txt`, both agent Dockerfiles, and `mcp-server/requirements.txt` on a schedule.
- [ ] Before any live rollout: move summaries to an HMCTS-owned store with retention, and get data protection sign-off.

## Possible later steps (out of scope for the POC)

- [ ] The real Entra Application Proxy, using the P1 trial and a private network connector on the VM.
- [ ] Kubernetes agents with workload identity on an AKS free-tier control plane. These would close findings 17 and 21.
- [ ] Option 7 (relay MCP) and option 14 (gateway that swaps the credential) from `LOG-ACCESS-OPTIONS.md`.
- [ ] Move Terraform state to a storage account with role-based access (finding 19).

## Housekeeping

- [ ] Stop the local stack when it is not needed: `docker compose down`. Use `down -v` only to discard the local builds.
- [ ] Keep the VM deallocated between demos: `az vm deallocate -g hwfpocpy-rg -n hwfpocpy-vm-swedencentral`.
