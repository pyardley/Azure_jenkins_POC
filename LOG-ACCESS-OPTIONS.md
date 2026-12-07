# Getting Jenkins logs to Claude when Jenkins is behind Microsoft Entra ID

Date: 4 December 2026. Scope: ways for Claude to read build logs from a Jenkins that uses Microsoft Entra ID, with `build.hmcts.net` as the target and this repository as the starting point.

## Summary

Fifteen routes are compared below. They fall into four groups: Jenkins pushes a summary out, Claude's side pulls from Jenkins, a person carries the log across, and the remaining ways to call the Jenkins API directly.

Pushing is still the right design. It is what this repository does, and it is the only group that needs no route into Jenkins and gives two redaction passes. For live use, the store should move from a personal GitHub repository to an Azure Blob Storage container in the HMCTS tenant (option 2). That removes both long-lived secrets, ties read access to each person's Entra sign-in, and gives real deletion. Option 2 was built and tested on 5 December 2026, in an Azure proof of concept with the same two Entra layers (see [Tested on Azure](#tested-on-azure-5-december-2026)).

Pulling through the application proxy with a Microsoft token (option 5) does not work as Jenkins is configured today. There are two Entra layers, and passing the first does not identify the caller to the second. A signed-in request that had passed the proxy was answered by Jenkins as `anonymous`.

If a live, team-wide service is wanted later, a relay MCP inside the HMCTS network (option 7) is the sound way to do it. It is also the most work.

Direct access to the Jenkins API is possible, but not from outside as things stand. A request has to satisfy both layers, and one request cannot carry both a Microsoft token and a Jenkins API token. Every direct route therefore skips the proxy, borrows a browser session, or puts something in the middle that swaps the credential. A gateway that swaps the credential (option 14) is the soundest of those. Group D covers them.

| # | Option | Credential on the Claude side | Redaction before the model | Copy of the log at rest | Needs from HMCTS | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Private GitHub repository (current) | GitHub App key, one repository, read only | Two passes | Git history, permanent | Organisation repository, ruleset, sign-off | Works now. Keep for the proof of concept |
| 2 | Azure Blob Storage | The user's Entra sign-in, read on one container | Two passes | Blob, deleted by a lifecycle rule | A container and two role assignments | Best fit for live use. Tested on Azure |
| 3 | Log Analytics workspace | The user's Entra sign-in, read on one table | Two passes | Table with a retention period | Ingestion rule, table, roles | Only if queries across builds are wanted |
| 4 | GitHub check run on the commit | GitHub read on the application repository | Two passes | On the commit, cannot be deleted | Checks write for the Jenkins app | Ruled out. The repository is public |
| 5 | Entra token through the proxy | The user's refresh token, with all their Jenkins permissions | One pass | None | App registration, consent, and a Jenkins change | Closed. Jenkins takes no identity from the proxy |
| 6 | Internal address with a Jenkins API token | The user's API token, all their permissions, no expiry | One pass | None | The F5 VPN, which cft-workspace already uses | In use at HMCTS. See [CFT-WORKSPACE.md](CFT-WORKSPACE.md) |
| 7 | Relay MCP inside the network | The user's Entra sign-in to the relay only | One pass, applied centrally | None | A hosted service and a read-only Jenkins identity | Best for live team-wide access. Most work |
| 8 | Claude in Chrome | The whole signed-in browser session | None | None | Approval for the extension | One-off look only |
| 9 | Manual download | None | One pass, or two when the archived summary is used | A file on the laptop | Nothing | Fallback |
| 10 | Copied sign-in cookie | The user's full session | None | None | Nothing | Do not use |
| 11 | Local MCP with its own browser session | The user's full session, kept in a browser profile | One pass | None | Agreement that a program may use a signed-in session | Needs no HMCTS change, but needs agreement first. Untested |
| 12 | Entra Private Access with a Jenkins API token | The user's API token, all their permissions, no expiry | One pass | None | Private Access licences, a client on each device, an app definition | Better than a VPN bypass, if HMCTS has it |
| 13 | Second proxy route without pre-authentication | The user's API token | One pass | None | A passthrough publication of Jenkins | Do not ask for this |
| 14 | Gateway that swaps the credential | The user's Entra sign-in to the gateway only | One pass | None | A gateway, a read-only Jenkins identity, a security review | Best direct route. Needs PlatOps |
| 15 | Jenkins MCP Server plugin | Whatever the route beneath it uses | None | None | A plugin on production Jenkins, plus a route | Does not solve the route, and adds write tools |

## What is in the way

There are two Entra layers in front of the logs, and they behave differently.

**Layer 1: Entra application proxy.** Checked today with one anonymous request:

```text
GET https://build.hmcts.net/api/json
HTTP/1.1 302 Found
Location: https://login.microsoftonline.com/531ff96d-.../oauth2/authorize?...state=AppProxyState...
x-ms-proxy-app-id: 900f24bb-03e4-4eb2-b400-3e0f96e1cbbe
Set-Cookie: AzureAppProxyPreauthSessionCookie_...
```

The proxy answers before Jenkins sees the request. That confirms what `README.md` and `MICROSOFT-AUTH.md` say.

**Layer 2: the Entra ID plugin inside Jenkins.** The public file [`apps/jenkins/jenkins/jenkins.yaml` in hmcts/cnp-flux-config](https://github.com/hmcts/cnp-flux-config/blob/master/apps/jenkins/jenkins/jenkins.yaml) sets `securityRealm: azure` with `clientId: "${jenkins-app-proxy-app-id}"`, and `authorizationStrategy: azureAdMatrix`. Jenkins signs users in through the same Entra application and grants permissions by Entra group. Anonymous has `Job/Discover` only. The group `DTS CFT Developers` has `Overall/Read` and `Job/Read`, and also `Job/Build`, `Job/Cancel`, `Job/Workspace`, and `Run/Update`.

What follows from that:

- A Jenkins API token sent from the internet never reaches Jenkins. Layer 1 redirects it.
- A Microsoft access token can pass layer 1. Microsoft documents this for [APIs behind application proxy](https://learn.microsoft.com/en-us/entra/identity/app-proxy/application-proxy-secure-api-access), using a delegated `user_impersonation` permission. Layer 2 is then a separate problem, and the test below shows it. Jenkins core reads only Basic credentials from the `Authorization` header, and the [plugin's documentation](https://plugins.jenkins.io/azure-ad) describes browser sign-in only.
- A Jenkins API token still works at layer 2, because API tokens do not depend on the security realm. It only helps on a route that skips layer 1.
- Microsoft documents user tokens for the proxy, not application-only tokens. Assume an unattended service cannot come in through the proxy until PlatOps say otherwise.
- A developer's Jenkins identity is not read-only. Any route that borrows it (options 5, 6, 8, 10) hands over the power to build, cancel, and read workspaces.

**Test of layer 2, 4 December 2026.** Paul opened `https://build.hmcts.net/whoAmI/api/json` in a private browser window and signed in to Microsoft when the proxy asked. That page needs no Jenkins login, so Jenkins answers with whatever identity the proxy gave it:

```json
{
  "_class": "hudson.security.WhoAmI",
  "anonymous": true,
  "authenticated": true,
  "authorities": ["anonymous"],
  "name": "anonymous"
}
```

The proxy let the request through, and Jenkins did not know who sent it. `authenticated: true` beside `anonymous: true` is how Jenkins reports its built-in anonymous user. It is not a sign-in. So the proxy does not pass the signed-in user to Jenkins, and Jenkins signs people in separately through its own plugin.

The test used the proxy's browser cookie, not a Bearer token. A token passes the same proxy and reaches the same Jenkins, so the result carries over, unless Jenkins itself reads Entra Bearer tokens. Nothing in Jenkins core or the plugin's documentation says it does.

The same public file shows what Jenkins already has that a push design can reuse: a workload identity on the controller, a `jenkins-managed-identity` credential, a `buildlog-storage-account` credential described as "storing build reports", a Cosmos DB connection for pipeline metrics, and a GitHub App.

### Where Claude runs changes what is possible

- **A local MCP server** (Claude Code, Cursor, or Claude Desktop's config file) runs on the developer's machine. It can use that machine's VPN, `az login`, and files. This is how `.mcp.json` starts the server here.
- **A custom connector** (claude.ai, the mobile apps, Cowork) is called from Anthropic's cloud, not from the developer's machine. The [connector documentation](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) says the server has to be reachable on port 443 from Anthropic's published address ranges. A server on a private network needs those ranges allow-listed, or an MCP tunnel, which is an Enterprise research preview.

### What every option shares

Whichever route is used, the log text ends up at Anthropic. Whether Help with Fees build output may go there, and under which Claude plan, is a data protection decision that no route removes. Finding 3 in `SECURITY-AUDIT.md` already asks for that sign-off.

## How the options were judged

These come from `SECURITY-AUDIT.md`:

- The credential on the Claude side should reach the logs and nothing else, and should be short-lived.
- Text should be redacted before the model sees it, ideally twice.
- The route should be read-only by construction, not by instruction.
- Personal data needs a retention period and HMCTS governance.
- A log line is untrusted input. The less the session can do, the less an injected line can do.

## Group A: Jenkins pushes a summary out

Nothing connects in to Jenkins, so neither Entra layer matters at read time. The cost is a change to the pipeline, and a fixed slice of the log chosen when the build ends. On HMCTS Jenkins the post step would go into the application's `Jenkinsfile` or the shared pipeline library.

### 1. Private GitHub repository with a GitHub App reader (current)

The post step runs `bundle-post.sh`, which writes a redacted `build-summary.txt` and pushes it to `pyardley/hwf-build-summaries`. The MCP reads it with a GitHub App that has Contents read on that one repository.

**Advantages**

- Built, tested, and audited. The four tools, the allow-list, and the redaction tests exist.
- Two redaction passes: before the commit and again in the MCP.
- The reader's installation tokens last an hour and are narrowed to one repository and Contents read.
- The writer token is bound only around the post step, so build and test steps never see it.
- Jenkins does not need to be reachable, or even running, when someone asks a question.

**Disadvantages**

- Git keeps every summary permanently. Removing personal data means rewriting history (finding 3).
- The store is a personal account with no branch protection (findings 3 and 10).
- The reader's private key is a long-lived file on every machine that runs the MCP (finding 5). A leaver keeps access until the key is rotated.
- Read access is a GitHub permission. It is not tied to Entra sign-in, MFA, or Conditional Access.
- Jenkins holds one more stored secret, the writer token.
- Only the last 300 console lines and the failed tests are kept. A question about anything else cannot be answered.

**Needs:** for live use, a private repository in the HMCTS organisation with a ruleset, a retention routine, and data protection sign-off. `pipeline/production-files.md` covers the writer.

### 2. Azure Blob Storage in the HMCTS tenant

The same post step uploads the same redacted summary to a blob container instead of a git repository. The writer is a managed identity with Storage Blob Data Contributor on that container. The MCP reads with the developer's own Entra sign-in, through `DefaultAzureCredential`, with Storage Blob Data Reader on the same container. A lifecycle rule deletes blobs after an agreed number of days. Shared key access is switched off.

**Advantages**

- No long-lived secret on either side. The writer is a managed identity, and the reader is the user's sign-in with tokens that last about an hour.
- Read access follows the person. It is granted by Entra group, subject to MFA and Conditional Access, logged, and gone when they leave the group.
- The data stays in the HMCTS tenant.
- A lifecycle rule gives real deletion, which closes the retention part of finding 3. There is no history to rewrite and no force-push to guard against, so finding 10 no longer applies.
- Size is not a constraint, so the full redacted console can be stored beside the summary.
- Two redaction passes, as in option 1.
- It fits what is there. Jenkins already has an Azure identity, and its configuration already holds a credential for a storage account that stores build reports.

**Disadvantages**

- It needs PlatOps: a container, a lifecycle rule, and two role assignments. Whether the build agent pod has an identity that can be given the writer role is not known.
- The MCP runs in Docker, as `nobody`, with no Azure sign-in. The proof of concept gives it a device-code sign-in of its own, cached in a volume. That cache holds a refresh token, limited to Azure Storage by a dedicated public client app.
- A blob client sits beside `github_client.py`, with `azure-identity` added to the hashed requirements. `azure-storage-blob` was not needed: two REST calls cover it.
- If the storage account is restricted to private networks, readers need the VPN.
- The existing `buildlog-storage-account` credential is an account key. Reusing that key would be a step backwards. This option is only better with role-based access.
- It does not work with a claude.ai custom connector unless the MCP is also hosted.

**Needs:** a container, role assignments for one writer identity and one reader group, a lifecycle rule, and the same data protection sign-off.

#### Tested on Azure, 5 December 2026

The proof of concept in this repository runs the job on an Azure VM, behind oauth2-proxy for layer 1 and the Entra ID plugin for layer 2. All six acceptance checks passed. The details are in `AZURE-POC-PLAN.md`.

- **Writer.** `publish_bundle.py` uploads `build-<n>.txt` with an IMDS token from the VM's managed identity, which has Storage Blob Data Contributor on the container. It uses the standard library only. The result and failure mode go in blob metadata, which replaces the README index, so parallel builds cannot race on it.
- **Reader.** The MCP builds its index from List Blobs with metadata, and reads the same allow-listed files as before. The four tool names did not change. A member of the reader group passed `check_acceptance.py`, and a signed-in non-member got HTTP 403.
- **Storage.** `az storage blob list --auth-mode key` was refused with `KeyBasedAuthenticationNotPermitted`. The lifecycle rule deletes summaries after 30 days.
- **Not covered.** The VM's identity is reachable from every build step through IMDS, and in the proof of concept it can also read Key Vault. In production, that identity would be a workload identity on the agent pod, scoped to the publishing step if possible. See finding 17 in `SECURITY-AUDIT.md`.

### 3. Log Analytics workspace

The post step sends the summary to a custom table through the Azure Monitor Logs Ingestion API, using a managed identity. The MCP runs queries with the developer's Entra sign-in and table-level read access.

**Advantages**

- The same identity benefits as option 2: no stored secrets, access by Entra group, audit, retention set per table.
- It can answer questions across builds, such as how often a scenario has failed this month. Files cannot do that without reading every one.
- PlatOps may already run a workspace. The Jenkins controller has OpenTelemetry settings and publishes pipeline metrics to Cosmos DB, so some build data may already be collected somewhere. Ask before building.

**Disadvantages**

- The most Azure setup of the push options: a data collection rule, a custom table, and roles.
- Record and field size limits mean a console tail has to be split into rows and reassembled.
- The MCP must run fixed queries with the build number as a parameter. Letting the model write the query would widen what an injected log line can reach.
- Deleting a single record after ingestion is slow and awkward, so a redaction miss is harder to fix than deleting a blob.
- Ingestion takes minutes, and it costs money per gigabyte.
- More than one job's worth of diagnosis needs.

**Needs:** a workspace or a table in an existing one, a data collection rule, roles, and sign-off.

### 4. GitHub check run on the commit

The post step attaches the redacted summary to the commit as a check run. Jenkins already reports commit status through a GitHub App. The MCP reads the check runs for a commit or pull request.

**Advantages**

- No new store. The summary sits beside the commit and the pull request, where developers already look.
- People benefit without Claude.
- It may reuse the credential Jenkins already has, if that app is given Checks write.

**Disadvantages**

- `hmcts/hwf-publicapp` is public, so the check run would be public. Redaction would be the only thing between a build log and the internet. That rules this out for this application.
- A check run cannot be deleted, so there is no retention control.
- The text is capped at 65,535 characters.
- Read access is whoever can read the repository. It is not tied to Entra.

**Needs:** Checks write on the Jenkins GitHub App. Suitable only for private repositories, and only with a view on retention.

## Group B: Claude's side pulls from Jenkins

These read live data, cover any job and any build, and need no pipeline change. In exchange, raw logs leave Jenkins unredacted, so the MCP's redaction is the only pass, and each route needs a credential that Jenkins accepts.

### 5. Microsoft access token through the application proxy

An app registration is given delegated permission on the proxy application. The MCP signs the developer in through MSAL, caches the tokens, and sends `Authorization: Bearer` to `build.hmcts.net`. `MICROSOFT-AUTH.md` describes this.

**Advantages**

- It uses the developer's own identity, with MFA and Conditional Access applied at sign-in.
- It goes through the front door HMCTS chose, not around it.
- No second copy of the logs is stored anywhere.

**Disadvantages**

- Layer 2 stops it. In the test above the proxy passed the request and Jenkins treated it as anonymous, which has `Job/Discover` only. A Jenkins API token cannot be added, because a request has one `Authorization` header. Fixing that means changing how production Jenkins authenticates.
- It needs a tenant administrator to register a separate client app and consent to it. The [application proxy FAQ](https://learn.microsoft.com/en-us/entra/identity/app-proxy/application-proxy-faq) says that changing public client flows, federated credentials, or API permissions on the proxy application's own registration breaks pre-authentication. Here that registration is also the one Jenkins signs users in with.
- Conditional Access may require a managed device, and many tenants block device-code sign-in. The MCP container may not be able to sign in at all.
- The cached refresh token is the developer's whole Jenkins identity, including build and cancel. The MCP would hold far more than read access.
- User tokens only, so nothing unattended.
- It does not work from a claude.ai custom connector.

**Needs:** an app registration with admin consent, and a change to production Jenkins so that it accepts the proxy's user or a Bearer token. Without that change the app registration achieves nothing.

### 6. Internal address with a Jenkins API token

The MCP runs on the developer's machine and calls Jenkins on a host that does not go through the proxy, over the VPN. It sends the developer's Jenkins API token as Basic credentials. These are the four GETs in `API.md`, which the Postman collection and `check-reader.sh` already exercise against the local controller.

HMCTS already runs this route in [cft-workspace](https://github.com/hmcts/cft-workspace). The steps are in [CFT-WORKSPACE.md](CFT-WORKSPACE.md). On the F5 VPN, inside that devcontainer, `build.hmcts.net` resolves to an internal `10.x` address and the API answers. Their MCP is `ghcr.io/lanbaoshen/mcp-jenkins`, started with `--network host`, and the credential is the developer's own API token with their Entra object id as the username. That description is from the public mirror at 23 September 2026. It was not run from this proof of concept. Their server returns the console as Jenkins stored it, and it can be started with `--read-only` so the agent cannot trigger a build.

**Advantages**

- The smallest code change. The requests, the allow-list pattern, and the redaction already exist.
- API tokens work with the Entra plugin and can be revoked one at a time.
- No app registration and no new Azure resources.
- The internal route is already how CFT engineers reach Jenkins from that workspace.

**Disadvantages**

- The call goes to the internal address, past the application proxy, so it does not pass the Conditional Access checks on that proxy.
- A Jenkins API token does not expire and cannot be scoped. It carries everything the developer can do. `DTS CFT Developers` includes `Job/Build` and `Job/Cancel`. `--read-only` limits the agent, not the token.
- A read-only identity would need its own Entra account in a group that has only `Overall/Read` and `Job/Read`.
- The token sits in a file or environment on the laptop, in reach of the same AI tools finding 5 worries about.
- Raw logs, including any applicant data, reach the laptop before redaction.
- Local MCP only.

**Needs:** the F5 VPN and a Jenkins API token, as [CFT-WORKSPACE.md](CFT-WORKSPACE.md) describes. A read-only Entra account is still the open part. Their server does not apply this repository's redaction.

### 7. Relay MCP hosted inside the HMCTS network

The MCP server runs inside the network, for example in the cluster next to Jenkins, and is offered over HTTPS. It calls Jenkins on its internal address with a read-only identity, applies the path allow-list and redaction, and exposes only the four tools. Users sign in to the relay with Entra. Claude Code or Cursor can connect to it directly. claude.ai needs it reachable from Anthropic's address ranges, or an MCP tunnel.

**Advantages**

- The Jenkins credential never leaves the network and is never on a laptop.
- Each user signs in as themselves and gets only the four read-only tools, whatever their Jenkins permissions are.
- The allow-list and redaction are enforced in one place that the platform team controls, not on each laptop.
- One place to log, rate-limit, and switch off.
- Live data, any build, no pipeline change, no second copy at rest.
- The only option that serves every Claude surface and a whole team.

**Disadvantages**

- The most to build and run. Someone has to own a service, its deployment, and its patching.
- It is a new service that can read Jenkins. If it is internet-facing, it needs a security review of its own.
- Entra ID does not offer dynamic client registration, which MCP clients often expect. The connector needs a pre-registered client or an OAuth gateway in front of the relay.
- It still needs a read-only Jenkins identity, with its token kept in Key Vault.
- One redaction pass, on live logs. A pattern miss goes straight to the model, with no earlier pass to catch it.
- Putting it behind the same application proxy would bring layer 1 back.

**Needs:** hosting, an Entra app registration for the relay, a read-only Jenkins identity, and a security review.

## Group C: A person carries the log across

### 8. Claude in Chrome

Claude drives a browser tab where the developer is already signed in, and reads the console or stage view from the page.

**Advantages**

- Nothing to build, and nothing to ask HMCTS for beyond approval of the extension.
- No token or cookie is copied anywhere. The existing sign-in and Conditional Access apply unchanged.
- Any page is available: stage view, console, test report.

**Disadvantages**

- No redaction. The raw console goes to the model, including any secret that Jenkins masking missed and any applicant data in test output.
- The widest reach for an injected log line. The agent is acting in a signed-in browser with the developer's full Jenkins permissions and their other sites.
- Read-only only by instruction. The Build and Cancel buttons are on the page.
- Not repeatable or scriptable, so it cannot be scored the way `eval/scorecard.md` scores the tools.
- Slow, and the console page shows only the end of a long log unless the full log is opened.

**Needs:** approval to use the extension on an HMCTS device. Suitable for a one-off look at a build with no sensitive output.

### 9. Manual download

The developer opens the build in the browser and downloads either the console text or the archived `build-summary.txt`. The post step archives that summary even when `PUBLISH_FAILURE_BUNDLE` is false. A raw console is passed through `pipeline/scripts/redact.py` first. The file is then given to Claude.

**Advantages**

- No new credential, service, or approval beyond the one for Claude itself.
- A person sees exactly what is shared, each time.
- With the archived summary, the text is already redacted at source and can be redacted again locally.
- It works today and is a useful fallback when anything else is down.

**Disadvantages**

- Manual, once per build. Nobody will do it for routine triage.
- With a raw console, redaction depends on the person remembering the step.
- The file stays in Downloads until someone deletes it.
- No index of builds and no separate tools. The model gets one file.
- The archived summary still needs the post step in the pipeline.

**Needs:** nothing.

### 10. Copied sign-in cookie

Copying the proxy and Jenkins cookies out of the browser would let a script through both layers. `README.md` already rejects this. The cookie is the developer's whole session, it expires within hours, it defeats the device checks Conditional Access relies on, and copying it is likely to breach acceptable use. Do not use it.

## Group D: More ways to call the Jenkins API directly

Can `list_recent_builds`, `get_build`, `get_test_report`, and `get_console_tail` call Jenkins itself instead of reading a published summary? Yes, and the code is the easy part. The four tools map onto the four GETs in `API.md`. The MCP made those calls until commit `ca64175`, and that client is still in the git history.

The route is the hard part. A direct call has to satisfy both layers:

| Layer | Accepts |
| :--- | :--- |
| 1. Application proxy | A Microsoft sign-in, as a browser cookie or a Bearer token |
| 2. Jenkins | A Jenkins browser session, or a Jenkins API token sent as Basic credentials |

A request has one `Authorization` header, so it cannot carry a Microsoft token for layer 1 and an API token for layer 2. No Jenkins sign-in plugin was found that accepts an Entra Bearer token in place of an API token. That leaves four ways through:

- Skip layer 1: options 6, 12, and 13.
- Satisfy both layers the way a browser does: option 11.
- Put something in the middle that swaps the credential: options 7 and 14.
- Move the tools into Jenkins: option 15, which still needs one of the routes above.

Options 5, 6, and 7 in Group B are direct routes too. These are the rest. All of them share Group B's trade-off: live data and no pipeline change, in exchange for raw logs leaving Jenkins and a single redaction pass.

### 11. Local MCP that keeps its own signed-in browser session

The MCP starts a dedicated browser profile on the developer's machine. The developer signs in to Microsoft in that window once, as they do now. Both layers are then satisfied the way they are for a person, with the proxy's cookie and a Jenkins session. The MCP makes the four allow-listed GETs inside that browser and returns redacted text. The model never sees a page and cannot steer the browser.

**Advantages**

- The only direct route that needs no change from HMCTS.
- Read-only by construction. The MCP can request four fixed paths and nothing else, unlike option 8, where the whole page and its buttons are in reach.
- The sign-in, including MFA, is done by the person. No cookie is copied into another tool, unlike option 10.
- Live data, any build, and the full console.
- The skill and the four tool names stay as they are.

**Disadvantages**

- The browser profile on disk holds the developer's whole session for both layers. In what it holds, this is close to option 10.
- A program is using a person's signed-in session. Whether HMCTS acceptable use allows that needs asking before anything is built.
- The session lasts hours. The developer has to sign in again when it lapses, so nothing runs unattended.
- If Conditional Access requires a managed browser or a compliant device, an automated browser may be refused.
- It cannot run in the current container, which runs as `nobody` with no display. It would run on the host, with a browser automation library and a browser added to the pinned dependencies.
- It breaks whenever the sign-in pages change.
- Raw logs reach the laptop before redaction.
- Local MCP only.

**Needs:** agreement from HMCTS security that this use of a signed-in session is acceptable. Untested.

### 12. Entra Private Access with a Jenkins API token

Entra Private Access puts a client on the device that tunnels traffic to Jenkins's internal address. Entra checks the user and the device when the tunnel is authorised, and there is no sign-in page in the HTTP path. A Jenkins API token sent as Basic credentials then reaches Jenkins untouched. The MCP makes the four GETs with it.

**Advantages**

- It keeps the Entra sign-in, MFA, and device checks, which a plain VPN bypass in option 6 gives up.
- Any HTTP client works, so the restored Jenkins client needs only a host and a token.
- No app registration for the MCP and no new service to run.

**Disadvantages**

- It is a platform rollout: licences, a client on every device, and an application definition for Jenkins. HMCTS may not have it.
- Everything said about the API token in option 6 still applies. It does not expire, it cannot be scoped, and it carries all the developer's permissions unless a read-only Entra account is created.
- The token sits on the laptop, and raw logs reach the laptop before redaction.
- Local MCP only.

**Needs:** Private Access in the HMCTS tenant with Jenkins published through it, and ideally a read-only Entra account.

### 13. A second proxy route without pre-authentication

The application proxy can publish an application in passthrough mode, with no Microsoft sign-in. A second hostname published that way would let a Jenkins API token straight through to layer 2.

**Advantages**

- The simplest change to describe. One publication, and the four GETs work from anywhere.
- It would work from a hosted service as well as a laptop.

**Disadvantages**

- It removes layer 1. Jenkins would be on the internet behind nothing but API tokens that never expire, with no MFA and no device check.
- The proxy cannot limit the route to four GETs. The API lives under the same paths as the rest of Jenkins, so the whole controller is exposed, including to any Jenkins vulnerability.
- Limiting it properly needs a gateway in front, which is option 14.
- PlatOps put the proxy there on purpose. This asks them to undo it.

**Needs:** nothing worth asking for. Listed so that it is not proposed later.

### 14. Gateway that swaps the credential

A gateway such as Azure API Management is published in front of the Jenkins API. It validates the caller's Entra token, allows only the four GET shapes, replaces the `Authorization` header with a read-only Jenkins API token held in Key Vault, and forwards the request to Jenkins's internal address. The MCP on the laptop calls the gateway with the developer's Entra sign-in. This solves the one-header problem in the middle: Microsoft token in, Jenkins token out.

**Advantages**

- The four tools call the Jenkins API directly, with the same requests as `API.md`.
- The Jenkins credential never leaves HMCTS and is never on a laptop.
- Read-only twice over: the gateway passes four GET shapes, and the Jenkins identity behind it can only read.
- Each developer signs in as themselves, with MFA and Conditional Access, and every call is logged and can be rate-limited.
- It is configuration, not a service to write and patch. That makes it less to own than option 7.
- A gateway can also accept application tokens, so an unattended caller becomes possible.
- No VPN and no pipeline change.

**Disadvantages**

- It is a second front door to Jenkins. It needs a security review, and the same Conditional Access policies as the first door.
- It needs PlatOps: the gateway, network access from it to Jenkins, an app registration, and a read-only Entra account for Jenkins.
- Gateways cost money to run.
- Raw logs reach the laptop, and the only redaction pass is the one in the local MCP. Option 7 redacts centrally. This does not.
- The MCP needs an Entra sign-in inside its container, the same problem as option 2.
- A claude.ai custom connector still needs a hosted MCP. The gateway speaks REST, not MCP.

**Needs:** a gateway, an app registration, a read-only Jenkins identity, and a security review.

### 15. Jenkins MCP Server plugin

The Jenkins community publishes an [MCP Server plugin](https://plugins.jenkins.io/mcp-server/) that makes Jenkins itself an MCP server at `/mcp-server/mcp`. Clients authenticate with a Jenkins API token as Basic credentials. Its tools include `getBuild`, `getBuildLog`, and `getTestResults`, which cover what the four tools here do.

**Advantages**

- No MCP server to write or maintain. The Jenkins community maintains it.
- The log tool pages and searches the whole console. It is not limited to a fixed tail.
- Jenkins enforces each caller's own permissions.

**Disadvantages**

- It does not solve the route. The endpoint sits behind both layers like any other Jenkins URL, so it still needs a route such as option 6 or 12 underneath.
- No redaction. Console text and test output go to the model as Jenkins holds them. Adding redaction means a local MCP in front, and then the plugin saves little.
- It is not read-only. The tools include `triggerBuild`, `rebuildBuild`, and `replayBuild`. With a developer's token, which has `Job/Build`, an injected log line could ask the model to start a build. Its documentation describes no read-only mode, so the limit would have to be a read-only Jenkins identity.
- It cannot be limited to one job or four calls. It exposes every job the caller can see, and the system log to callers with `Overall/SystemRead`.
- It is one more plugin on production Jenkins, which is a PlatOps decision. Whether it is already installed is not known.

**Needs:** the plugin on production Jenkins, a route, and a read-only identity.

## Recommendation

1. **Keep pushing.** It is the only group where neither Entra layer is a problem, the reader holds no Jenkins credential, and the text is redacted twice.
2. **For live use, move the store to Azure Blob Storage (option 2).** It closes the open parts of findings 3 and 10 and the key-file problem in finding 5. A private repository in the HMCTS organisation (option 1) is the interim step if the storage work takes time. The writer and reader are small, separate files, so the change is contained.
3. **Do not build option 5.** Jenkins answered a request that had passed the proxy as `anonymous`. The route is closed unless PlatOps change how production Jenkins authenticates, and that is a larger request than anything option 2 needs.
4. **Treat option 7 as the later step** if a team wants live access from any Claude surface. It can sit beside the push design.
5. **Keep option 9 as the fallback**, and use option 8 only for a one-off look.
6. **If direct access to the Jenkins API is the goal, ask for option 14.** It is the only direct route where the developer's laptop holds no Jenkins credential and the read-only limit does not depend on the model behaving. Option 6 is already in use: [cft-workspace](https://github.com/hmcts/cft-workspace) calls the internal address over the F5 VPN with the developer's own API token ([CFT-WORKSPACE.md](CFT-WORKSPACE.md)). Option 12 is the smaller new step if that VPN path is not acceptable, with a read-only account. Option 11 needs nothing from PlatOps, but do not build it without agreement from HMCTS security. Do not ask for option 13, and do not use option 15 with a developer's own token.

## Questions for PlatOps

- Is there a supported route to Jenkins that does not go through the application proxy, and may it be used for API calls? cft-workspace documents one and already uses it: on the F5 VPN, `build.hmcts.net` resolves to an internal address. See [CFT-WORKSPACE.md](CFT-WORKSPACE.md). Whether PlatOps treats that as a supported API route is still their question.
- Does the build agent pod have a managed identity, and can it be given write access to one blob container?
- What is written to the `buildlog-storage-account` today? If console logs are already there, option 2 may be mostly a reader.
- Jenkins does not take the caller's identity from the proxy today. Is there any appetite to change that, or to have Jenkins accept an Entra Bearer token?
- Does the proxy accept application-only tokens?
- Would a gateway in front of the Jenkins API be considered, limited to four GETs and a read-only identity?
- Can a read-only Entra account be created for Jenkins, in a group with only `Overall/Read` and `Job/Read`?
- Is Entra Private Access in use or planned?
- Is the Jenkins MCP Server plugin installed or planned?
- Is a local program allowed to use a developer's own signed-in browser session to read Jenkins?
- Which Claude plan and surfaces are approved for build output from a service that handles applicant data?

## What was checked and what was not

- Checked: the anonymous 302 from `build.hmcts.net`, the public Jenkins configuration in `hmcts/cnp-flux-config`, Microsoft's and Anthropic's published documentation, and this repository.
- Checked by Paul in his own browser: a request that passed the proxy after a Microsoft sign-in reached Jenkins as `anonymous`.
- Checked in the Azure proof of concept: the same `anonymous` result after the oauth2-proxy sign-in, and option 2 end to end, as described under option 2.
- Not checked from this proof of concept: no Bearer token and no Jenkins API token was sent to `build.hmcts.net`. Option 6 is documented by HMCTS in cft-workspace (public mirror, 23 September 2026) and was not run here. Options 3, 7, and 11 to 15 are untested designs. Option 2 was tested in a personal tenant, not in HMCTS. Option 5 was not built, and the test above is the reason not to.
- The Jenkins MCP Server plugin was read about, not installed. Its tool list comes from its README.
- The search for a Jenkins plugin that accepts Entra Bearer tokens covered the Entra ID plugin and the OpenID Connect plugin. Neither does. Another plugin may exist.
- The public configuration file may not match what is deployed. The agent pods' identity and the contents of the build-log storage account are not visible from outside. The internal route option 6 uses is described in cft-workspace, as linked above.
