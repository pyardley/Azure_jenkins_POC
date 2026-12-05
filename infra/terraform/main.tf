resource "azurerm_resource_group" "poc" {
  name     = "${var.name_prefix}-rg"
  location = var.location
}

resource "azurerm_virtual_network" "poc" {
  name                = "${var.name_prefix}-vnet"
  location            = azurerm_resource_group.poc.location
  resource_group_name = azurerm_resource_group.poc.name
  address_space       = ["10.40.0.0/16"]
}

resource "azurerm_subnet" "vm" {
  name                 = "vm"
  resource_group_name  = azurerm_resource_group.poc.name
  virtual_network_name = azurerm_virtual_network.poc.name
  address_prefixes     = ["10.40.1.0/24"]

  # The names stay the same when the network is replaced, so Terraform would
  # not otherwise notice the subnet went with it.
  lifecycle {
    replace_triggered_by = [azurerm_virtual_network.poc.id]
  }
}

# 80 for the Let's Encrypt challenge and the redirect, 443 for Caddy. SSH is
# closed: use az vm run-command.
resource "azurerm_network_security_group" "vm" {
  name                = "${var.name_prefix}-nsg"
  location            = azurerm_resource_group.poc.location
  resource_group_name = azurerm_resource_group.poc.name

  security_rule {
    name                       = "allow-http-https"
    priority                   = 100
    direction                  = "Inbound"
    access                     = "Allow"
    protocol                   = "Tcp"
    source_port_range          = "*"
    destination_port_ranges    = ["80", "443"]
    source_address_prefix      = "Internet"
    destination_address_prefix = "*"
  }
}

resource "azurerm_subnet_network_security_group_association" "vm" {
  subnet_id                 = azurerm_subnet.vm.id
  network_security_group_id = azurerm_network_security_group.vm.id
}

resource "azurerm_public_ip" "vm" {
  name                = "${var.name_prefix}-pip"
  location            = azurerm_resource_group.poc.location
  resource_group_name = azurerm_resource_group.poc.name
  allocation_method   = "Static"
  sku                 = "Standard"
  domain_name_label   = var.name_prefix
}

resource "azurerm_network_interface" "vm" {
  name                = "${var.name_prefix}-nic"
  location            = azurerm_resource_group.poc.location
  resource_group_name = azurerm_resource_group.poc.name

  ip_configuration {
    name                          = "primary"
    subnet_id                     = azurerm_subnet.vm.id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = azurerm_public_ip.vm.id
  }
}

# Azure requires an admin key. Port 22 is closed and the private key is
# never output, so it exists only in the Terraform state.
resource "tls_private_key" "vm_admin" {
  algorithm = "RSA"
  rsa_bits  = 4096
}

resource "azurerm_linux_virtual_machine" "poc" {
  # The region is in the name because Entra keeps a VM's managed identity,
  # with its region, after a failed create. Reusing the name in another
  # region then fails with AlreadyExistServicePrincipalInDifferentRegion.
  name                  = "${var.name_prefix}-vm-${var.location}"
  computer_name         = "${var.name_prefix}-vm"
  location              = azurerm_resource_group.poc.location
  resource_group_name   = azurerm_resource_group.poc.name
  size                  = var.vm_size
  network_interface_ids = [azurerm_network_interface.vm.id]

  priority        = var.use_spot ? "Spot" : "Regular"
  eviction_policy = var.use_spot ? "Deallocate" : null
  max_bid_price   = var.use_spot ? -1 : null

  admin_username                  = "azureuser"
  disable_password_authentication = true

  admin_ssh_key {
    username   = "azureuser"
    public_key = tls_private_key.vm_admin.public_key_openssh
  }

  identity {
    type = "SystemAssigned"
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "StandardSSD_LRS"
    disk_size_gb         = var.os_disk_size_gb
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "server"
    version   = "latest"
  }

  custom_data = base64encode(templatefile("${path.module}/../cloud-init.yaml", {
    repo_url             = var.repo_url
    repo_ref             = var.repo_ref
    key_vault_name       = azurerm_key_vault.poc.name
    public_fqdn          = local.fqdn
    public_url           = local.public_url
    tenant_id            = var.tenant_id
    client_id            = azuread_application.jenkins.client_id
    users_group_id       = azuread_group.users.object_id
    admins_group_id      = azuread_group.admins.object_id
    developers_group_id  = azuread_group.developers.object_id
    seed_user_oid        = azuread_user.test["seed-builder"].object_id
    mcp_reader_oid       = azuread_user.test["mcp-reader"].object_id
    storage_account_name = azurerm_storage_account.summaries.name
    storage_container    = azurerm_storage_container.summaries.name
  }))
}

resource "azurerm_dev_test_global_vm_shutdown_schedule" "poc" {
  virtual_machine_id    = azurerm_linux_virtual_machine.poc.id
  location              = azurerm_resource_group.poc.location
  enabled               = true
  daily_recurrence_time = var.auto_shutdown_time
  timezone              = var.auto_shutdown_timezone

  notification_settings {
    enabled = false
  }
}

resource "azurerm_consumption_budget_subscription" "poc" {
  name            = "${var.name_prefix}-budget"
  subscription_id = "/subscriptions/${var.subscription_id}"
  amount          = var.budget_amount
  time_grain      = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01'T'00:00:00Z", plantimestamp())
  }

  notification {
    enabled        = true
    operator       = "GreaterThanOrEqualTo"
    threshold      = 80
    threshold_type = "Actual"
    contact_emails = [var.budget_contact_email]
  }

  notification {
    enabled        = true
    operator       = "GreaterThanOrEqualTo"
    threshold      = 100
    threshold_type = "Forecasted"
    contact_emails = [var.budget_contact_email]
  }

  lifecycle {
    ignore_changes = [time_period]
  }
}
