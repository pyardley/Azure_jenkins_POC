# Option 2 in LOG-ACCESS-OPTIONS.md. Role-based access only: no account key,
# no SAS, no public blobs, and no private endpoint.
resource "azurerm_storage_account" "summaries" {
  name                            = "${var.name_prefix}sa"
  location                        = azurerm_resource_group.poc.location
  resource_group_name             = azurerm_resource_group.poc.name
  account_kind                    = "StorageV2"
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  access_tier                     = "Hot"
  min_tls_version                 = "TLS1_2"
  shared_access_key_enabled       = false
  allow_nested_items_to_be_public = false
  default_to_oauth_authentication = true
}

resource "azurerm_storage_container" "summaries" {
  name                  = "build-summaries"
  storage_account_id    = azurerm_storage_account.summaries.id
  container_access_type = "private"
}

locals {
  summaries_container_scope = "${azurerm_storage_account.summaries.id}/blobServices/default/containers/${azurerm_storage_container.summaries.name}"
}

resource "azurerm_storage_management_policy" "summaries" {
  storage_account_id = azurerm_storage_account.summaries.id

  rule {
    name    = "delete-old-summaries"
    enabled = true

    filters {
      blob_types   = ["blockBlob"]
      prefix_match = ["${azurerm_storage_container.summaries.name}/HwF/"]
    }

    actions {
      base_blob {
        delete_after_days_since_modification_greater_than = var.summary_retention_days
      }
    }
  }
}

# Writer: the VM's managed identity, through IMDS in the post step.
resource "azurerm_role_assignment" "vm_blob_writer" {
  scope                = local.summaries_container_scope
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_linux_virtual_machine.poc.identity[0].principal_id
  principal_type       = "ServicePrincipal"
}

# Reader: each developer's own Entra sign-in, through the MCP.
resource "azurerm_role_assignment" "summary_readers" {
  scope                = local.summaries_container_scope
  role_definition_name = "Storage Blob Data Reader"
  principal_id         = azuread_group.summary_readers.object_id
  principal_type       = "Group"
}
