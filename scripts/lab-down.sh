# Usage: source scripts/lab-down.sh [lab_num]
# Example: source scripts/lab-down.sh 07   (or just: source scripts/lab-down.sh)

if [ -n "$1" ]; then
  TARGET_RG="rg-sd-lab${1}"
elif [ -n "$LAB_RG" ]; then
  TARGET_RG="$LAB_RG"
else
  echo "Usage: source scripts/lab-down.sh <lab_num>"
  return 1
fi

echo "Deleting resource group: $TARGET_RG ..."
az group delete --name "$TARGET_RG" --yes || return 1

unset VM_IP LAB_RG TARGET_RG
echo "Remaining resource groups:"
az group list -o table
echo "Remaining VMs:"
az vm list -d -o table
