import hudson.init.InitMilestone
import hudson.model.Node
import hudson.model.User
import hudson.security.HudsonPrivateSecurityRealm
import hudson.slaves.DumbSlave
import hudson.slaves.JNLPLauncher
import hudson.slaves.RetentionStrategy
import jenkins.model.Jenkins
import jenkins.security.ApiTokenProperty

def installTokens = {
    def ensureToken = { String userId, String tokenName, String plain ->
        if (plain == null || plain.trim().isEmpty()) {
            throw new IllegalStateException("Missing API token for " + userId)
        }
        plain = plain.trim().toLowerCase()
        def localRealm = Jenkins.instance.securityRealm instanceof HudsonPrivateSecurityRealm
        def user = User.getById(userId, !localRealm)
        if (user == null) {
            throw new IllegalStateException("Jenkins user was not created: " + userId)
        }
        def prop = user.getProperty(ApiTokenProperty.class)
        if (prop == null) {
            prop = new ApiTokenProperty()
            user.addProperty(prop)
        }
        if (prop.tokenStore.findMatchingToken(plain) != null) {
            return
        }
        prop.tokenStore.tokenListSortedByName.findAll { it.name == tokenName }.each {
            prop.tokenStore.revokeToken(it.uuid)
        }
        prop.addFixedNewToken(tokenName, plain)
        user.save()
    }

    def readerId = System.getenv("MCP_READER_USER") ?: "mcp-reader"
    def seedId = System.getenv("SEED_USER") ?: "seed-builder"
    ensureToken(readerId, "mcp-reader", System.getenv("MCP_READER_API_TOKEN"))
    ensureToken(seedId, "seed-builder", System.getenv("SEED_API_TOKEN"))
    println("API tokens are installed for mcp-reader and seed-builder")
}

def installAgent = { String name, String description ->
    def jenkins = Jenkins.instance
    if (jenkins.getNode(name) == null) {
        def launcher = new JNLPLauncher(true)
        def node = new DumbSlave(name, "/home/jenkins/agent", launcher)
        node.setNumExecutors(1)
        node.setLabelString(name)
        node.setMode(Node.Mode.NORMAL)
        node.setRetentionStrategy(new RetentionStrategy.Always())
        node.setNodeDescription(description)
        jenkins.addNode(node)
    }
    def secret = jenkins.getNode(name).toComputer().getJnlpMac()
    if (secret == null || secret.trim().isEmpty()) {
        throw new IllegalStateException(name + " agent secret was empty")
    }
    def secretFile = new File("/var/jenkins_agent_secret/" + name + "/secret")
    secretFile.getParentFile().mkdirs()
    secretFile.setText(secret, "UTF-8")
    println(name + " agent secret written")
}

Thread.start {
    def ready = false
    for (int attempt = 0; attempt < 120; attempt++) {
        if (Jenkins.instance.getInitLevel() == InitMilestone.COMPLETED) {
            ready = true
            break
        }
        sleep(1000)
    }
    if (!ready) {
        println("Jenkins init timed out before the agent secret could be written")
        return
    }
    try {
        installTokens()
        installAgent("hwf", "Ruby agent for the hwf-publicapp fixture")
        installAgent("hwf-staffapp", "Ruby and Postgres agent for the hwf-staffapp fixture")
    } catch (Exception failure) {
        println("Jenkins init failed: " + failure.getClass().getName() + ": " + failure.message)
    }
}
