# Remote Cursor EC2 Instance

This folder contains scripts to manage the EC2 instance used for remote cursor access with a **GUI desktop environment**.

The instance is configured with:
- **Ubuntu 22.04 LTS** with XFCE desktop environment
- **RDP server (xrdp)** for remote desktop access
- Ready for installing VS Code and Cursor

## Prerequisites

1. **AWS Credentials**: Make sure you have AWS credentials configured:
   ```bash
   aws configure
   ```

2. **IAM Permissions**: The `remotecursor_admin` role should have EC2 permissions (already configured in `../aws/remotecursor_admin_perms.yml`)

3. **Python Dependencies**: Install from the root requirements.txt:
   ```bash
   pip install -r ../requirements.txt
   ```

## Project Structure

```
remote_cursor/
├── create_or_update_instance.py  # Main script to create/manage EC2 instance
├── bootstrap.sh                  # Single script that installs everything
└── README.md                     # This file
```

## Creating/Updating the Instance

Run the script to create or update your EC2 instance:

```bash
python remote_cursor/create_or_update_instance.py
```

Or if executable:

```bash
./remote_cursor/create_or_update_instance.py
```

### What the Script Does

1. **Key Pair** (Optional - only needed for SSH): Creates or finds the SSH key pair
   - Saves the private key to `~/.ssh/remote_cursor_key.pem` (outside repo)
   - ⚠ Keep this file secure! It's your private key.
   - **Note**: SSH key is optional - you can use RDP without it

2. **Security Group**: Creates or finds a security group allowing:
   - **SSH (port 22)** - for terminal access
   - **RDP (port 3389)** - for remote desktop access
   - Currently allows from anywhere (0.0.0.0/0)
   - ⚠ Consider restricting to your IP for better security

3. **EC2 Instance**: 
   - Looks for an existing instance named "remote_cursor"
   - Creates a new one if it doesn't exist
   - Uses **Ubuntu 22.04 LTS** with desktop environment
   - Instance type: `t3.small` (2 vCPU, 2 GB RAM - good for GUI)
   - Automatically runs `bootstrap.sh` on first boot
   - Installs everything: XFCE desktop, RDP server, VS Code, Cursor, Docker
   - Starts the instance if it's stopped

4. **Connection Info**: Displays the public IP and RDP connection details

## Connecting to the Desktop

### From iPhone (Jump Desktop, Microsoft Remote Desktop)

1. **Open your RDP app** (Jump Desktop, Microsoft Remote Desktop, etc.)

2. **Add a new connection**:
   - **Host/Server**: The public IP shown by the script
   - **Username**: `ubuntu`
   - **Password**: `ChangeMe123!` (⚠ **CHANGE THIS after first login!**)
   - **Port**: `3389`
   - **Protocol**: RDP

3. **Connect** - You should see the XFCE desktop!

### From macOS/Windows

**macOS** (Microsoft Remote Desktop from App Store):
- Server: `<PUBLIC_IP>:3389`
- Username: `ubuntu`
- Password: `ChangeMe123!`

**Windows** (Built-in Remote Desktop):
- Open Remote Desktop Connection
- Computer: `<PUBLIC_IP>:3389`
- Username: `ubuntu`
- Password: `ChangeMe123!`

### First-Time Setup

1. **Wait 5-10 minutes** after instance creation for desktop setup to complete
2. Connect via RDP using the credentials above
3. **Change the password immediately**:
   - Open terminal in the desktop
   - Run: `passwd`
   - Enter new password

4. **VS Code and Cursor**: 
   - Already installed automatically by `bootstrap.sh`!
   - Just launch them from the desktop menu
   - If Cursor installation failed, you can install it manually:
     ```bash
     wget https://downloader.cursor.sh/linux/deb/x64 -O cursor.deb
     sudo dpkg -i cursor.deb
     ```

## SSH Access (Optional)

For terminal access or troubleshooting (if you created an SSH key):

```bash
ssh -i ~/.ssh/remote_cursor_key.pem ubuntu@<PUBLIC_IP>
```

**Note**: SSH is optional - RDP is the primary access method.

Check desktop setup progress:
```bash
tail -f /var/log/cloud-init-output.log
```

## Instance Details

- **AMI**: Ubuntu 22.04 LTS (latest)
- **Instance Type**: t3.small (2 vCPU, 2 GB RAM)
  - Note: You can change to `t3.micro` in the script for free tier, but GUI will be slower
- **Storage**: 8 GB gp3 (default)
- **Desktop**: XFCE (lightweight desktop environment)
- **Remote Desktop**: xrdp (RDP server)
- **User**: `ubuntu`

## Security Considerations

1. **Password**: 
   - ⚠ **CHANGE THE DEFAULT PASSWORD** (`ChangeMe123!`) immediately after first login
   - Use a strong password: `passwd` command in terminal

2. **SSH Key** (if created): 
   - The private key file is stored in `~/.ssh/remote_cursor_key.pem` (outside repo)
   - Never commit it to git
   - Keep backups in a secure location
   - **Note**: SSH key is optional - RDP doesn't require it

3. **Security Group**:
   - Currently allows SSH and RDP from anywhere (0.0.0.0/0)
   - To restrict to your IP, edit the security group in AWS Console:
     - EC2 → Security Groups → `remote_cursor_desktop`
     - Edit inbound rules
     - Change source from `0.0.0.0/0` to `Your.IP.Address/32`
   - This is especially important for RDP (port 3389)

4. **Instance**:
   - The instance is in the default VPC
   - Consider using a non-default VPC for production

## Stopping/Starting the Instance

The script will automatically start a stopped instance. To manually manage:

```bash
# Stop instance
aws ec2 stop-instances --instance-ids <INSTANCE_ID>

# Start instance
aws ec2 start-instances --instance-ids <INSTANCE_ID>

# Get instance info
aws ec2 describe-instances --filters "Name=tag:Name,Values=remote_cursor"
```

## Troubleshooting

- **"No VPC found"**: You need to create a VPC in your AWS account first
- **"Key pair not found"**: The script will create one automatically
- **"Access Denied"**: Make sure your IAM user/role has EC2 permissions
- **"No public IP"**: Wait a minute and run the script again - the IP is assigned when the instance starts

## Cost

- **t3.small** instance:
  - ~$0.0208/hour (~$15/month if running 24/7)
  - **t3.micro** alternative: ~$0.0104/hour (~$7.50/month)
    - Edit `INSTANCE_TYPE` in the script to use `t3.micro`
    - Note: GUI will be slower on t3.micro
  
- **Storage**: 8 GB EBS volume included in free tier

To minimize costs, stop the instance when not in use:
```bash
aws ec2 stop-instances --instance-ids <INSTANCE_ID>
```

