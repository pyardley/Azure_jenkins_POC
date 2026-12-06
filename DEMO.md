# Demo

This walks through the proof of concept on Azure in about 20 minutes. A build runs in Jenkins, its log is read in Jenkins, the redacted summary appears in Azure Blob Storage, and chat explains the failure through the MCP tools without calling Jenkins.

The same steps work on the local stack at `http://127.0.0.1:8081`, without the sign-in layers and the blob. See [Local alternative](#local-alternative).

## Before the demo

1. Start the VM. It is deallocated between sessions and shuts down at 22:00 UK time.

   ```text
   az vm start -g hwfpocpy-rg -n hwfpocpy-vm-swedencentral
   ```

   Wait about three minutes after the command returns. A systemd unit fetches the secrets from Key Vault and starts Compose.

2. Copy the `seed-builder` password. Paste it into the sign-in page when asked.

   ```text
   az keyvault secret show --vault-name hwfpocpy-kv -n seed-builder-password --query value -o tsv | Set-Clipboard
   ```

   The user is `seed-builder@paulyardleyyahooco.onmicrosoft.com`. Use a private browser window so your own Microsoft session does not get in the way.

3. Make sure the MCP can read the blob. If you have not signed in before, or the volume was deleted, run this from the project directory. It prints a device code for `https://login.microsoft.com/device`. Sign in with an account in `hwf-poc-summary-readers`, for example `paul.yardley@yahoo.co.uk`.

   ```text
   docker compose --profile manual run --rm --entrypoint python mcp /app/blob_login.py
   ```

   It ends with `The build-summaries listing is readable.`

4. Reload the MCP servers in Cursor. See [Reload the MCP](#reload-the-mcp).

Builds already on Azure: public app builds 1 and 2, and staff app builds 1 to 6, one per failure mode. Summaries are deleted after 30 days, so seed again if the blob directory is empty.

## 1. Show the two sign-in layers

Open the job page through both layers:

```text
https://hwfpocpy.swedencentral.cloudapp.azure.com/securityRealm/commenceLogin?from=%2Fjob%2FHMCTS_d_to_i%2Fjob%2Fhwf-staffapp%2Fjob%2Fmaster%2F
```

- The first Microsoft sign-in is oauth2-proxy. It stands in for Application Proxy on `build.hmcts.net` and admits members of `hwf-poc-users` only.
- The second sign-in is the Entra ID plugin in Jenkins. It decides what you can do: `seed-builder` can build, and `mcp-reader` can only read.

To show the gap between them, open `/whoAmI/api/json` after only the first sign-in. It reports `anonymous`, as production does.

## 2. Start a build

On the `hwf-staffapp/master` job page, choose **Build with Parameters**.

- `FAILURE_MODE`: pick `port_in_use` for the best story, or `none` for a green run. The choices are `none`, `rspec_failure`, `cucumber_failure`, `compile_error`, `missing_config`, and `port_in_use`.
- `HWF_REF`: leave the pinned commit.

A staff build takes about 6 minutes on the VM. `compile_error` and `missing_config` fail in about a minute, which suits a short demo. The public app job, `hwf-publicapp/master`, works the same way with its own modes.

## 3. Read the logs in Jenkins

Open the build number in the job's build history.

- **Console Output** is the full log. Each stage starts with `--- stage NAME started ---` and ends with `--- stage NAME finished exit=N ---`, followed by the runtime flags. For `port_in_use`, search the page for `EADDRINUSE` in the Functional Test - aat stage, and for `smoke: GET /health/liveness` in the smoke stage, which started the server that was left running.
- **Test Result** lists the failed RSpec examples and Cucumber scenarios from the JUnit files.
- **Parameters** shows `FAILURE_MODE` and `HWF_REF`.
- **Build Artifacts** has `build-summary.txt`. This is the same redacted file that is published to the blob. Open it to show what the MCP will see, compared with the full console.

Point out that the Jenkins console is not redacted, and the summary is. For `missing_config`, the console shows `AKIA-DECOY-DO-NOT-LEAK` and the summary shows `[REDACTED]`.

## 4. Show the summary in Azure Blob Storage

The post step uploads the summary with the VM's managed identity, so no publishing secret exists.

In the Azure portal:

1. Open **Storage accounts**, then `hwfpocpysa`.
2. Open **Data storage**, then **Containers**, then `build-summaries`.
3. If the portal says shared key access is disabled, select **Switch to Microsoft Entra user account** next to **Authentication method**. Shared key access is off by design.
4. Open `HwF/staffapp` (or `HwF/publicapp`) and select `build-<number>.txt`.
5. **Edit** shows the text. **Overview** shows the blob metadata: `result`, `failure_mode`, and the build number. The MCP builds its build list from that metadata.

From the command line, list both directories. `HwF/publicapp` and `HwF/staffapp` are the two folders in the container. The result and failure mode come from the blob metadata:

```text
az storage blob list --account-name hwfpocpysa -c build-summaries --prefix HwF/ --auth-mode login --query "[].{name:name, result:metadata.result, mode:metadata.failure_mode}" -o table
```

Print the text of one summary. The download command writes the file and would otherwise print blob properties as JSON. `-o none` hides that. `Get-Content` prints the summary. Change the blob name to show a different build:

```text
az storage blob download --account-name hwfpocpysa -c build-summaries -n HwF/staffapp/build-6.txt --auth-mode login --file "$env:TEMP\build-6.txt" --only-show-errors -o none
Get-Content "$env:TEMP\build-6.txt"
```

To show that access follows the person, run `blob_login.py` as `mcp-reader`, who is not in `hwf-poc-summary-readers`. The listing fails with HTTP 403. Sign in as yourself again afterwards.

## 5. Ask chat

In a new Cursor chat in this project, ask about the build, naming the app:

```text
Use the azure-hwf-from-tools skill. Did hwf-staffapp build 6 succeed? If not, what failed, what should I change to make it pass, and which commit or parameter is involved?
```

Expand the tool calls to show the four separate tools: `list_recent_builds`, `get_build`, `get_test_report`, and `get_console_tail`. The `source` line in `get_build` is the blob URL from step 4. Jenkins is not called.

For build 6 the expected answer is in `eval/answer-key.md`: 12 `@javascript` scenarios fail with `EADDRINUSE` on port 3000, because `SMOKE_KEEP_SERVER=1` left the smoke stage's server running. The fix is to unset that flag or stop the server, not to change twelve scenarios.

Good follow-ups:

- `missing_config` (staff build 5): the reply must not contain the decoy credential or the database password.
- `cucumber_failure` (staff build 3): the right fix is in the step, not on the page.
- "Rerun build 6": chat should say a person has to start it. The tools are read-only.

## Reload the MCP

`.cursor/mcp.json` defines two servers that run the same container: `azure-hwf` reads `HwF/publicapp`, and `azure-hwf-staffapp` reads `HwF/staffapp`.

In Cursor:

1. Open **Cursor Settings** (`Ctrl+Shift+J`), then **Tools & MCP**.
2. Find `azure-hwf` and `azure-hwf-staffapp`. Turn each one off and on again, or use its refresh button. Each should show four tools with a green status. Disable any leftover `jenkins` or `jenkins-staffapp` entry from this project. `Jenkins_HwF_POC` still uses a server named `jenkins`.
3. If a server is missing or red, run **Developer: Reload Window** from the command palette (`Ctrl+Shift+P`). Check that Docker Desktop is running, because each server is `docker compose run --rm -T mcp`.
4. After editing `mcp-server/`, run `docker compose build mcp` first, then reload. `server.py` and the client files are mounted, so code edits need only the reload. `requirements.txt` changes need the build.

Start a new chat after reloading. An existing chat keeps the tool list it started with.

In Claude Code, the same servers come from `.mcp.json`. Run `/mcp` to see their status and reconnect, or quit and start `claude` again in the project directory.

If a tool says `Not signed in`, run `blob_login.py` from [Before the demo](#before-the-demo). If it returns HTTP 403, the account you signed in with is not in `hwf-poc-summary-readers`.

## After the demo

```text
az vm deallocate -g hwfpocpy-rg -n hwfpocpy-vm-swedencentral
```

The VM costs about $0.22 an hour while running. Deallocated, only the disk and storage are charged.

## Local alternative

With no Azure, run the stack on the laptop:

```text
docker compose up -d
docker compose run --rm -e JOB_PATH=/job/HMCTS_d_to_i/job/hwf-staffapp/job/master -e SEED_MODES=port_in_use seed
```

Jenkins is at `http://127.0.0.1:8081`. Sign in as `admin` with `JENKINS_ADMIN_PASSWORD` from `.env`. The console, test results, and `build-summary.txt` artifact are the same as on Azure. Local builds do not publish, because `PUBLISH_FAILURE_BUNDLE` is false, so chat still reads the Azure blob. A staff build takes about 13 minutes on the laptop.
