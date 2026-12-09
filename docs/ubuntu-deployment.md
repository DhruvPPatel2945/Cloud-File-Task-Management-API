# Phase 10 — Local Ubuntu VM Deployment (VirtualBox / WSL2 + SSH + systemd)

Zero-cost local Linux VM deployment workflow using Ubuntu 24.04 LTS, Docker Engine, SSH key authentication, and `systemd`.

## 1. Create the Ubuntu VM (WSL2 or VirtualBox)

### Option A: WSL2 (Fastest on Windows 11)
From an elevated or standard PowerShell prompt:
```powershell
wsl --install -d Ubuntu-24.04
```
Create a Linux user when prompted, then verify `systemd` is enabled inside `/etc/wsl.conf`:
```ini
[boot]
systemd=true
```
Restart WSL (`wsl --shutdown`) so `systemd` starts as PID 1.

### Option B: VirtualBox
1. Download Ubuntu Server 24.04 LTS ISO.
2. Create a VM with 2 vCPU, 2–4 GB RAM, 20 GB disk, and Bridged or NAT + Port Forwarding (`Host 2222 -> Guest 22`, `Host 8443 -> Guest 443`).
3. Install OpenSSH Server during Ubuntu setup.

## 2. Generate an SSH Key on Windows
```powershell
ssh-keygen -t ed25519 -C "cloud-task-api-vm"
type $env:USERPROFILE\.ssh\id_ed25519.pub
```
Copy your public key into `/home/deploy/.ssh/authorized_keys` on the VM (after step 3).

## 3. Provision Ubuntu VM (`setup-vm.sh`)
Copy `deploy/ubuntu/setup-vm.sh` and `deploy/ubuntu/cloud-task-api.service` to the VM and run:
```bash
sudo bash setup-vm.sh
```
This installs Docker Engine + Compose v2, configures UFW (`22`, `80`, `443`), creates non-root user `deploy` in the `docker` group, and installs `cloud-task-api.service` for automatic startup on reboot.

## 4. Clone & Deploy Over SSH
From Windows (using Git Bash or WSL) or directly via SSH:
```bash
VM_HOST=<VM_IP> VM_USER=deploy bash deploy/ubuntu/deploy-over-ssh.sh
```
Or manually over SSH:
```bash
ssh deploy@<VM_IP>
git clone https://github.com/DhruvPPatel2945/Cloud-File-Task-Management-API.git /opt/cloud-task-api
cd /opt/cloud-task-api
cp .env.example .env
# Generate a random 64-hex JWT_SECRET_KEY in .env
docker compose up -d --wait db floci
docker compose up -d --build --wait
docker compose exec -T api alembic upgrade head
```

## 5. Verify from Windows & Manage via systemd
```powershell
Invoke-RestMethod http://<VM_IP>:8000/health
```
On the VM:
```bash
sudo systemctl status cloud-task-api
sudo systemctl restart cloud-task-api
docker compose logs -f api
```
