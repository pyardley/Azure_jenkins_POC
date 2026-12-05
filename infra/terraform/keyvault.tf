# The VM reads these at boot with its managed identity, so no secret is in
# cloud-init. They are also in the local Terraform state, which is gitignored.
resource "azurerm_key_vault" "poc" {
  name                       = "${var.name_prefix}-kv"
  location                   = azurerm_resource_group.poc.location
  resource_group_name        = azurerm_resource_group.poc.name
  tenant_id                  = var.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  soft_delete_retention_days = 7
  purge_protection_enabled   = false
}

resource "azurerm_role_assignment" "deployer_kv_officer" {
  scope                = azurerm_key_vault.poc.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = local.deployer_oid
}

resource "azurerm_role_assignment" "vm_kv_reader" {
  scope                = azurerm_key_vault.poc.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_linux_virtual_machine.poc.identity[0].principal_id
  principal_type       = "ServicePrincipal"
}

# A new role assignment can take a minute or two to apply to Key Vault.
resource "time_sleep" "kv_rbac" {
  depends_on      = [azurerm_role_assignment.deployer_kv_officer]
  create_duration = "90s"
}

resource "random_password" "jenkins_admin" {
  length  = 32
  special = false
}

# oauth2-proxy needs a 16, 24, or 32 byte cookie secret.
resource "random_password" "oauth2_proxy_cookie" {
  length  = 32
  special = false
}

# Jenkins API tokens are 11 plus 32 hex characters.
resource "random_id" "api_token" {
  for_each    = toset(["seed-builder", "mcp-reader"])
  byte_length = 16
}

locals {
  kv_secrets = {
    "entra-client-secret"        = azuread_application_password.jenkins.value
    "oauth2-proxy-cookie-secret" = random_password.oauth2_proxy_cookie.result
    "jenkins-admin-password"     = random_password.jenkins_admin.result
    "seed-builder-password"      = random_password.test_user["seed-builder"].result
    "mcp-reader-password"        = random_password.test_user["mcp-reader"].result
    "seed-api-token"             = "11${random_id.api_token["seed-builder"].hex}"
    "mcp-reader-api-token"       = "11${random_id.api_token["mcp-reader"].hex}"
  }
}

resource "azurerm_key_vault_secret" "poc" {
  for_each     = nonsensitive(toset(keys(local.kv_secrets)))
  name         = each.value
  value        = local.kv_secrets[each.value]
  key_vault_id = azurerm_key_vault.poc.id
  depends_on   = [time_sleep.kv_rbac]
}
