# Usage: source scripts/lab-up.sh <lab_num> <vm_name> [vm_size]
# Example: source scripts/lab-up.sh 07 vm-shard-lab07

LAB_NUM="${1:?Usage: source scripts/lab-up.sh <lab_num> <vm_name> [vm_size]}"
VM_NAME="${2:?Usage: source scripts/lab-up.sh <lab_num> <vm_name> [vm_size]}"
VM_SIZE="${3:-Standard_B2ats_v2}"
export LAB_RG="rg-sd-lab${LAB_NUM}"

az group create --name "$LAB_RG" --location centralindia --tags project=system-design lab="$LAB_NUM" -o table || return 1
az vm create --resource-group "$LAB_RG" --name "$VM_NAME" --image Ubuntu2404 --size "$VM_SIZE" --admin-username azureuser --generate-ssh-keys --public-ip-sku Standard -o table || return 1
az vm open-port --resource-group "$LAB_RG" --name "$VM_NAME" --port 8000 -o table || return 1

export VM_IP=$(az vm show -d -g "$LAB_RG" -n "$VM_NAME" --query publicIps -o tsv)
echo "Ready! LAB_RG=$LAB_RG | VM_IP=$VM_IP"
echo "SSH with: ssh -o StrictHostKeyChecking=accept-new azureuser@\$VM_IP"
