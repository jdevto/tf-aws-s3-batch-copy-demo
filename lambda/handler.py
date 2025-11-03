import json
import logging
import boto3
import os

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3_client = boto3.client('s3')
events_client = boto3.client('events')

SOURCE_BUCKET = os.environ['SOURCE_BUCKET']
DESTINATION_BUCKET = os.environ['DESTINATION_BUCKET']
SOURCE_PREFIX = os.environ.get('SOURCE_PREFIX', '')
DESTINATION_PREFIX = os.environ.get('DESTINATION_PREFIX', '')
VERBOSE = os.environ.get('VERBOSE', 'false').lower() == 'true'
EVENTBRIDGE_RULE_NAME = os.environ.get('EVENTBRIDGE_RULE_NAME', '')

if VERBOSE:
    logger.setLevel(logging.DEBUG)


def lambda_handler(event, context):
    """
    Copies objects from source S3 bucket to destination bucket.
    Triggered by EventBridge schedule. Disables the rule after successful execution.
    """
    logger.info("Starting copy operation")

    if VERBOSE:
        logger.debug(f"Lambda function invoked. Request ID: {context.aws_request_id}")
        logger.debug(f"Event received: {json.dumps(event)}")
        logger.debug(f"Source bucket: {SOURCE_BUCKET}")
        logger.debug(f"Destination bucket: {DESTINATION_BUCKET}")
        logger.debug(f"Source prefix: {SOURCE_PREFIX}")
        logger.debug(f"Destination prefix: {DESTINATION_PREFIX}")

    copied_count = 0
    failed_count = 0

    # EventBridge wraps S3 events in 'detail' field
    # Handle both direct invocation and EventBridge format
    records = []
    if 'Records' in event:
        # Direct S3 event notification format
        records = event['Records']
        if VERBOSE:
            logger.debug(f"Processing {len(records)} record(s) from S3 event notification")
    elif 'detail' in event:
        # EventBridge format - convert to Records-like structure
        detail = event['detail']
        if 'bucket' in detail and 'object' in detail:
            records = [{
                's3': {
                    'bucket': {'name': detail['bucket']['name']},
                    'object': {'key': detail['object']['key']}
                }
            }]
            if VERBOSE:
                logger.debug("Processing 1 record from EventBridge notification")
        else:
            if VERBOSE:
                logger.warning(f"EventBridge event missing bucket/object in detail: {json.dumps(detail)}")
    else:
        # Scheduled EventBridge event - no records, will process bucket listing
        if VERBOSE:
            logger.debug("Scheduled EventBridge event received - will check for objects to copy")

    # If no records from event, try to list objects from source bucket
    if not records:
        try:
            if VERBOSE:
                logger.debug(f"Listing objects in s3://{SOURCE_BUCKET}/{SOURCE_PREFIX}")
            paginator = s3_client.get_paginator('list_objects_v2')
            pages = paginator.paginate(Bucket=SOURCE_BUCKET, Prefix=SOURCE_PREFIX) if SOURCE_PREFIX else paginator.paginate(Bucket=SOURCE_BUCKET)

            for page in pages:
                if 'Contents' in page:
                    for obj in page['Contents']:
                        records.append({
                            's3': {
                                'bucket': {'name': SOURCE_BUCKET},
                                'object': {'key': obj['Key']}
                            }
                        })
            if VERBOSE:
                logger.debug(f"Found {len(records)} objects to process")
        except Exception as e:
            logger.error(f"Error listing objects: {str(e)}", exc_info=VERBOSE)
            return {
                'statusCode': 500,
                'body': json.dumps({
                    'error': 'Failed to list objects',
                    'copied': 0,
                    'failed': 0
                })
            }

    if not records:
        if VERBOSE:
            logger.warning("No records to process")
        # Disable rule even if no records
        if EVENTBRIDGE_RULE_NAME:
            try:
                events_client.disable_rule(Name=EVENTBRIDGE_RULE_NAME)
                logger.info(f"Disabled EventBridge rule: {EVENTBRIDGE_RULE_NAME}")
            except Exception as e:
                logger.error(f"Error disabling rule: {str(e)}")
        return {
            'statusCode': 200,
            'body': json.dumps({
                'copied': 0,
                'failed': 0,
                'message': 'No records to process'
            })
        }

    for record in records:
        try:
            # Extract bucket and key
            bucket_name = record['s3']['bucket']['name']
            object_key = record['s3']['object']['key']

            if VERBOSE:
                logger.debug(f"Processing object: s3://{bucket_name}/{object_key}")

            # Only process objects matching source prefix
            if SOURCE_PREFIX and not object_key.startswith(SOURCE_PREFIX):
                if VERBOSE:
                    logger.debug(f"Skipping object (doesn't match prefix): {object_key}")
                continue

            # Construct destination key
            if DESTINATION_PREFIX:
                # Preserve relative path after source prefix
                if SOURCE_PREFIX:
                    relative_path = object_key[len(SOURCE_PREFIX):]
                    dest_key = f"{DESTINATION_PREFIX.rstrip('/')}/{relative_path.lstrip('/')}"
                else:
                    dest_key = f"{DESTINATION_PREFIX.rstrip('/')}/{object_key.lstrip('/')}"
            else:
                dest_key = object_key

            if VERBOSE:
                logger.debug(f"Destination key: {dest_key}")

            # Copy object
            copy_source = {
                'Bucket': bucket_name,
                'Key': object_key
            }

            if VERBOSE:
                logger.debug(f"Copying s3://{bucket_name}/{object_key} to s3://{DESTINATION_BUCKET}/{dest_key}")

            s3_client.copy_object(
                CopySource=copy_source,
                Bucket=DESTINATION_BUCKET,
                Key=dest_key,
                MetadataDirective='COPY'
            )

            if VERBOSE:
                logger.debug(f"Successfully copied s3://{bucket_name}/{object_key} to s3://{DESTINATION_BUCKET}/{dest_key}")
            copied_count += 1

        except Exception as e:
            logger.error(f"Error copying {object_key}: {str(e)}", exc_info=VERBOSE)
            failed_count += 1

    result = {
        'copied': copied_count,
        'failed': failed_count
    }

    logger.info(f"Copy operation completed. Copied: {copied_count}, Failed: {failed_count}")

    # Disable EventBridge rule if execution was successful (no failures)
    if failed_count == 0 and EVENTBRIDGE_RULE_NAME:
        try:
            events_client.disable_rule(Name=EVENTBRIDGE_RULE_NAME)
            logger.info(f"Disabled EventBridge rule: {EVENTBRIDGE_RULE_NAME}")
            result['rule_disabled'] = True
        except Exception as e:
            logger.error(f"Error disabling EventBridge rule: {str(e)}", exc_info=VERBOSE)
            result['rule_disabled'] = False
            result['rule_disable_error'] = str(e)

    return {
        'statusCode': 200,
        'body': json.dumps(result)
    }
