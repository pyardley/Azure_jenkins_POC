# HMCTS cft-workspace

Date: 7 December 2026. Source: the public mirror [uk-gov-mirror/hmcts.cft-workspace](https://github.com/uk-gov-mirror/hmcts.cft-workspace) at `bfd7fa35` (23 September 2026). The live repository is [hmcts/cft-workspace](https://github.com/hmcts/cft-workspace). Reading it needs a GitHub token that has been granted access to the `hmcts` organisation. If the live copy has moved on, follow its own `README.md` and `docs/how-to/set-up-mcp-servers.md`.

This is option 6 in [LOG-ACCESS-OPTIONS.md](LOG-ACCESS-OPTIONS.md): Claude calls `build.hmcts.net` on the VPN's internal address with the developer's Jenkins API token. It is a different setup from this proof of concept. This repository's chat reads published summaries from Azure Blob Storage and does not call Jenkins.

## What the workspace is

`cft-workspace` is a scaffold for CFT engineers. The repository itself holds a devcontainer, scripts, Claude Code and Codex configuration, and documentation. Application source is listed in `workspace.yaml` and cloned on demand into `apps/`, `libs/`, and `platops/`. Those clones are separate git repositories. The workspace does not track their files.

From the workspace root, Claude Code loads `CLAUDE.md`, the shared skills under `.claude/skills/`, and the MCP servers in `.mcp.json`. Codex loads the same guidance through `AGENTS.md` and `.codex/`. Skills such as `/cft-explain` and `/cft-ccd-find-feature` answer from generated indexes (`INDEX.md`, `DOCS.md`) and from the clones. A team's own skills live in `apps/<product>/.claude/` and are installed only by the people who want them.

Cross-repo search and the documentation skills work with no Jenkins credential. Jenkins, Jira, and Confluence are optional MCP servers.

## How it gets Jenkins logs into Claude

`.mcp.json` starts `ghcr.io/lanbaoshen/mcp-jenkins:latest` as a local stdio server. The container reads `.claude/.jenkins.env`, which is gitignored. That file holds:

- `JENKINS_URL=https://build.hmcts.net/`
- `JENKINS_USERNAME`, your Entra object id
- `JENKINS_PASSWORD`, a Jenkins API token created while you are signed in
- `JENKINS_TIMEOUT=30`
- `JENKINS_VERIFY_SSL=true`

The server is started with `--network host`. On the F5 VPN, inside the devcontainer, `build.hmcts.net` resolves to an internal `10.x` address and the API answers. A normal bridge container resolves the public application proxy instead. The proxy returns a Microsoft sign-in page, often with HTTP 200, and the Jenkins client then fails while parsing that HTML as JSON. The workspace docs say that error looks like a bad token and is the route.

The Jenkins server gives the agent build status, console logs (`get_build_console_output`), and test reports. It returns the console as Jenkins stored it. This repository's `redact.py` is not on that path. `DTS CFT Developers` can read, and can also build and cancel. Adding `--read-only` to the server args stops the agent triggering builds. The token itself still carries whatever Jenkins allows that user to do.

A dropped VPN can look like an authentication failure: reads come back as HTTP 302 to an Entra login page.

## Before you start

You need:

- A GitHub account that can clone `hmcts` repositories, with an SSH key. `ssh -T git@github.com` should greet you by name.
- The GitHub CLI (`gh auth login`), and the token authorised for the `hmcts` organisation when GitHub asks for SSO.
- Azure CLI (`az login`) and access to the `hmctsprod` container registry (`az acr login --name hmctsprod`), so the devcontainer image can be pulled.
- Docker, and VS Code with the Dev Containers extension. The host-only path below uses the Docker CLI and does not need VS Code.
- The F5 VPN from [portal.platform.hmcts.net](https://portal.platform.hmcts.net/). `DTS CFT Developers` or `DTS SDS Developers` is the usual group that grants it. Connect the VPN before you open the devcontainer.
- Claude Code. The devcontainer installs it. On the host, install it yourself and start it from the workspace root.
- A Jenkins login. Sign-in is Entra ID. If it fails, the workspace docs say to check the same developer group, plus any team group.

## Set up the workspace

1. Connect the F5 VPN.

2. On the host:

```bash
gh auth login
az login
az acr login --name hmctsprod
ssh -T git@github.com
```

3. Clone and open:

```bash
git clone git@github.com:hmcts/cft-workspace.git
cd cft-workspace
code .
```

Accept **Reopen in Container**. The post-create hook checks `gh auth status`, runs `./scripts/bootstrap` to clone every entry in `workspace.yaml`, then runs `./scripts/doctor`.

On the host, without VS Code, run `./scripts/bootstrap` and then `./scripts/doctor` yourself.

4. Confirm the clones exist. `./scripts/doctor` checks that the directories are real clones. On macOS, a bootstrap that prints "bootstrap complete" can still have created empty directories. If doctor reports that, fix the manifest parsing the workspace docs describe and run bootstrap again.

5. Start Claude Code from the workspace root and trust the folder. Try a skill that does not need Jenkins:

```text
/cft-explain callbacks
```

`/repo-doctor` checks the workspace. Code search is `./scripts/grep` from a shell.

## Connect Jenkins

1. In a browser, open `https://build.hmcts.net/` and sign in when Microsoft asks.

2. Open your profile, then **Security**. The URL contains your Entra object id:

```text
https://build.hmcts.net/user/<object-id>/security/
```

3. Under **API Token**, add a token, name it, and copy the value. Jenkins shows it once. Set an expiry if the page offers one.

4. In the workspace:

```bash
cp .claude/.jenkins.env.example .claude/.jenkins.env
```

5. Put these lines in `.claude/.jenkins.env`. The username is the object id from the Security URL. The password is the API token, not your Entra password.

```text
JENKINS_URL=https://build.hmcts.net/
JENKINS_USERNAME=<entra-object-id>
JENKINS_PASSWORD=<jenkins-api-token>
JENKINS_TIMEOUT=30
JENKINS_VERIFY_SSL=true
```

`.gitignore` excludes `/.claude/*.env`. That is what keeps the token out of a commit. Do not paste the token into a document or a commit message.

6. Confirm `.mcp.json` still starts the Jenkins server with `--network host` and `--env-file .claude/.jenkins.env`. Both are in the committed file. To stop the agent starting builds, add `--read-only` to that server's args, beside `--transport`. The workspace docs give that flag for this purpose.

7. Restart Claude Code so it reloads MCP servers. In the session:

```text
/mcp
```

`jenkins` should be connected. Ask for the status of a `pcs-api` build. That is the check the workspace docs use to show the server is authenticated, not merely launched.

## When Jenkins calls fail

- `Expecting value: line 3 column 1` means the container reached the public proxy and got a sign-in page. Confirm `--network host` is in `.mcp.json`, and that the VPN was connected before the devcontainer started. Rebuild the container, or run `.devcontainer/refresh-dns.sh`, when internal names do not resolve. The same parse error also happens when the proxy session has expired: `curl -sI https://build.hmcts.net/api/json` then shows `302` to `login.microsoftonline.com`. Sign in again in a browser.
- HTTP 401 means the username is not the object-id GUID, or the password is the Entra password rather than the API token.
- HTTP 403 on a write means the token's group cannot do that. `DTS CFT Developers` can build and cancel. `run_groovy_script` needs `DTS Platform Operations`.
- A tool that was working and then starts returning 302, while `az` and public GitHub still work, is a dropped VPN. Reconnect it before changing the token.
- `get_build_console_output` sees one log for every parallel branch. A line such as `BUILD SUCCESSFUL` can come from a different stage than the one you meant. Match a message that only that stage prints.

## What this leaves unchanged

The Jenkins token stays in `.claude/.jenkins.env` on the machine that runs Claude. The server can see every job that user can see. Console text reaches the model without this repository's redaction. claude.ai in the browser is not this path: the server runs on the laptop, on the VPN.

Pushing a redacted summary to blob storage, which is what this proof of concept does, stays a separate route. It does not need the VPN or a Jenkins token.
