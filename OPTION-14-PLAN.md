# Plan: option 14, a gateway that swaps the credential

Date: 7 December 2026. This is the implementation plan for option 14 in [LOG-ACCESS-OPTIONS.md](LOG-ACCESS-OPTIONS.md). It is not built yet.

The four diagnosis tools call Jenkins directly. The laptop sends the developer's Entra token. A gateway checks that token, allows only the four GET shapes in [API.md](API.md), and forwards the request to Jenkins with a read-only Jenkins API token. The Jenkins token stays in Key Vault. It is never on the laptop and never in the MCP container.

Pushing summaries to the blob (option 2) stays. This plan does not replace it. Option 14 is the direct route, for when chat should read Jenkins itself.

## Architecture

![Option 14. Azure is the blue border. The laptop is outside it. On the virtual machine, Caddy sends /jenkins-read to the gateway and every other path to oauth2-proxy. The gateway checks the Entra token, reads mcp-reader-api-token from Key Vault, and calls Jenkins on the Docker network as mcp-reader. Entra ID and Key Vault are Azure services and do not run on the VM. The dashed line from the laptop is the device-code sign-in and does not carry the Jenkins token.](docs/option-14-architecture.svg)

The blue border is the Azure subscription. Entra ID and Key Vault are Azure services in that subscription, and neither runs on the VM. The amber box is the new gateway. Solid lines are requests. Dashed lines are the device-code sign-in, the JWT check, and the Key Vault read. The blob container is unchanged and is not on this picture. Agents and Postgres stay on the Docker network and are not on the gateway path.

## What stays as it is

- oauth2-proxy and the Jenkins Entra sign-in stay on `https://hwfpocpy.swedencentral.cloudapp.azure.com/`. Browsers still pass both layers. The gateway is not a second copy of the Jenkins UI.
- The Jenkins token is `mcp-reader`'s existing API token, already in Key Vault as `mcp-reader-api-token`. That user has `Overall/Read` and `Job/Read` only. Do not use `seed-builder` or the admin password.
- Redaction stays in the MCP (`pipeline/scripts/redact.py`). The gateway does not redact. Raw console text reaches the laptop, then the MCP redacts it before the model sees it. That is the one-pass limit option 14 already accepts.
- Build containers still cannot reach `169.254.169.254`. The gateway is not a build container. It may read Key Vault. The agents may not.

## Why the public Jenkins URL is the wrong backend

`deploy/Caddyfile` sends every request to oauth2-proxy. A request has one `Authorization` header. If the gateway called the public URL, the proxy would demand a Microsoft session and Jenkins would never see the API token. The swapped request has to reach `http://jenkins:8080` on the Docker network, which is behind both layers.

Azure API Management cannot join that network today. The production shape is still API Management, described in phase 4. The proof on this VM is a small gateway container with the same checks, so the policy is proven before anyone asks PlatOps for API Management.

## Request flow

```text
MCP container on the laptop
  Authorization: Bearer <Entra token for the gateway app>
        |
        v
https://hwfpocpy.swedencentral.cloudapp.azure.com/jenkins-read/...
  Caddy sends only /jenkins-read/ to the gateway. Everything else stays on oauth2-proxy.
        |
        v
gateway container
  1. Require GET.
  2. Check the Bearer token: tenant, audience, and a signature from this tenant's keys.
  3. Allow only the four shapes below, for the public app job and the staff app job.
  4. Read mcp-reader-api-token from Key Vault. Cache it in memory. Do not log it.
  5. Strip /jenkins-read, drop the caller's Authorization header, and call
     http://jenkins:8080<path> with Basic auth: MCP_READER_USER and that token.
        |
        v
Jenkins, which sees mcp-reader and never sees the Entra token.
```

A refused method or path returns 404 with an empty body. A bad or missing Bearer token returns 401. Jenkins's own 403 still means the read-only user was asked for something it cannot do, which is a bug in the allow-list.

## The four shapes

`JOB` is one of:

- `/job/HMCTS_d_to_i/job/hwf-publicapp/job/master`
- `/job/HMCTS_d_to_i/job/hwf-staffapp/job/master`

`N` is an integer of at least 1. Nothing else is forwarded, including `/script`, the credentials store, `POST`, `build`, `buildWithParameters`, and `/whoAmI`.

```text
GET /jenkins-read<JOB>/api/json?tree=builds[number,result]{0,20}
GET /jenkins-read<JOB>/<N>/api/json?tree=number,result,actions[parameters[name,value]]
GET /jenkins-read<JOB>/<N>/testReport/api/json
GET /jenkins-read<JOB>/<N>/consoleText
```

The query string is part of the allow-list. A different `tree` value is refused. `testReport` may be 404 from Jenkins when a build has no tests. The gateway passes that status through.

## Phase 1. Gateway on the VM

Add a `gateway` service to `compose.azure.yaml`. It is not in the local Compose file. Local Jenkins is already on `127.0.0.1:8081` and does not need a swap.

- Image: a small Python or Go process, pinned by digest. No Jenkins credential in the image.
- Network: the Compose network only. No published port of its own.
- Key Vault: the VM's system-assigned identity, the same one `hwf-env.sh` already uses. Grant nothing new if that identity can already read `mcp-reader-api-token`. If it cannot, add Key Vault Secrets User for that one secret, not for the vault.
- Config, from the environment `hwf-env.sh` already writes: tenant id, the gateway app's client id as the token audience, Jenkins base URL `http://jenkins:8080`, `MCP_READER_USER`. The API token is fetched at startup, not written into `.env`.
- Caddy: one handle for `/jenkins-read/*` to `gateway:<port>`. The existing `reverse_proxy oauth2-proxy:4180` stays the default.
- Tests, with no Azure: a bad path, a POST, a missing token, a token for the wrong audience, and one allowed GET with a stub Jenkins. The stub must see `mcp-reader` and must not see the caller's Bearer token.

The Entra app registration is a new public client, `hwf-jenkins-gateway`, in this tenant. It exposes one scope, `Jenkins.Read`. It is not `hwf-summaries-mcp`, and it cannot ask for Azure Storage. Device code is allowed. Security defaults on this tenant are off; say so in the app notes, because device code failed with `AADSTS530035` while they were on.

## Phase 2. Point the MCP at the gateway

Add a Jenkins client beside `blob_client.py`. `BUNDLE_STORE=jenkins-gateway` selects it. The blob and GitHub clients stay.

- Sign-in is device code against `hwf-jenkins-gateway`, cached in the existing `mcp_auth` volume, same pattern as `blob_login.py`. The scope is `api://<gateway-client-id>/Jenkins.Read`.
- `list_recent_builds` calls the builds tree GET. `get_build` calls the build GET. `get_test_report` calls `testReport`. `get_console_tail` calls `consoleText` and keeps the last 300 lines after redaction.
- The job path comes from the server entry. `azure-hwf` uses the public app job. `azure-hwf-staffapp` uses the staff app job. Build numbers stay per job.
- The path guard refuses anything outside the four shapes before the request is sent. This repeats the gateway's check. A model that asks for `/script` never leaves the laptop.
- Tool text still goes through `redact.py`. A console that contains the decoy `AKIA-DECOY-DO-NOT-LEAK` or `hwf-secret-password` must reach the model as `[REDACTED]`.
- The skill text stays. The tools do not grow a way to start a build.

Do not put `MCP_READER_API_TOKEN` in the MCP container, in `.mcp.json`, or in the Claude skill.

## Phase 3. Prove it on this VM

The VM has to be running. After deploy (`git pull`, then restart `hwf-poc`):

1. `POST` to `/jenkins-read/.../build` with a valid Entra token returns 404 and does not start a build.
2. The same POST with `mcp-reader`'s token sent directly to the gateway returns 401. The gateway does not accept a Jenkins token from outside.
3. `list_recent_builds` on `azure-hwf` lists public-app builds, including build 7 and 8. Those blobs live in `HwF/publicapp`. The staff directory stops at build 6. A gateway listing of build 7 must match a direct read of `http://jenkins:8080` as `mcp-reader`, not the blob file.
4. `get_console_tail` for public-app build 2 (`missing_config`) redacts the decoy.
5. `mcp-reader` through the gateway gets 403 on the script console. The allow-list should already have returned 404.
6. An unsigned request to `/jenkins-read/...` returns 401. The Jenkins UI on `/` still redirects to Microsoft.

Then deallocate the VM.

## Phase 4. The PlatOps shape

Ask for this only after phase 3 is green. The questions already at the bottom of `LOG-ACCESS-OPTIONS.md` cover it. The concrete request is:

- Azure API Management in front of Jenkins's internal address, not in front of `build.hmcts.net`.
- The same four GET shapes, both job paths, and a deny for every other method and path.
- The Jenkins API token in Key Vault, named credential or policy secret, read by the gateway's managed identity. Developers are not Key Vault readers of that secret.
- A read-only Entra group with `Overall/Read` and `Job/Read` only. The token belongs to a user in that group, not to a developer.
- The same Conditional Access policies as the application proxy. No passthrough publication (that is option 13).
- Access logs that record the caller's Entra object id, the Jenkins path, and the status. They must not record the Jenkins token or the console body.

API Management policies to copy from the phase 1 process: `validate-jwt`, a path allow-list, `set-header` to replace `Authorization`, and a backend of the internal Jenkins URL. Rate limit on the caller's object id.

A claude.ai connector still needs a hosted MCP. The gateway speaks REST. Hosting that MCP is option 7, not this plan.

## Done when

- The laptop holds no Jenkins API token, and `docker inspect` of the MCP container shows none.
- The four tools work against this VM's Jenkins through `/jenkins-read/`, for both jobs.
- A fifth path and a POST never reach Jenkins.
- The missing-config console is redacted in the tool output.
- The blob store still answers when `BUNDLE_STORE` is `azure-blob`.
