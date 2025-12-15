#!/usr/bin/env python3
"""
Script to create the remotecursor_admin IAM role if it doesn't exist.

This script uses boto3 to interact with AWS IAM. You'll need to have AWS
credentials configured. You can do this by:

1. Running `aws configure` (recommended)
   - This will prompt for Access Key ID and Secret Access Key
   - Credentials are stored in ~/.aws/credentials

2. Setting environment variables:
   - AWS_ACCESS_KEY_ID
   - AWS_SECRET_ACCESS_KEY
   - AWS_DEFAULT_REGION (optional, e.g., us-east-1)

Note: For first-time setup, you may need to use the root user to create an IAM user
with IAM permissions, but then use that IAM user's credentials going forward.
"""

import boto3
import json
import sys
import yaml
from pathlib import Path
from botocore.exceptions import ClientError


def load_permissions_config():
    """Load permissions configuration from YAML file."""
    script_dir = Path(__file__).parent
    config_path = script_dir / "remotecursor_admin_perms.yml"
    
    if not config_path.exists():
        print(f"Warning: Permissions config file not found at {config_path}")
        print("Creating role without permissions. You can add them later.")
        return {"managed_policies": [], "inline_policies": []}
    
    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        return config or {"managed_policies": [], "inline_policies": []}
    except yaml.YAMLError as e:
        print(f"Error parsing YAML file: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Error reading permissions config: {e}")
        sys.exit(1)


def attach_managed_policies(iam, role_name, policy_arns):
    """Attach managed policies to the role."""
    if not policy_arns:
        return
    
    print(f"\nAttaching {len(policy_arns)} managed policy/policies...")
    
    # Get list of already attached policies
    try:
        attached_response = iam.list_attached_role_policies(RoleName=role_name)
        attached_policies = {p['PolicyArn'] for p in attached_response.get('AttachedPolicies', [])}
    except ClientError:
        attached_policies = set()
    
    for policy_arn in policy_arns:
        try:
            # Check if already attached
            if policy_arn in attached_policies:
                print(f"  ✓ {policy_arn} already attached")
                continue
            
            iam.attach_role_policy(RoleName=role_name, PolicyArn=policy_arn)
            print(f"  ✓ Attached {policy_arn}")
        except ClientError as e:
            if e.response['Error']['Code'] == 'NoSuchEntity':
                print(f"  ✗ Policy not found: {policy_arn}")
            else:
                print(f"  ✗ Error attaching {policy_arn}: {e}")


def attach_inline_policies(iam, role_name, inline_policies):
    """Attach inline policies to the role."""
    if not inline_policies:
        return
    
    print(f"\nAttaching {len(inline_policies)} inline policy/policies...")
    
    for policy in inline_policies:
        policy_name = policy.get('name')
        policy_doc = policy.get('document')
        
        if not policy_name or not policy_doc:
            print(f"  ✗ Skipping invalid inline policy (missing name or document)")
            continue
        
        try:
            # Convert YAML dict to JSON string if needed
            if isinstance(policy_doc, dict):
                policy_doc_json = json.dumps(policy_doc)
            else:
                policy_doc_json = policy_doc
            
            iam.put_role_policy(
                RoleName=role_name,
                PolicyName=policy_name,
                PolicyDocument=policy_doc_json
            )
            print(f"  ✓ Attached inline policy: {policy_name}")
        except ClientError as e:
            print(f"  ✗ Error attaching inline policy {policy_name}: {e}")


def create_remotecursor_admin_role():
    """Create the remotecursor_admin IAM role if it doesn't exist and attach permissions."""
    
    role_name = "remotecursor_admin"
    
    # Load permissions configuration
    permissions_config = load_permissions_config()
    managed_policies = permissions_config.get("managed_policies", [])
    inline_policies = permissions_config.get("inline_policies", [])
    
    # Initialize IAM client
    try:
        iam = boto3.client('iam')
    except Exception as e:
        print(f"Error initializing AWS client: {e}")
        print("\nMake sure you have AWS credentials configured:")
        print("  - Run 'aws configure' to set up credentials")
        print("  - Or set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY environment variables")
        sys.exit(1)
    
    role_exists = False
    # Check if role already exists
    try:
        response = iam.get_role(RoleName=role_name)
        role_exists = True
        print(f"Role '{role_name}' already exists.")
        print(f"Role ARN: {response['Role']['Arn']}")
    except ClientError as e:
        if e.response['Error']['Code'] == 'NoSuchEntity':
            # Role doesn't exist, create it
            print(f"Role '{role_name}' does not exist. Creating it...")
        else:
            print(f"Error checking for role: {e}")
            sys.exit(1)
    
    # Get the AWS account ID
    try:
        sts = boto3.client('sts')
        account_id = sts.get_caller_identity()['Account']
    except Exception as e:
        print(f"Error getting AWS account ID: {e}")
        sys.exit(1)
    
    # Create the role if it doesn't exist
    if not role_exists:
        # Trust policy - allows the role to be assumed by the account
        # You can modify this later to restrict who can assume the role
        trust_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {
                        "AWS": f"arn:aws:iam::{account_id}:root"
                    },
                    "Action": "sts:AssumeRole"
                }
            ]
        }
        
        try:
            response = iam.create_role(
                RoleName=role_name,
                AssumeRolePolicyDocument=json.dumps(trust_policy),
                Description="Admin role for remotecursor application"
            )
            print(f"Successfully created role '{role_name}'")
            print(f"Role ARN: {response['Role']['Arn']}")
        except ClientError as e:
            print(f"Error creating role: {e}")
            sys.exit(1)
    
    # Attach permissions
    attach_managed_policies(iam, role_name, managed_policies)
    attach_inline_policies(iam, role_name, inline_policies)
    
    if managed_policies or inline_policies:
        print("\n✓ Permissions configuration complete!")
    else:
        print("\nNote: No permissions were configured. Edit remotecursor_admin_perms.yml to add permissions.")


if __name__ == "__main__":
    create_remotecursor_admin_role()

