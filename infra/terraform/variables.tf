variable "tenant_id" {
  description = "Entra ID tenant that holds the app registration, groups, and test users."
  type        = string
}

variable "subscription_id" {
  description = "Azure subscription for every azurerm resource."
  type        = string
}

variable "location" {
  description = "Azure region."
  type        = string
  default     = "uksouth"
}

variable "name_prefix" {
  description = "Names every resource. Becomes the DNS label <prefix>.<location>.cloudapp.azure.com, the storage account <prefix>sa, and the Key Vault <prefix>-kv."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9]{2,19}$", var.name_prefix))
    error_message = "Use 3 to 20 lowercase letters and digits, starting with a letter. The storage account name allows nothing else."
  }
}

variable "use_spot" {
  description = "Run the VM as Spot, deallocated on eviction. A free trial has too little Spot quota for a D4s v5, so set false there."
  type        = bool
  default     = true
}

variable "vm_size" {
  description = "VM size. The Ruby, Chromium, and Cucumber agent needs about 16 GB."
  type        = string
  default     = "Standard_D4s_v5"
}

variable "os_disk_size_gb" {
  description = "OS disk size. The agent image alone is about 4 GB."
  type        = number
  default     = 64
}

variable "auto_shutdown_time" {
  description = "Daily shutdown time, HHMM, in auto_shutdown_timezone."
  type        = string
  default     = "2200"
}

variable "auto_shutdown_timezone" {
  description = "Windows time zone name for the shutdown schedule."
  type        = string
  default     = "GMT Standard Time"
}

variable "summary_retention_days" {
  description = "The lifecycle rule deletes blobs under HwF/ after this many days."
  type        = number
  default     = 30
}

variable "budget_amount" {
  description = "Monthly budget in the subscription's billing currency."
  type        = number
  default     = 20
}

variable "budget_contact_email" {
  description = "Receives the budget alerts."
  type        = string
}

variable "repo_url" {
  description = "Repository that cloud-init clones onto the VM."
  type        = string
  default     = "https://github.com/pyardley/Azure_jenkins_POC.git"
}

variable "repo_ref" {
  description = "Branch or tag that cloud-init checks out."
  type        = string
  default     = "main"
}
