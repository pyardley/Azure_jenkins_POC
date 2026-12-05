# Azure Jenkins proof of concept with Entra ID and Blob Storage summaries

Move the local Jenkins proof of concept onto a low-cost Azure VM. Put two Microsoft Entra ID sign-in layers in front of it, as `build.hmcts.net` has. Publish redacted build summaries to Azure Blob Storage, which is option 2 in `LOG-ACCESS-OPTIONS.md`. The public app comes first. The staff app follows so that the job matches production build 39.

Relative file links in this plan point into the existing repository at `C:\Users\PaulYardley\Projects\Jenkins_HwF_POC`.

## Tasks

- [x] Write `infra/terraform`: VM, network, storage account, container, lifecycle rule, Key Vault, budget, Entra app registration, groups, role assignments
- [x] Write `infra/cloud-init.yaml` to install Docker, fetch Key Vault secrets with the managed identity, and start Compose
- [x] Add `compose.azure.yaml` and `deploy/Caddyfile` with Caddy and oauth2-proxy (entra-id provider, no identity passed to Jenkins)
- [x] Split `casc.yaml` into common, local, and Entra security files; add the `azure-ad` plugin; create the `HMCTS_d_to_i/hwf-publicapp/master` job path
- [x] Add `JOB_PATH` to `seed.sh`, `check-reader.sh`, and the Postman environment
- [x] Add the azure-blob backend to `publish_bundle.py` (standard library, IMDS token, blob metadata) and update `bundle-target.env` and the Jenkinsfile post step
- [x] Add `mcp-server/blob_client.py`, choose the client in `server.py`, add `azure-identity`, and write `test_blob_paths.py`
- [x] Run the six phase 1 acceptance checks, including the whoAmI anonymous test and the shared key refusal
- [x] Phase 2: staff app agent image, Postgres service, per-app `ci.sh`, staff failure modes including `port_in_use`, job `HMCTS_d_to_i/hwf-staffapp/master`
- [x] Update `README.md`, `LOG-ACCESS-OPTIONS.md`, and `SECURITY-AUDIT.md` (phase 1, then the staff app in phase 2)

## Goal

Build a Jenkins setup in Azure that behaves like [hwf-staffapp master build 39](https://build.hmcts.net/job/HMCTS_d_to_i/job/hwf-staffapp/job/master/39/) in four ways:

- **Job path.** The job lives at `/job/HMCTS_d_to_i/job/<app>/job/master/`.
- **Stages.** The stage names are the staff app master stages that [pipeline/Jenkinsfile](pipeline/Jenkinsfile) already uses.
- **Two Entra layers.** A Microsoft sign-in is required before any request reaches Jenkins. Jenkins then signs people in separately through its Entra ID plugin and grants permissions by Entra group.
- **Option 2.** The post step uploads the redacted `build-summary.txt` to a blob container. The writer is a managed identity. The MCP reads with the developer's own Entra sign-in. A lifecycle rule deletes old summaries, and shared key access is off.

Decisions already made:

- **Order.** The public app moves to Azure first, in phase 1. The staff app follows in phase 2.
- **Subscription and tenant.** Build in a personal subscription and tenant. Terraform variables let the same code move to an HMCTS sandbox later.
- **Front sign-in layer.** Use `oauth2-proxy`, which costs nothing, in place of the Entra application proxy. The application proxy needs Entra ID P1.

## Architecture

```mermaid
flowchart LR
  Dev["Developer browser"] -->|"HTTPS 443"| Caddy
  subgraph vm [Azure VM, Docker Compose]
    Caddy["Caddy, Let's Encrypt TLS"] --> OAuth2Proxy["oauth2-proxy, layer 1"]
    OAuth2Proxy --> Jenkins["Jenkins controller, Entra ID plugin, layer 2"]
    Agent["Ruby agent"] -->|"internal network"| Jenkins
    Agent -->|"IMDS token"| MI["VM managed identity"]
  end
  OAuth2Proxy -.->|"OIDC"| Entra["Entra ID Free tenant"]
  Jenkins -.->|"OIDC and group lookup"| Entra
  MI -->|"Storage Blob Data Contributor"| Blob["Blob container build-summaries"]
  MCP["Local MCP server"] -->|"user token, Storage Blob Data Reader"| Blob
  MCP --> Claude["Cursor or Claude Code"]
```

As in production, layer 1 passes no identity to Jenkins. After the first sign-in, `/whoAmI/api/json` should still report `anonymous`. That repeats the test in [LOG-ACCESS-OPTIONS.md](LOG-ACCESS-OPTIONS.md).

## Free and low-cost choices in Azure

Prices are UK South US dollar list prices, checked 4 December 2026.

- **Entra ID Free: $0.** App registrations, security groups, the Microsoft Graph group lookup, and Azure role assignments to groups all work on the free tier. Not available: the application proxy, which needs P1 at about $6 per user per month or the 30-day trial; Conditional Access; and assigning groups to an enterprise app.
- **Layer 1 stand-in: $0.** `oauth2-proxy` with its `entra-id` provider, behind Caddy, which gets a free Let's Encrypt certificate. The VM's free DNS label `<name>.uksouth.cloudapp.azure.com` serves as the hostname.
- **Compute: about $0.04 an hour.** One D4s v5 Spot VM (4 vCPU, 16 GB) that deallocates when evicted, with a free auto-shutdown schedule. 40 build-hours a month cost about $1.65. An on-demand VM is about $0.22 an hour if Spot is evicted too often.
  - The free 12-month VMs (B2ats v2 and B2pts v2) have 1 GB of memory. That is too small for the Ruby, Chromium, and Cucumber agent. They could host only a controller, so they are not used.
  - Container Apps was considered and rejected. Its free grant is 180,000 vCPU-seconds a month, and an always-on controller uses more than that. Jenkins home on Azure Files (SMB) is also known to have locking problems.
- **Fixed costs while stopped: about $9 a month.** A 64 GiB Standard SSD OS disk is about $5. A static Standard public IP is about $3.65.
- **Blob Storage: under $0.10 a month.** Hot LRS costs $0.019 per GB per month, and summaries are about 25 KB each. Lifecycle rules cost nothing. A private endpoint (about $7 a month) is left out. The account uses its public endpoint with role-based access only.
- **Key Vault Standard: pennies.** It holds the Entra client secret, the `oauth2-proxy` cookie secret, and a break-glass admin password. The VM reads them at boot with its managed identity, so no secret goes in cloud-init.
- **Cost Management budget: $0.** Set an alert at $20.

**Estimated total:** about $10 to $12 a month with the VM stopped between sessions. A new Azure free account's $200 credit covers the first 30 days.

## Phase 1: the public app on Azure

### 1. Infrastructure as code

Use Terraform in a new `infra/terraform/` folder. HMCTS uses Terraform, and the `azuread` provider can create the Entra objects in the same run.

- **`azurerm` resources:**
  - Resource group, virtual network, and a network security group that opens 80 and 443. SSH is closed; use `az vm run-command` instead.
  - Spot VM with a system-assigned identity, a public IP, and a DNS label.
  - Storage account with `shared_access_key_enabled = false`, `allow_nested_items_to_be_public = false`, and TLS 1.2.
  - Container `build-summaries`, with a lifecycle rule that deletes blobs under `HwF/` after 30 days (a variable).
  - Key Vault in role-based access mode.
  - Budget.
- **`azuread` resources:**
  - One app registration, `hwf-jenkins-poc`, with redirect URIs for both `oauth2-proxy` (`/oauth2/callback`) and Jenkins (`/securityRealm/finishLogin`). Production signs users in at both layers with one app registration (`jenkins-app-proxy-app-id`), so this does too.
  - The `groups` claim, and the `GroupMember.Read.All` and `User.ReadBasic.All` application permissions with admin consent. `User.ReadBasic.All` is needed because an API-token request makes the plugin look the user up in Graph by object ID. Delegated `openid`, `profile`, and `email`; remove `offline_access` and `User.Read`, which the plugin README says cause a consent prompt on every sign-in.
  - Groups `hwf-poc-users`, `hwf-poc-admins`, `hwf-poc-developers`, and `hwf-poc-summary-readers`. `hwf-poc-users` is the layer 1 group: oauth2-proxy admits its members, as the application proxy admits the tenant in production. Jenkins then decides what each one can do. Its members are the deployer, `seed-builder`, and `mcp-reader`.
- **Role assignments:**
  - The VM identity gets Storage Blob Data Contributor, scoped to the container.
  - `hwf-poc-summary-readers` gets Storage Blob Data Reader, scoped to the container.
  - The VM identity gets Key Vault Secrets User.
- **Portability:** `variables.tf` takes `tenant_id`, `subscription_id`, `location`, `name_prefix`, and `use_spot`.

Add `infra/cloud-init.yaml`. It installs Docker, clones the repository, fetches the secrets from Key Vault into `.env` using an IMDS token, and runs `docker compose -f compose.yaml -f compose.azure.yaml up -d`.

**Status, 5 December 2026.** Applied to the personal subscription in Sweden Central (52 resources). Decisions taken:

- `use_spot = false`. The free trial allows 3 Spot vCPUs and 4 regular vCPUs per region, so a D4s v5 fits only as on-demand.
- `location = "swedencentral"`. UK South refuses every 4 vCPU, 16 GB size to this free trial subscription (`NotAvailableForSubscription`), including D4s v5. Sweden Central offers D4s v5 with the same quota. UK West offers only v7 sizes, which need NVMe disks.
- Prefix `hwfpocpy`: `hwfpocpy.swedencentral.cloudapp.azure.com`, storage account `hwfpocpysa`, Key Vault `hwfpocpy-kv`, VM `hwfpocpy-vm-swedencentral`. The VM name includes the region, because Entra keeps a failed VM's managed identity with its region and refuses the same name elsewhere.
- Register `Microsoft.DevTestLab` before applying, for the auto-shutdown schedule.
- Terraform also creates the `seed-builder` and `mcp-reader` users and generates every secret: the client secret, the cookie secret, the break-glass admin password, the test users' passwords, and both Jenkins API tokens. All of them go to Key Vault, and all of them are in the local state file, which is gitignored.
- The person who runs Terraform is put in all four groups.
- A systemd unit, not cloud-init alone, fetches the secrets and starts Compose, so the stack comes back after the daily auto-shutdown. The `.env` it writes also carries `PUBLIC_FQDN`, `OAUTH2_PROXY_COOKIE_SECRET`, `BUNDLE_BLOB_ACCOUNT`, and `BUNDLE_BLOB_CONTAINER` for the later tasks.
- Apply after `compose.azure.yaml` exists. Until then the unit fails on the VM, and the VM costs about $0.22 an hour while it runs.

### 2. Compose and the two sign-in layers

- **New `compose.azure.yaml`:**
  - Adds `caddy` (ports 80 and 443) and `oauth2-proxy`.
  - Removes the controller's `127.0.0.1:8081` port mapping, so the only way in is through Caddy and `oauth2-proxy`.
  - `oauth2-proxy` uses `--provider=entra-id`, `--allowed-group=<users group id>` (`ENTRA_USERS_GROUP_ID` in `.env`), and `--pass-authorization-header=false`, so Jenkins gets no identity from it.
  - The agent and seed containers still reach `http://jenkins:8080` on the internal network. That mirrors production agents inside the cluster.
- **New `deploy/Caddyfile`:** a reverse proxy to `oauth2-proxy`.

### 3. Jenkins: Entra ID plugin and production job path

- **[jenkins/plugins.txt](jenkins/plugins.txt):** add the pinned `azure-ad` plugin and its dependencies, plus `cloudbees-folder`, which is already present.
- **Split [jenkins/casc.yaml](jenkins/casc.yaml)** into a folder that `CASC_JENKINS_CONFIG` points at:
  - `casc/common.yaml` holds the credentials and jobs.
  - `casc/security-local.yaml` holds today's local users, for the laptop.
  - `casc/security-entra.yaml` holds the Entra settings. Compose mounts one of the two security files.
- **Entra security settings,** matching production's `jenkins.yaml` in hmcts/cnp-flux-config:
  - `securityRealm: azure` with `clientId`, `clientSecret`, and `tenant` taken from the environment.
  - `authorizationStrategy: azureAdMatrix`.
  - Anonymous gets `Job/Discover`.
  - `hwf-poc-developers` gets `Overall/Read`, `Job/Read`, `Job/Build`, `Job/Cancel`, `Job/Workspace`, and `Run/Update`.
  - `hwf-poc-admins` gets `Overall/Administer`.
- **Job path:** use the folder `HMCTS_d_to_i`, then the folder `hwf-publicapp`, then the pipeline job `master`. The URL then has the same shape as production without needing a multibranch scan.
- **Scripts:** add a `JOB_PATH` variable to [jenkins/seed.sh](jenkins/seed.sh), [jenkins/check-reader.sh](jenkins/check-reader.sh), and the Postman environment, in place of the hard-coded `/job/hwf-publicapp`.
- **API users:** `seed-builder` and `mcp-reader` become Entra test users in the personal tenant. Their Jenkins API tokens still work, because API tokens do not depend on the security realm.
  - The plugin uses the Entra object ID as the Jenkins user ID, so `SEED_USER` and `MCP_READER_USER` are object IDs on Azure. `init.groovy` creates those user records and installs the tokens.
  - `seed-builder` goes in `hwf-poc-users` and `hwf-poc-developers`. `mcp-reader` goes in `hwf-poc-users` only, so it passes oauth2-proxy but has no Jenkins group grant. `security-entra.yaml` grants its object ID `Overall/Read` and `Job/Read` only, so `check-reader.sh` still sees a 403 on build.
  - Terraform outputs and Key Vault must supply `JENKINS_PUBLIC_URL`, `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID`, `ENTRA_CLIENT_SECRET`, `ENTRA_ADMINS_GROUP_ID`, `ENTRA_DEVELOPERS_GROUP_ID`, `MCP_READER_USER`, and `SEED_USER`.
- **Done, 4 December 2026.** Locally, the reader check passed at the new path and a seeded `compile_error` build failed as expected. With `security-entra.yaml` and dummy tenant values, the controller started, `/whoAmI/api/json` reported `anonymous`, sign-in redirected to `login.microsoftonline.com` with `/securityRealm/finishLogin`, and the saved matrix held the group grants by object ID.

### 4. Writer: publish to Blob Storage (option 2)

- **[pipeline/bundle-target.env](pipeline/bundle-target.env):** add `BUNDLE_STORE=github|azure-blob`, `BUNDLE_BLOB_ACCOUNT`, `BUNDLE_BLOB_CONTAINER`, and `BUNDLE_BLOB_DIR` (`HwF/publicapp`).
- **[pipeline/scripts/publish_bundle.py](pipeline/scripts/publish_bundle.py):** add a blob backend that uses the standard library only, as [pipeline/production-files.md](pipeline/production-files.md) requires.
  - Get a token from IMDS: `GET http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://storage.azure.com/` with the header `Metadata: true`.
  - Upload with `PUT https://<account>.blob.core.windows.net/<container>/<dir>/build-<n>.txt`, sending `x-ms-blob-type: BlockBlob`, `x-ms-version`, `Authorization: Bearer`, and the metadata headers `x-ms-meta-result` and `x-ms-meta-failure_mode`.
  - Metadata replaces the README index, so concurrent builds cannot race to update it.
- **[pipeline/Jenkinsfile](pipeline/Jenkinsfile):** bind `bundle-writer` only when the store is `github`. The blob store needs no Jenkins credential.
- **Known gap:** the managed identity belongs to the VM, so any build step can reach IMDS. In production the identity would be a workload identity on the agent pod. Record this in [SECURITY-AUDIT.md](SECURITY-AUDIT.md).

### 5. Reader: MCP reads blobs with the user's sign-in

- **New `mcp-server/blob_client.py`,** with the same interface as `GitHubClient`: `get_text(name)` and `source(name)`.
  - Use the same file allow-list as [mcp-server/github_client.py](mcp-server/github_client.py): `README.md` and `build-<n>.txt` only.
  - `get_text("README.md")` builds the index table from List Blobs (prefix plus metadata). [mcp-server/server.py](mcp-server/server.py) can then keep `index_rows` unchanged.
- **[mcp-server/server.py](mcp-server/server.py):** choose the GitHub or blob client by `BUNDLE_STORE`. Do not change the four tool names.
- **Credential:**
  - In Docker, use `azure-identity`'s `DeviceCodeCredential`, with the token cache in a named volume.
    - Sign in once with `docker compose run --rm --entrypoint python mcp /app/blob_login.py`. The MCP itself never prompts, because its stdout is the protocol channel.
    - The device code uses its own public client, `hwf-summaries-mcp` (Terraform output `mcp_client_id`, set as `BUNDLE_BLOB_CLIENT_ID`). Its only resource scope is Azure Storage `user_impersonation`, so the cached refresh token cannot be used for other Azure services, as the Azure CLI's could.
  - On the host, use `AzureCliCredential` through `az login`.
  - No account key or SAS token is used anywhere.
  - Add `azure-identity` to [mcp-server/requirements.in](mcp-server/requirements.in) and regenerate the hashed `requirements.txt`. httpx already handles the REST calls.
- **Tests:**
  - New `test_blob_paths.py`, covering allow-list refusals.
  - Extend [mcp-server/check_acceptance.py](mcp-server/check_acceptance.py) for the blob source: the decoy `AKIA-DECOY-DO-NOT-LEAK` must still be absent from `missing_config`.

### 6. Phase 1 acceptance checks

1. An anonymous `curl https://<fqdn>/api/json` returns 302 to `login.microsoftonline.com` (layer 1).
2. After the Microsoft sign-in, `/whoAmI/api/json` reports `anonymous` (layer 2 is separate, as in production).
3. After the Jenkins sign-in, `seed-builder` (in `hwf-poc-developers`) can build. `mcp-reader` passes oauth2-proxy through `hwf-poc-users`, signs in to Jenkins, and is refused a build.
4. A seeded build writes `HwF/publicapp/build-<n>.txt` with metadata. `az storage blob list --auth-mode key` is refused because shared key access is off.
5. The MCP lists and reads builds for a member of `hwf-poc-summary-readers`. A non-member gets 403.
6. The lifecycle rule is present, and the budget alert is set.

**Results, 5 December 2026.** All six passed on `hwfpocpy.swedencentral.cloudapp.azure.com`.

1. Anonymous requests got a 302 to the tenant's authorize endpoint, with scope `openid email profile`. HTTP redirected to HTTPS.
2. After the Microsoft sign-in, whoAmI reported `"anonymous":true`.
3. `seed-builder` started build 2 (`missing_config`). `mcp-reader` saw the job without Build with Parameters. Submitting the form gave "44f639d6-… is missing the Job/Build permission". The user ID is the object ID.
4. Build 2 wrote `HwF/publicapp/build-2.txt` with `result=FAILURE` and `failure_mode=missing_config`. `--auth-mode key` got `KeyBasedAuthenticationNotPermitted`.
5. `check_acceptance.py` passed through the MCP tools, with a device-code sign-in as a summary reader. The source is the blob URL, the decoy is redacted, and `config/settings.yml` is named. `mcp-reader` signed in, and the listing got HTTP 403.
6. The `delete-old-summaries` rule deletes `build-summaries/HwF/` after 30 days. The $20 monthly budget alerts at 80% actual and 100% forecast.

Fixed on the way:

- oauth2-proxy adds a `groups` scope when allowed groups are set, and Entra refuses it with AADSTS650053. `OAUTH2_PROXY_SCOPE` is now `openid email profile`, and the groups claim comes from the app registration.
- The test users have no mail attribute, so `OAUTH2_PROXY_OIDC_EMAIL_CLAIM=preferred_username`.
- The test user passwords use letters and digits only, because `%` and `=` were mangled when pasted into the sign-in page.
- Moving region reused the resource IDs of the storage role assignments. Azure's clean-up of the old account deleted the new assignments, so build 1's upload got HTTP 403. A second apply recreated them.

## Phase 2: the staff app, to match build 39

- **App and agent:** read `hwf-staffapp`'s `.ruby-version`, `Jenkinsfile_CNP`, `config/database.yml`, and `features/support`. Add `agent/Dockerfile.staffapp`, with the commit pinned and gems and assets cached.
- **Database:** add a `postgres` service to Compose for RSpec and Cucumber.
- **Stages:** split [pipeline/scripts/ci.sh](pipeline/scripts/ci.sh) into per-app functions, keeping the same stage names. Pod logs become `pods-logs-*/help-with-fees-staffapp-*.log`, as on build 39.
- **Failure modes:** add staff app modes to `prepare_failure.py`:
  - `rspec_failure`, `cucumber_failure`, and `compile_error`.
  - `missing_config`, with the decoy.
  - `port_in_use`, a Puma `EADDRINUSE` on `127.0.0.1:3000`. This repeats the real PR-2733 failure, where 12 scenarios failed at one setup step.
- **Job and outputs:** create the job `HMCTS_d_to_i/hwf-staffapp/master` and the blob directory `HwF/staffapp`, plus new eval entries in [eval/answer-key.md](eval/answer-key.md) and [eval/questions.md](eval/questions.md).
- **Acceptance:** a green run has the same stage list as build 39 and a functional suite of about 263 scenarios, and each failure mode is diagnosed through the four tools.

### Results, 5 December 2026

Run locally first, then on the Azure VM (`HwF/staffapp` builds 1 to 6), with the same results in both places:

| FAILURE_MODE | Build | Result | What the four tools returned |
| :--- | :--- | :--- | :--- |
| `none` | 1 | SUCCESS | All twelve stages. 6,048 RSpec examples, 81 Jest tests, 263 scenarios. |
| `rspec_failure` | 2 | FAILURE | Static checks. Nine failed cases: seven in `savings_pass_fail_service_spec`, two in `rst_975_spec`. |
| `cucumber_failure` | 3 | FAILURE | Functional. One case, `Change user details.Role permission for admin`. |
| `compile_error` | 4 | FAILURE | Build. `failed_cases: none`, and the tail shows `savings_pass_fail_service.rb:41: syntax errors found`. |
| `missing_config` | 5 | FAILURE | Build. The tail shows `config/settings.yml is absent`, and the decoy credential and password come back as `[REDACTED]`. |
| `port_in_use` | 6 | FAILURE | Functional. Twelve cases, all `EADDRINUSE` on `127.0.0.1:3000`, including `User profile is saved`. The runtime flags show `SMOKE_KEEP_SERVER=1`. |

On the VM a green run takes about 6 minutes, against 13 on the laptop. The tools were called through the MCP server code with the cached blob sign-in. The chat answers for the eval scorecard are still to be recorded.

Fixed on the way:

- Apparition launches Chromium without `--no-sandbox`. Chromium exits in the container, and Apparition then waits forever, so one RSpec process hung for over 25 minutes. `pipeline/overlay/zz_ci_apparition.rb` re-registers the driver.
- The Jenkinsfile sets the public app's `GOVUK_NOTIFY_API_KEY`. dotenv does not override variables that are already set, so the staff stages unset it, and the staff app's `.env.test` value applies.
- `rake test` merges the per-process RSpec JUnit files into `rspec.xml` and leaves the originals. The summary writer reads every XML file, so the originals are deleted to avoid counting each example twice.

## Out of scope (possible later steps)

- The real Entra application proxy, using the P1 trial and a private network connector on the VM.
- Kubernetes agents with workload identity on an AKS free-tier control plane. These would close the IMDS gap.
- Option 7 (relay MCP) and option 14 (gateway that swaps the credential).

## Documentation

- [README.md](README.md): add an Azure section covering deploy, sign-in, and costs.
- [LOG-ACCESS-OPTIONS.md](LOG-ACCESS-OPTIONS.md): mark option 2 as tested in the POC.
- [SECURITY-AUDIT.md](SECURITY-AUDIT.md): update findings 3, 5, and 10, and add the IMDS gap.
