output "jenkins_url" {
  value = "${local.public_url}/"
}

output "resource_group" {
  value = azurerm_resource_group.poc.name
}

output "vm_name" {
  value = azurerm_linux_virtual_machine.poc.name
}

output "key_vault_name" {
  value = azurerm_key_vault.poc.name
}

output "storage_account_name" {
  value = azurerm_storage_account.summaries.name
}

output "storage_container_name" {
  value = azurerm_storage_container.summaries.name
}

output "entra_client_id" {
  value = azuread_application.jenkins.client_id
}

output "mcp_client_id" {
  description = "BUNDLE_BLOB_CLIENT_ID in pipeline/bundle-target.env."
  value       = azuread_application.mcp.client_id
}

output "group_ids" {
  value = {
    users           = azuread_group.users.object_id
    admins          = azuread_group.admins.object_id
    developers      = azuread_group.developers.object_id
    summary_readers = azuread_group.summary_readers.object_id
  }
}

output "test_users" {
  description = "Passwords are in Key Vault as seed-builder-password and mcp-reader-password."
  value = {
    for name, user in azuread_user.test : name => {
      upn       = user.user_principal_name
      object_id = user.object_id
    }
  }
}
