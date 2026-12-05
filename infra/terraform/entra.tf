data "azuread_client_config" "current" {}

data "azuread_domains" "initial" {
  only_initial = true
}

data "azuread_application_published_app_ids" "well_known" {}

resource "azuread_service_principal" "msgraph" {
  client_id    = data.azuread_application_published_app_ids.well_known.result["MicrosoftGraph"]
  use_existing = true
}

locals {
  fqdn         = "${var.name_prefix}.${var.location}.cloudapp.azure.com"
  public_url   = "https://${local.fqdn}"
  user_domain  = data.azuread_domains.initial.domains[0].domain_name
  deployer_oid = data.azuread_client_config.current.object_id

  # Application permissions. An API-token request makes the Entra ID plugin
  # look the user up by object ID, which needs User.ReadBasic.All.
  graph_app_roles = ["GroupMember.Read.All", "User.ReadBasic.All"]
  # Delegated sign-in scopes. offline_access and User.Read are left out: the
  # plugin README says they cause a consent prompt at every sign-in.
  graph_scopes = ["openid", "profile", "email"]
}

# One registration for both sign-in layers, as production uses
# jenkins-app-proxy-app-id for the application proxy and the Jenkins plugin.
resource "azuread_application" "jenkins" {
  display_name            = "hwf-jenkins-poc"
  sign_in_audience        = "AzureADMyOrg"
  group_membership_claims = ["SecurityGroup"]
  owners                  = [local.deployer_oid]

  web {
    redirect_uris = [
      "${local.public_url}/oauth2/callback",
      "${local.public_url}/securityRealm/finishLogin",
    ]

    implicit_grant {
      id_token_issuance_enabled = true
    }
  }

  required_resource_access {
    resource_app_id = data.azuread_application_published_app_ids.well_known.result["MicrosoftGraph"]

    dynamic "resource_access" {
      for_each = local.graph_app_roles
      content {
        id   = azuread_service_principal.msgraph.app_role_ids[resource_access.value]
        type = "Role"
      }
    }

    dynamic "resource_access" {
      for_each = local.graph_scopes
      content {
        id   = azuread_service_principal.msgraph.oauth2_permission_scope_ids[resource_access.value]
        type = "Scope"
      }
    }
  }
}

resource "azuread_service_principal" "jenkins" {
  client_id = azuread_application.jenkins.client_id
  owners    = [local.deployer_oid]
}

# Admin consent for the application permissions.
resource "azuread_app_role_assignment" "graph" {
  for_each            = toset(local.graph_app_roles)
  app_role_id         = azuread_service_principal.msgraph.app_role_ids[each.value]
  principal_object_id = azuread_service_principal.jenkins.object_id
  resource_object_id  = azuread_service_principal.msgraph.object_id
}

# Admin consent for the delegated scopes, for every user in the tenant.
resource "azuread_service_principal_delegated_permission_grant" "graph" {
  service_principal_object_id          = azuread_service_principal.jenkins.object_id
  resource_service_principal_object_id = azuread_service_principal.msgraph.object_id
  claim_values                         = local.graph_scopes
}

# Public client for the MCP's device-code sign-in in Docker. It can ask only for
# Azure Storage, so the refresh token cached in the mcp_auth volume cannot be
# used for other Azure services, unlike the Azure CLI's client.
resource "azuread_service_principal" "storage" {
  client_id    = data.azuread_application_published_app_ids.well_known.result["AzureStorage"]
  use_existing = true
}

resource "azuread_application" "mcp" {
  display_name                   = "hwf-summaries-mcp"
  sign_in_audience               = "AzureADMyOrg"
  fallback_public_client_enabled = true
  owners                         = [local.deployer_oid]

  public_client {
    redirect_uris = ["https://login.microsoftonline.com/common/oauth2/nativeclient"]
  }

  required_resource_access {
    resource_app_id = data.azuread_application_published_app_ids.well_known.result["AzureStorage"]

    resource_access {
      id   = azuread_service_principal.storage.oauth2_permission_scope_ids["user_impersonation"]
      type = "Scope"
    }
  }

  required_resource_access {
    resource_app_id = data.azuread_application_published_app_ids.well_known.result["MicrosoftGraph"]

    dynamic "resource_access" {
      for_each = ["openid", "profile", "offline_access"]
      content {
        id   = azuread_service_principal.msgraph.oauth2_permission_scope_ids[resource_access.value]
        type = "Scope"
      }
    }
  }
}

resource "azuread_service_principal" "mcp" {
  client_id = azuread_application.mcp.client_id
  owners    = [local.deployer_oid]
}

resource "azuread_service_principal_delegated_permission_grant" "mcp_storage" {
  service_principal_object_id          = azuread_service_principal.mcp.object_id
  resource_service_principal_object_id = azuread_service_principal.storage.object_id
  claim_values                         = ["user_impersonation"]
}

resource "azuread_service_principal_delegated_permission_grant" "mcp_graph" {
  service_principal_object_id          = azuread_service_principal.mcp.object_id
  resource_service_principal_object_id = azuread_service_principal.msgraph.object_id
  claim_values                         = ["openid", "profile", "offline_access"]
}

resource "azuread_application_password" "jenkins" {
  application_id = azuread_application.jenkins.id
  display_name   = "oauth2-proxy and Jenkins"
}

resource "random_password" "test_user" {
  for_each    = toset(["seed-builder", "mcp-reader"])
  length      = 24
  min_upper   = 2
  min_lower   = 2
  min_numeric = 2
  # Typed or pasted into the Microsoft sign-in page, where % and = were
  # mangled. Upper, lower, and digits meet Entra's complexity rule.
  special = false
}

# seed-builder queues the seeded builds. mcp-reader is in no group and gets a
# direct read-only grant in jenkins/casc/security-entra.yaml.
resource "azuread_user" "test" {
  for_each                    = random_password.test_user
  user_principal_name         = "${each.key}@${local.user_domain}"
  display_name                = each.key
  mail_nickname               = each.key
  password                    = each.value.result
  disable_password_expiration = true
}

# Layer 1. oauth2-proxy admits members of this group only, as the application
# proxy admits the tenant in production. Jenkins then decides what each one
# can do, so mcp-reader passes the proxy and is refused a build.
resource "azuread_group" "users" {
  display_name     = "hwf-poc-users"
  description      = "Passes oauth2-proxy to reach the POC Jenkins sign-in."
  security_enabled = true
  owners           = [local.deployer_oid]
  members = [
    local.deployer_oid,
    azuread_user.test["seed-builder"].object_id,
    azuread_user.test["mcp-reader"].object_id,
  ]
}

resource "azuread_group" "admins" {
  display_name     = "hwf-poc-admins"
  description      = "Overall/Administer on the POC Jenkins."
  security_enabled = true
  owners           = [local.deployer_oid]
  members          = [local.deployer_oid]
}

resource "azuread_group" "developers" {
  display_name     = "hwf-poc-developers"
  description      = "Read, build, cancel, and workspace on the POC Jenkins."
  security_enabled = true
  owners           = [local.deployer_oid]
  members = [
    local.deployer_oid,
    azuread_user.test["seed-builder"].object_id,
  ]
}

resource "azuread_group" "summary_readers" {
  description      = "Storage Blob Data Reader on the build-summaries container."
  display_name     = "hwf-poc-summary-readers"
  security_enabled = true
  owners           = [local.deployer_oid]
  members          = [local.deployer_oid]
}
