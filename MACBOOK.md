# Claude on the MacBook, reading the Azure instance

Claude Code in this project reads the same Azure blob store as the Windows PC: storage account `hwfpocpysa`, container `build-summaries`. Public-app summaries are in `HwF/publicapp`. Staff-app summaries are in `HwF/staffapp`. The VM does not have to be running. Jenkins is not called.

`Jenkins_HwF_POC` can stay on the Mac beside this checkout. The two projects no longer share a skill name or an MCP server name.

| | This project | `Jenkins_HwF_POC` |
| :--- | :--- | :--- |
| Start Claude in | this directory | that project's directory |
| MCP servers | `azure-hwf`, `azure-hwf-staffapp` | `jenkins` |
| Skill | `/azure-hwf-from-tools` | `/jenkins-from-tools` |
| Compose project | `azure-jenkins-poc` | `jenkins-hwf-poc` |
| What chat reads | the Azure blob container | that project's own store |

`azure-hwf` is the public app. `azure-hwf-staffapp` is the staff app. Build numbers start at 1 on each job, so public-app build 2 is not staff-app build 2.

## 1. Clone this repo

On the Mac, put it next to `Jenkins_HwF_POC`, not inside it:

```bash
cd ~/Projects
git clone https://github.com/pyardley/Azure_jenkins_POC.git Azure_Jenkins_POC
cd Azure_Jenkins_POC
```

Do not copy `.env` from the Windows PC. Do not copy `pipeline/github-app/`. That key is for the GitHub store, and this path uses Azure.

Compose still reads the Jenkins passwords in `compose.yaml` when you build only the MCP image. Create a local `.env` so those checks pass. The values are random passwords for a Jenkins controller you are not starting. They are not the Azure secrets.

```bash
python3 jenkins/generate_env.py
```

## 2. Docker Desktop

Install Docker Desktop for Mac if it is not already there, and wait until the engine is running.

```bash
docker version
```

## 3. Build the MCP image

From this project's root, after `python3 jenkins/generate_env.py`:

```bash
docker compose build mcp
```

This image is only the reader. It does not start Jenkins, the agents, or Postgres.

## 4. Sign in once

```bash
docker compose --profile manual run --rm --entrypoint python mcp /app/blob_login.py
```

The command prints a device code. Open `https://login.microsoft.com/device` and sign in as `paul.yardley@yahoo.co.uk`. That account is the member of `hwf-poc-summary-readers`, so it can read `build-summaries` and nothing else the MCP app is allowed to ask for.

The cache is the `mcp_auth` volume of compose project `azure-jenkins-poc`. It is not the volume used by `Jenkins_HwF_POC`. Delete this project's volume to sign out:

```bash
docker volume rm azure-jenkins-poc_mcp_auth
```

## List and view the summaries

These commands use the Azure CLI, signed in as `paul.yardley@yahoo.co.uk`. That is separate from the device-code sign-in above. If `az` is not signed in to this tenant yet:

```bash
az login --tenant 40ca3008-86ad-44cf-9e3b-17fba15e3d43
```

List both directories. `HwF/publicapp` and `HwF/staffapp` are the two folders in container `build-summaries`. The result and failure mode come from the blob metadata:

```bash
az storage blob list --account-name hwfpocpysa -c build-summaries --prefix HwF/ --auth-mode login --query "[].{name:name, result:metadata.result, mode:metadata.failure_mode}" -o table
```

Print the text of one summary. The download writes the file. `-o none` hides the blob properties, which are JSON and are not the summary. Change the blob name to show a different build:

```bash
az storage blob download --account-name hwfpocpysa -c build-summaries -n HwF/staffapp/build-6.txt --auth-mode login --file "$TMPDIR/build-6.txt" --only-show-errors -o none
cat "$TMPDIR/build-6.txt"
```

In the Azure portal the same files are under **Storage accounts**, `hwfpocpysa`, **Containers**, `build-summaries`, then `HwF/staffapp` or `HwF/publicapp`. If the portal says shared key access is disabled, select **Switch to Microsoft Entra user account**. **Edit** shows the text. **Overview** shows `result` and `failure_mode`.

## 5. Start Claude Code in this directory

```bash
cd ~/Projects/Azure_Jenkins_POC
claude
```

Trust the folder. Approve both servers from `.mcp.json`: `azure-hwf` and `azure-hwf-staffapp`. Then:

```text
/mcp
```

Both should be connected. If `/azure-hwf-from-tools` is missing, run `/reload-skills` or quit and start `claude` again from this directory.

The desktop app uses the same files when this folder is the open project. Approving a server named `jenkins` here would be the other project. This folder does not define that server.

## 6. Ask

Public app, build 8:

```text
/azure-hwf-from-tools 8
```

Staff app, build 6. Name the app, or the skill uses the public server:

```text
/azure-hwf-from-tools staff app build 6
```

The published public builds are 2 (`missing_config`) and 3 to 8 (`none`, `rspec_failure`, `cucumber_failure`, `compile_error`, `buried_error`, `flaky`). The published staff builds are 1 to 6. The questions are in `eval/questions.md`. Leave `eval/answer-key.md` unread during the session.

The skill may call only `list_recent_builds`, `get_build`, `get_test_report`, and `get_console_tail`. It must not edit the repo or open the store with `curl` or `docker`.

## If the tools fail

- Docker Desktop is running, and `claude` was started in this directory.
- `/mcp` lists `azure-hwf` and `azure-hwf-staffapp` as connected. `Not signed in` means step 4 has not been done on this Mac, or the volume was removed.
- HTTP 403 means the device-code sign-in was a different account. Sign in again as `paul.yardley@yahoo.co.uk`.
- A build that is not in the list has not been published. Publishing needs the VM. Starting and stopping it is in [DEMO.md](DEMO.md). Reading the builds already there does not.

The Jenkins site, when the VM is running, is `https://hwfpocpy.swedencentral.cloudapp.azure.com/`. Chat does not use that site. It reads the blob container.
