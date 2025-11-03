# S3 Copy with Lambda + EventBridge

This Terraform configuration demonstrates automatically copying objects from a source S3 bucket to a destination bucket using AWS Lambda and EventBridge. When objects are created in the source bucket (matching the specified prefix), EventBridge triggers a Lambda function that copies the object to the destination bucket.

## Features

- Event-driven S3 to S3 copying via Lambda + EventBridge
- Configurable source prefix filtering
- Optional destination prefix for organized storage
- CloudWatch logging enabled
- Force destroy enabled for easy cleanup
- Fully serverless and event-driven

## Prerequisites

- AWS CLI configured with appropriate credentials
- Terraform >= 1.0
- AWS Provider >= 6.0
- Python 3.13 (for Lambda runtime)

## Usage

### 1. Set Variables

Create a `terraform.tfvars` file with your configuration:

```hcl
project_name       = "s3-copy"
source_bucket_name = "geonet-open-data"
source_prefix      = "camera/volcano/images/2025/WHOH/WHOH.03/2025.306/"
destination_prefix = ""
enable_versioning  = false
```

### 2. Configure Source Bucket Event Notifications

**Important:** For EventBridge to trigger the Lambda function, the source bucket must have EventBridge notifications enabled.

If you control the source bucket, enable EventBridge notifications:

```bash
aws s3api put-bucket-notification-configuration \
  --bucket your-source-bucket-name \
  --notification-configuration '{
    "EventBridgeConfiguration": {}
  }'
```

**Note:** If you don't control the source bucket, you cannot configure event notifications. In this case, consider:

- Using a scheduled EventBridge rule (cron) to periodically check and copy objects
- Manually invoking the Lambda function
- Using a different trigger mechanism

### 3. Initialize and Apply

```bash
terraform init
terraform plan
terraform apply
```

### 4. Test the Setup

Upload a test file to the source bucket (matching your `source_prefix`):

```bash
aws s3 cp test.txt s3://your-source-bucket/your-prefix/test.txt
```

The Lambda function should automatically copy it to the destination bucket.

### 5. Monitor Execution

- View Lambda logs in CloudWatch: `/aws/lambda/<project-name>-s3-copy-function`
- Check Lambda metrics in AWS Console
- View EventBridge rule invocations

## Variables

| Variable | Description | Type | Default | Required |
|----------|-------------|------|---------|----------|
| `project_name` | Name prefix for the project (used to construct resource names) | `string` | - | yes |
| `source_bucket_name` | Name of the source S3 bucket | `string` | - | yes |
| `source_prefix` | Prefix path in source bucket to filter objects | `string` | `""` | no |
| `destination_prefix` | Optional prefix path in destination bucket for copied objects | `string` | `""` | no |
| `enable_versioning` | Enable versioning on destination bucket | `bool` | `false` | no |

## Outputs

- `lambda_function_name`: Name of the Lambda function
- `lambda_function_arn`: ARN of the Lambda function
- `lambda_console_url`: AWS Console URL for the Lambda function
- `eventbridge_rule_name`: Name of the EventBridge rule
- `eventbridge_rule_arn`: ARN of the EventBridge rule
- `destination_bucket_name`: Name of the destination S3 bucket
- `destination_bucket_arn`: ARN of the destination S3 bucket
- `iam_role_arn`: ARN of the IAM role used by Lambda
- `cloudwatch_log_group_name`: Name of the CloudWatch log group

## Architecture

```text
┌─────────────────┐
│  Source Bucket  │
│  (Your bucket)  │
└────────┬────────┘
         │
         │ Object Created Event
         ▼
┌─────────────────────────┐
│  EventBridge Rule       │
│  (Filters by prefix)    │
└────────┬────────────────┘
         │
         │ Triggers
         ▼
┌─────────────────────────┐
│  Lambda Function        │
│  (Python 3.12)          │
└────────┬────────────────┘
         │
         │ Copies
         ▼
┌─────────────────────────┐
│  Destination Bucket     │
│  (Your bucket)          │
└─────────────────────────┘
```

## How It Works

1. **Object Upload**: When an object is uploaded to the source bucket (matching the `source_prefix`), S3 sends an event to EventBridge.
2. **EventBridge Rule**: The rule filters events based on:
   - Source bucket name
   - Object key prefix (if specified)
3. **Lambda Execution**: EventBridge invokes the Lambda function with the event details.
4. **Copy Operation**: The Lambda function:
   - Extracts the object key from the event
   - Copies the object from source to destination bucket
   - Applies destination prefix if configured
   - Logs the result to CloudWatch

## Lambda Function

The Lambda function (`lambda/copy_function.py`) handles:

- Reading S3 events from EventBridge
- Filtering objects by source prefix
- Constructing destination keys with optional prefix
- Copying objects with metadata preservation
- Error handling and logging

## Resource Cleanup

All resources have `force_destroy = true` enabled where applicable:

- Destination bucket can be deleted even when non-empty
- Use `terraform destroy` to remove all resources

## Security

- Destination bucket has public access blocked by default
- Lambda uses least-privilege IAM role with specific S3 permissions
- Objects are copied with metadata preservation
- All resources are tagged for tracking

## Notes

- Region is hardcoded to `ap-southeast-2` in the provider configuration
- Lambda timeout is set to 300 seconds (5 minutes)
- EventBridge requires source bucket to have EventBridge notifications enabled
- For large files or high-volume scenarios that need bulk processing, consider using S3 Batch Operations instead
- The Lambda function preserves object metadata during copy

## Troubleshooting

**Lambda not triggered:**

- Verify EventBridge notifications are enabled on source bucket
- Check EventBridge rule event pattern matches your objects
- Verify Lambda permission allows EventBridge invocation

**Copy failures:**

- Check Lambda CloudWatch logs for errors
- Verify IAM permissions for source and destination buckets
- Ensure source bucket objects are accessible (for public buckets, this should work)

**Objects not matching prefix:**

- Verify `source_prefix` is correctly configured (including trailing slash if needed)
- Check EventBridge rule event pattern
