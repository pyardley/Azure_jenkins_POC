# Microsoft authentication for production Jenkins

The client can send a Microsoft Entra access token instead of the Jenkins user and API token. That token is what `build.hmcts.net` checks. A Jenkins API token never gets that far, because the Azure AD Application Proxy answers first with a redirect to `login.microsoftonline.com`.

Two things have to be true before a code change is enough.

The HMCTS application that fronts Jenkins has to let your account request a token for it. The sign-in page is that application. An HMCTS admin has to grant your sign-in, or a small app registration, permission to call it. After you sign in once, the client can keep a short-lived access token and send it as `Authorization: Bearer ...`. The proxy then forwards the request to Jenkins.

Jenkins itself still has to accept that forwarded call. The proxy uses the Microsoft token. Jenkins may still expect its own user. One request can carry only one `Authorization` header, so the client cannot send the Microsoft token and a Jenkins API token together. The platform team has to say whether the internal Jenkins trusts the proxy's signed-in user, or still demands a Jenkins credential.

The diagnosis MCP does not take this path. It reads the failure bundles on GitHub and sends no Jenkins or Microsoft credential. Postman and `publish_bundles.py` still call the local Jenkins API with a user and token. Pointing those callers at `build.hmcts.net` would mean replacing that basic auth with a Microsoft token, and the job path would have to change: they request `/job/<name>/...`, while the staff app is `/job/HMCTS_d_to_i/job/hwf-staffapp/job/master/`.

Claude in Chrome already uses your Microsoft sign-in and needs none of that. The token change is worth doing only after HMCTS confirms both the app permission and how the internal Jenkins identifies the caller.
