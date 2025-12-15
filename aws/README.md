# AWS Setup

This folder contains scripts for managing AWS resources for the remotecursor application.

## Prerequisites

1. **AWS Account**: You need an AWS account
2. **AWS CLI**: Install the AWS CLI if you haven't already:
   ```bash
   # macOS
   brew install awscli
   
   # Or using pip
   pip install awscli
   ```

3. **Python Dependencies**:
   ```bash
   pip install -r ../requirements.txt
   ```

## First-Time AWS Setup

If this is your first time using AWS:

1. **Log in to AWS Console** with your root account credentials
2. **Create an IAM User** (recommended for security):
   - Go to IAM → Users → Create User
   - Enable programmatic access
   - Attach the `IAMFullAccess` policy (or a custom policy with IAM permissions)
   - Save the Access Key ID and Secret Access Key

3. **Configure AWS CLI** with your IAM user credentials:
   ```bash
   aws configure
   ```
   Enter:
   - AWS Access Key ID: (from step 2)
   - AWS Secret Access Key: (from step 2)
   - Default region: (e.g., `us-east-1`)
   - Default output format: `json`

   **Important**: Never use root user credentials for day-to-day operations. Always use an IAM user.

## Alternative: Environment Variables

Instead of using `aws configure`, you can set environment variables:

```bash
export AWS_ACCESS_KEY_ID="your-access-key-id"
export AWS_SECRET_ACCESS_KEY="your-secret-access-key"
export AWS_DEFAULT_REGION="us-east-1"  # optional
```

## Creating the IAM Role

Run the script to create the `remotecursor_admin` role:

```bash
python aws/create_role.py
```

Or if you made it executable:

```bash
./aws/create_role.py
```

The script will:
- Check if the role already exists
- Create the role if it doesn't exist
- Read permissions from `remotecursor_admin_perms.yml`
- Attach managed policies and inline policies to the role
- Print the role ARN for reference

## Configuring Permissions

Permissions are configured in `remotecursor_admin_perms.yml`. The script automatically reads this file and applies the permissions when creating or updating the role.

### Current Permissions

The role is configured with:
- **EC2 Full Access**: Allows creating, updating, and managing EC2 instances

### Adding More Permissions

Edit `remotecursor_admin_perms.yml` to add more permissions:

**Managed Policies** (AWS pre-built policies):
```yaml
managed_policies:
  - arn:aws:iam::aws:policy/AmazonEC2FullAccess
  - arn:aws:iam::aws:policy/AmazonS3FullAccess  # Example: add S3 access
```

**Inline Policies** (Custom policies):
```yaml
inline_policies:
  - name: CustomPolicyName
    document:
      Version: "2012-10-17"
      Statement:
        - Effect: Allow
          Action:
            - ec2:Describe*
            - s3:GetObject
          Resource: "*"
```

After editing the YAML file, run the script again to apply the changes.

## Adding Permissions Manually (Alternative)

After creating the role, you can attach policies to it:

```bash
# Attach an AWS managed policy
aws iam attach-role-policy \
  --role-name remotecursor_admin \
  --policy-arn arn:aws:iam::aws:policy/AmazonS3FullAccess

# Or attach a custom policy
aws iam put-role-policy \
  --role-name remotecursor_admin \
  --policy-name MyCustomPolicy \
  --policy-document file://policy.json
```

## Troubleshooting

- **"Unable to locate credentials"**: 
  - Run `aws configure` to set up your credentials
  - Or set `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` environment variables
  - Check your credentials: `aws configure list`
  
- **"Access Denied"**: 
  - Make sure your IAM user has permissions to create IAM roles
  - Verify you're using the correct credentials: `aws sts get-caller-identity`
  
- **"NoSuchEntity"**: 
  - This is expected if the role doesn't exist yet - the script will create it

## Checking Your Current Credentials

To see what credentials you're using:
```bash
aws sts get-caller-identity
aws configure list
```

