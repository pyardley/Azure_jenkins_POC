# Azure setup before Terraform

Do these steps once, before the Terraform in `AZURE-POC-PLAN.md` can run. At the end you will have a subscription ID, a tenant ID, and a name prefix.

## 1. Have a personal Azure subscription

The plan builds in a personal subscription and tenant, not the HMCTS ones.

- If you already have one (Pay-As-You-Go, Visual Studio, or a free account), use it.
- If not, sign up at [azure.microsoft.com/free](https://azure.microsoft.com/free) with a personal Microsoft account. You get $200 of credit for 30 days. Signing up also creates a new tenant (directory) with you as Global Administrator. Terraform needs that role to create the app registration, the groups, and the admin consent.

Do not use a work account. In an HMCTS tenant you will not have the rights to create app registrations or grant consent.

## 2. Install the tools

In PowerShell:

```powershell
winget install -e --id Microsoft.AzureCLI
winget install -e --id Hashicorp.Terraform
```

Open a new terminal afterwards, so the new PATH is picked up.

## 3. Sign in and read the two IDs

```powershell
az login
az account list --query "[].{name:name, subscriptionId:id, tenantId:tenantId, default:isDefault}" -o table
```

`az login` opens a browser. If it lists more than one subscription, choose the personal one and make it the default:

```powershell
az account set --subscription "<subscription id>"
az account show --query "{subscriptionId:id, tenantId:tenantId, user:user.name}" -o table
```

The subscription ID and the tenant ID are both GUIDs. Neither is a secret, but they go in a gitignored `terraform.tfvars`, not in this public repository.

## 4. Check you have the rights

```powershell
az role assignment list --assignee (az ad signed-in-user show --query id -o tsv) --scope "/subscriptions/<subscription id>" --query "[].roleDefinitionName" -o tsv
```

You need:

- **Owner** on the subscription. Terraform creates role assignments, and Contributor cannot. A free account makes you Owner.
- **Global Administrator** in the tenant. You have it if the sign-up created the tenant.

## 5. Check the VM size and quota in your region

A free trial may not be offered a size at all in a region. Check that `Standard_D4s_v5` has no restrictions:

```powershell
az vm list-skus --location uksouth --size Standard_D4s_v5 --all --query "[].{name:name, restrictions:restrictions[].reasonCode}" -o json
```

`NotAvailableForSubscription` means pick another region. This trial got it in UK South, so the POC runs in Sweden Central (`location = "swedencentral"` in `terraform.tfvars`).

Then check the quota there:

```powershell
az vm list-usage --location swedencentral --query "[?contains(name.value,'lowPriority') || contains(name.value,'standardDSv5Family')].{name:name.localizedValue, used:currentValue, limit:limit}" -o table
```

The D4s v5 needs 4 vCPUs. If the Spot ("low priority") limit is below 4, do one of these:

- Ask for an increase in the portal: Quotas, then Compute.
- Set `use_spot = false` in Terraform. On-demand costs about $0.22 an hour instead of $0.04.

Also register the providers Terraform needs:

```powershell
foreach ($ns in 'Microsoft.Compute','Microsoft.Network','Microsoft.Storage','Microsoft.KeyVault','Microsoft.Consumption','Microsoft.ManagedIdentity','Microsoft.DevTestLab') { az provider register --namespace $ns --wait }
```

## 6. Choose a name prefix

The prefix names everything, so it has to fit the strictest rule:

| Resource | Name | Rule |
| :--- | :--- | :--- |
| DNS label | `<prefix>.<location>.cloudapp.azure.com` | Lowercase letters, digits, and hyphens. Unique in the region |
| Storage account | `<prefix>sa` | 3 to 24 lowercase letters and digits only. Globally unique |
| Key Vault | `<prefix>-kv` | 3 to 24 characters. Globally unique |

Use something short, lowercase, and unlikely to be taken, such as `hwfpocpy`. Check that the storage account name is free:

```powershell
az storage account check-name --name hwfpocpysa --query nameAvailable
```

Key Vault has no equivalent check. If a name is taken, Terraform fails early. Change the prefix and run it again.

## What Terraform needs from these steps

1. Subscription ID
2. Tenant ID
3. Name prefix
4. Spot or on-demand (`use_spot`)

Terraform also creates the two test users, `seed-builder` and `mcp-reader`, in the tenant with the `azuread` provider. `az login` has to be done by a person at the browser.

## 7. Deploy

```powershell
cd infra/terraform
copy terraform.tfvars.example terraform.tfvars   # then fill in the four values
terraform init
terraform plan "-out=poc.tfplan"
terraform apply poc.tfplan
```

Quote `"-out=poc.tfplan"` in Windows PowerShell, which otherwise splits the argument at the dot.

The state file holds every generated secret in plain text. It stays in `infra/terraform/` and is gitignored. Do not commit it or copy it anywhere shared.

If `terraform init` fails with "connection was forcibly closed" on an IPv6 address, download the providers over IPv4 into a local mirror and point init at it:

```powershell
$mirror = "$env:TEMP\tf-mirror"
$set = @{ azurerm='5.16.0'; azuread='3.10.0'; random='3.9.1'; time='0.14.2'; tls='4.4.2' }
foreach ($n in $set.Keys) {
  $d = "$mirror\registry.terraform.io\hashicorp\$n"
  New-Item -ItemType Directory -Force $d | Out-Null
  $meta = curl.exe -4 -fsS "https://registry.terraform.io/v1/providers/hashicorp/$n/$($set[$n])/download/windows/amd64" | ConvertFrom-Json
  curl.exe -4 -fsS -o "$d\$($meta.filename)" $meta.download_url
}
terraform init "-plugin-dir=$mirror"
```

### What happens on the VM

cloud-init installs Docker and clones `repo_url` at `repo_ref` into `/opt/hwf-poc`. The `hwf-poc` systemd unit then runs at every boot:

1. `/usr/local/sbin/hwf-env.sh` gets a Key Vault token from IMDS and writes `/opt/hwf-poc/.env`. It retries for ten minutes, because the VM can start before its Key Vault role takes effect.
2. `docker compose -f compose.yaml -f compose.azure.yaml up -d --build` starts the stack. The first build of the agent image takes a while.

The VM does not pull new commits by itself. To deploy a change:

```powershell
az vm run-command invoke -g hwfpocpy-rg -n hwfpocpy-vm-swedencentral --command-id RunShellScript --scripts "cd /opt/hwf-poc && git pull && systemctl restart hwf-poc"
```

To read a secret, for example the seed-builder password for a browser sign-in:

```powershell
az keyvault secret show --vault-name hwfpocpy-kv --name seed-builder-password --query value -o tsv
```

### Stop and start

The VM shuts down at 22:00 UK time every day. Stop it yourself between sessions, so that only the disk and the IP are charged:

```powershell
az vm deallocate -g hwfpocpy-rg -n hwfpocpy-vm-swedencentral
az vm start -g hwfpocpy-rg -n hwfpocpy-vm-swedencentral
```

`terraform destroy` removes everything, including the Entra app registration, groups, and test users.
