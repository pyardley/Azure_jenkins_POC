# MacBook: read the private build summaries

Claude on the Mac reads `pyardley/hwf-build-summaries` through the GitHub App **HwF build summaries**. Jenkins does not have to be running. The Mac does not need the token stored in `.env` on this PC.

The app key is not in git. Copying the project with `git pull` does not bring it across.

## 1. Update the project

On the Mac, open Terminal and go to the project:

```bash
cd /path/to/Jenkins_HwF_POC
git pull
```

The copy on the Mac has to include the GitHub App reader (`mcp-server/github_client.py` looking for `pipeline/github-app/`, and `cryptography` in `mcp-server/requirements.txt`). That change is on this PC and still has to be pushed before `git pull` will fetch it. Until then, the key folder on its own is not enough.

## 2. Copy the app folder

On this PC the folder is `pipeline/github-app/`. Copy that whole folder into the same place in the project on the Mac. It must contain:

- `private-key.pem`
- `app.env`

Use a USB stick or another private copy. Do not commit the folder, and do not send it by email or Slack.

Check both files are there:

```bash
test -f pipeline/github-app/private-key.pem && test -f pipeline/github-app/app.env && echo "app files present"
```

## 3. Rebuild the MCP image

Docker Desktop has to be running.

```bash
docker compose build mcp
```

## 4. Start Claude Code again

Quit Claude Code if it is already open, then start it from the project root:

```bash
cd /path/to/Jenkins_HwF_POC
claude
```

Trust the folder if asked. Approve the `jenkins` server from `.mcp.json`. In the session, run:

```text
/mcp
```

`jenkins` should be connected. Then:

```text
/jenkins-from-tools
```

The reply should list recent builds, including build 31. That means the app can read the private repository.
