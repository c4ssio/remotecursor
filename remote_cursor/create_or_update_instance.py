#!/usr/bin/env python3
"""
Create or update an EC2 instance for remote cursor access with GUI desktop.

This script will:
1. Look for an existing instance named "remote_cursor" (or similar)
2. Create one if it doesn't exist with Ubuntu Desktop
3. Install desktop environment (XFCE) and RDP server (xrdp)
4. Ensure it's running and configured for remote desktop access
5. Set up security group for SSH and RDP access
6. Create/use a key pair for SSH authentication
"""

import boto3
import sys
import time
from pathlib import Path
from botocore.exceptions import ClientError


# Configuration
INSTANCE_NAME = "remote_cursor"
KEY_PAIR_NAME = "remote_cursor_key"
SECURITY_GROUP_NAME = "remote_cursor_desktop"
INSTANCE_TYPE = "t3.small"  # t3.small recommended for GUI (2 vCPU, 2 GB RAM)
# Use t3.micro if you want to stay in free tier, but GUI will be slower
AMI_OWNER = "099720109477"  # Canonical (Ubuntu)
AMI_NAME_PATTERN = "ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"  # Ubuntu 22.04 LTS


def get_latest_ubuntu_ami(ec2):
    """Get the latest Ubuntu 22.04 LTS AMI ID."""
    try:
        # Get the latest Ubuntu 22.04 LTS AMI
        response = ec2.describe_images(
            Owners=[AMI_OWNER],
            Filters=[
                {'Name': 'name', 'Values': [AMI_NAME_PATTERN]},
                {'Name': 'state', 'Values': ['available']},
                {'Name': 'architecture', 'Values': ['x86_64']},
                {'Name': 'virtualization-type', 'Values': ['hvm']},
            ],
        )
        
        if not response['Images']:
            print("Error: Could not find Ubuntu 22.04 AMI")
            print("Trying to find any Ubuntu AMI...")
            response = ec2.describe_images(
                Owners=[AMI_OWNER],
                Filters=[
                    {'Name': 'name', 'Values': ['ubuntu/images/hvm-ssd/ubuntu-jammy-*']},
                    {'Name': 'state', 'Values': ['available']},
                ],
            )
        
        if not response['Images']:
            print("Error: Could not find Ubuntu AMI")
            print("You may need to specify a fallback AMI ID for your region")
            return None
        
        # Sort by creation date and get the latest
        images = sorted(response['Images'], key=lambda x: x['CreationDate'], reverse=True)
        ami_id = images[0]['ImageId']
        print(f"Found Ubuntu AMI: {images[0]['Name']} ({ami_id})")
        return ami_id
    except Exception as e:
        print(f"Warning: Error finding AMI: {e}")
        return None


def find_or_create_key_pair(ec2, key_pair_name):
    """Find existing key pair or create a new one. Stores key outside repo."""
    # Store key in ~/.ssh to avoid storing in repo
    ssh_dir = Path.home() / ".ssh"
    ssh_dir.mkdir(mode=0o700, exist_ok=True)
    key_file = ssh_dir / f"{key_pair_name}.pem"
    
    try:
        # Check if key pair exists in AWS
        response = ec2.describe_key_pairs(KeyNames=[key_pair_name])
        print(f"✓ Found existing key pair in AWS: {key_pair_name}")
        
        # Check if local key file exists
        if key_file.exists():
            print(f"✓ Local key file exists: {key_file}")
            return key_file
        else:
            print(f"⚠ Key pair exists in AWS but local file not found.")
            print(f"  Note: AWS doesn't allow re-downloading private keys.")
            print(f"  You can still use RDP - SSH key is only for terminal access.")
            return None
    except ClientError as e:
        if e.response['Error']['Code'] == 'InvalidKeyPair.NotFound':
            # Key pair doesn't exist, create it
            print(f"Creating new key pair: {key_pair_name}...")
            try:
                response = ec2.create_key_pair(KeyName=key_pair_name)
                
                # Save the private key to ~/.ssh (outside repo)
                key_file.write_text(response['KeyMaterial'])
                key_file.chmod(0o400)  # Make it read-only for owner
                print(f"✓ Created and saved key pair to: {key_file}")
                print(f"  ⚠ Keep this file secure! Stored in ~/.ssh")
                return key_file
            except Exception as e:
                print(f"Error creating key pair: {e}")
                print(f"  Note: SSH key is optional - you can still use RDP without it")
                return None
        else:
            print(f"Error checking key pair: {e}")
            print(f"  Note: SSH key is optional - you can still use RDP without it")
            return None


def find_or_create_security_group(ec2, sg_name):
    """Find existing security group or create one for SSH and RDP access."""
    vpc_id = None
    
    # Get default VPC
    try:
        vpcs = ec2.describe_vpcs(Filters=[{'Name': 'isDefault', 'Values': ['true']}])
        if vpcs['Vpcs']:
            vpc_id = vpcs['Vpcs'][0]['VpcId']
        else:
            # Get any VPC
            vpcs = ec2.describe_vpcs()
            if vpcs['Vpcs']:
                vpc_id = vpcs['Vpcs'][0]['VpcId']
    except Exception as e:
        print(f"Error finding VPC: {e}")
        sys.exit(1)
    
    if not vpc_id:
        print("Error: No VPC found. Please create a VPC first.")
        sys.exit(1)
    
    # Try to find existing security group
    try:
        response = ec2.describe_security_groups(
            Filters=[
                {'Name': 'group-name', 'Values': [sg_name]},
                {'Name': 'vpc-id', 'Values': [vpc_id]}
            ]
        )
        
        if response['SecurityGroups']:
            sg_id = response['SecurityGroups'][0]['GroupId']
            print(f"✓ Found existing security group: {sg_name} ({sg_id})")
            
            # Get existing rules to check what's already there
            existing_rules = response['SecurityGroups'][0].get('IpPermissions', [])
            has_ssh = any(rule.get('FromPort') == 22 for rule in existing_rules)
            has_rdp = any(rule.get('FromPort') == 3389 for rule in existing_rules)
            
            # Ensure SSH rule exists
            if not has_ssh:
                try:
                    ec2.authorize_security_group_ingress(
                        GroupId=sg_id,
                        IpPermissions=[{
                            'IpProtocol': 'tcp',
                            'FromPort': 22,
                            'ToPort': 22,
                            'IpRanges': [{'CidrIp': '0.0.0.0/0', 'Description': 'SSH from anywhere'}]
                        }]
                    )
                    print("✓ Added SSH rule (port 22)")
                except ClientError as e:
                    print(f"Note adding SSH rule: {e}")
            else:
                print("✓ SSH rule already exists")
            
            # Ensure RDP rule exists
            if not has_rdp:
                try:
                    ec2.authorize_security_group_ingress(
                        GroupId=sg_id,
                        IpPermissions=[{
                            'IpProtocol': 'tcp',
                            'FromPort': 3389,
                            'ToPort': 3389,
                            'IpRanges': [{'CidrIp': '0.0.0.0/0', 'Description': 'RDP from anywhere'}]
                        }]
                    )
                    print("✓ Added RDP rule (port 3389)")
                except ClientError as e:
                    print(f"Note adding RDP rule: {e}")
            else:
                print("✓ RDP rule already exists")
            
            return sg_id
    except Exception as e:
        print(f"Error checking security group: {e}")
    
    # Create new security group
    print(f"Creating security group: {sg_name}...")
    try:
        response = ec2.create_security_group(
            GroupName=sg_name,
            Description='Security group for remote_cursor desktop access (SSH + RDP)',
            VpcId=vpc_id
        )
        sg_id = response['GroupId']
        print(f"✓ Created security group: {sg_id}")
        
        # Add SSH rule
        ec2.authorize_security_group_ingress(
            GroupId=sg_id,
            IpPermissions=[{
                'IpProtocol': 'tcp',
                'FromPort': 22,
                'ToPort': 22,
                'IpRanges': [{'CidrIp': '0.0.0.0/0', 'Description': 'SSH from anywhere'}]
            }]
        )
        print("✓ Added SSH rule (port 22)")
        
        # Add RDP rule
        ec2.authorize_security_group_ingress(
            GroupId=sg_id,
            IpPermissions=[{
                'IpProtocol': 'tcp',
                'FromPort': 3389,
                'ToPort': 3389,
                'IpRanges': [{'CidrIp': '0.0.0.0/0', 'Description': 'RDP from anywhere'}]
            }]
        )
        print("✓ Added RDP rule (port 3389)")
        print("  ⚠ Security note: Consider restricting to your IP for better security")
        
        return sg_id
    except Exception as e:
        print(f"Error creating security group: {e}")
        sys.exit(1)


def find_instance_by_name(ec2, name):
    """Find an EC2 instance by name tag."""
    try:
        response = ec2.describe_instances(
            Filters=[
                {'Name': 'tag:Name', 'Values': [name]},
                {'Name': 'instance-state-name', 'Values': ['pending', 'running', 'stopped', 'stopping']}
            ]
        )
        
        instances = []
        for reservation in response['Reservations']:
            instances.extend(reservation['Instances'])
        
        return instances[0] if instances else None
    except Exception as e:
        print(f"Error searching for instance: {e}")
        return None


def wait_for_instance(ec2, instance_id, state='running'):
    """Wait for instance to reach a specific state."""
    print(f"Waiting for instance {instance_id} to be {state}...")
    waiter = ec2.get_waiter(f'instance_{state}')
    try:
        waiter.wait(InstanceIds=[instance_id])
        print(f"✓ Instance is {state}")
        return True
    except Exception as e:
        print(f"Error waiting for instance: {e}")
        return False


def create_or_update_instance():
    """Main function to create or update the EC2 instance."""
    
    # Initialize EC2 client
    try:
        ec2 = boto3.client('ec2')
    except Exception as e:
        print(f"Error initializing AWS client: {e}")
        print("\nMake sure you have AWS credentials configured:")
        print("  - Run 'aws configure' to set up credentials")
        print("  - Or set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY environment variables")
        sys.exit(1)
    
    # Get region
    try:
        region = ec2.meta.region_name
        print(f"Using AWS region: {region}")
    except:
        region = "us-east-1"
        print(f"Using default region: {region}")
    
    # Step 1: Find or create key pair (optional - only needed for SSH)
    print("\n=== Step 1: Key Pair (Optional - for SSH access) ===")
    key_file = find_or_create_key_pair(ec2, KEY_PAIR_NAME)
    if not key_file:
        print("  Note: No SSH key available. You can still connect via RDP.")
    
    # Step 2: Find or create security group
    print("\n=== Step 2: Security Group ===")
    sg_id = find_or_create_security_group(ec2, SECURITY_GROUP_NAME)
    
    # Step 3: Check for existing instance
    print(f"\n=== Step 3: Instance ({INSTANCE_NAME}) ===")
    instance = find_instance_by_name(ec2, INSTANCE_NAME)
    
    if instance:
        instance_id = instance['InstanceId']
        state = instance['State']['Name']
        print(f"Found existing instance: {instance_id} (state: {state})")
        
        if state == 'stopped':
            print("Starting stopped instance...")
            ec2.start_instances(InstanceIds=[instance_id])
            wait_for_instance(ec2, instance_id, 'running')
        elif state == 'stopping':
            print("Instance is stopping, waiting for it to stop...")
            wait_for_instance(ec2, instance_id, 'stopped')
            print("Starting instance...")
            ec2.start_instances(InstanceIds=[instance_id])
            wait_for_instance(ec2, instance_id, 'running')
        elif state == 'pending':
            print("Instance is pending, waiting...")
            wait_for_instance(ec2, instance_id, 'running')
        elif state == 'running':
            print("✓ Instance is already running")
        
        # Get updated instance info
        response = ec2.describe_instances(InstanceIds=[instance_id])
        instance = response['Reservations'][0]['Instances'][0]
    else:
        # Create new instance
        print(f"Instance not found. Creating new instance...")
        
        # Get latest Ubuntu AMI
        print("Finding latest Ubuntu 22.04 LTS AMI...")
        ami_id = get_latest_ubuntu_ami(ec2)
        if not ami_id:
            print("Error: Could not find Ubuntu AMI. Please check your region.")
            sys.exit(1)
        
        # Load bootstrap script
        script_dir = Path(__file__).parent
        bootstrap_script_path = script_dir / "bootstrap.sh"
        
        if bootstrap_script_path.exists():
            print(f"Loading bootstrap script from: {bootstrap_script_path}")
            with open(bootstrap_script_path, 'r') as f:
                user_data_script = f.read()
        else:
            print(f"Warning: Bootstrap script not found at {bootstrap_script_path}")
            print("Using minimal inline script...")
            # Fallback minimal script
            user_data_script = """#!/bin/bash
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y xfce4 xfce4-goodies xrdp
echo "xfce4-session" > /home/ubuntu/.xsession
chown ubuntu:ubuntu /home/ubuntu/.xsession
systemctl enable xrdp
systemctl start xrdp
echo "ubuntu:ChangeMe123!" | chpasswd
"""
        
        # Create instance
        try:
            response = ec2.run_instances(
                ImageId=ami_id,
                MinCount=1,
                MaxCount=1,
                InstanceType=INSTANCE_TYPE,
                KeyName=KEY_PAIR_NAME,
                SecurityGroupIds=[sg_id],
                UserData=user_data_script,
                TagSpecifications=[{
                    'ResourceType': 'instance',
                    'Tags': [
                        {'Key': 'Name', 'Value': INSTANCE_NAME},
                        {'Key': 'Purpose', 'Value': 'remote_cursor'}
                    ]
                }]
            )
            instance_id = response['Instances'][0]['InstanceId']
            print(f"✓ Created instance: {instance_id}")
            print("  Installing desktop environment and RDP server...")
            print("  This will take 5-10 minutes. The instance is running the setup script.")
            
            # Wait for instance to be running
            wait_for_instance(ec2, instance_id, 'running')
            
            print("\n⚠ Important: The desktop setup script is still running.")
            print("  Wait 5-10 minutes for installation to complete before connecting.")
            print("  You can SSH in to check progress: tail -f /var/log/cloud-init-output.log")
            
            # Get updated instance info
            response = ec2.describe_instances(InstanceIds=[instance_id])
            instance = response['Reservations'][0]['Instances'][0]
        except Exception as e:
            print(f"Error creating instance: {e}")
            sys.exit(1)
    
    # Get connection info
    print("\n=== Connection Information ===")
    public_ip = instance.get('PublicIpAddress')
    public_dns = instance.get('PublicDnsName')
    
    if public_ip:
        print(f"✓ Public IP: {public_ip}")
        print(f"✓ Public DNS: {public_dns}")
        
        print(f"\n=== Remote Desktop Connection (RDP) ===")
        print(f"For Jump Desktop or Microsoft Remote Desktop on iPhone:")
        print(f"  Host/Server: {public_ip}")
        print(f"  Username: ubuntu")
        print(f"  Password: ChangeMe123! (⚠ CHANGE THIS after first login!)")
        print(f"  Port: 3389")
        print(f"  Protocol: RDP")
        
        print(f"\nFor macOS/Windows Remote Desktop Client:")
        print(f"  Server: {public_ip}:3389")
        print(f"  Username: ubuntu")
        print(f"  Password: ChangeMe123!")
        
        if key_file:
            print(f"\n=== SSH Access (optional - for terminal access) ===")
            print(f"  ssh -i {key_file} ubuntu@{public_ip}")
        else:
            print(f"\n=== SSH Access ===")
            print(f"  SSH key not available. Use RDP for access.")
        
        print(f"\n⚠ Important Notes:")
        print(f"  - Default password is 'ChangeMe123!' - CHANGE IT after first login!")
        print(f"  - Desktop setup takes 5-10 minutes after instance creation")
        print(f"  - Check setup progress: ssh in and run 'tail -f /var/log/cloud-init-output.log'")
        print(f"  - After setup, you can install VS Code and Cursor via the desktop")
        print(f"  - Security group allows RDP from anywhere - consider restricting to your IP")
    else:
        print("⚠ Instance doesn't have a public IP yet. It may still be initializing.")
        print("  Run this script again in a minute to get the IP address.")
    
    return instance


if __name__ == "__main__":
    create_or_update_instance()

