import os
import json
import logging
import botocore
import botocore.exceptions
import boto3
from redis import Redis
from typing import Callable, Any
from .schemas import EventEnvelope

logger = logging.getLogger(__name__)

def get_sqs_client():
    return boto3.client(
        "sqs",
        region_name=os.getenv("AWS_REGION", "us-east-1"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "mock_key"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "mock_secret")
    )

def get_redis_client():
    redis_url = os.getenv("REDIS_URL", "redis://redis:6379")
    try:
        return Redis.from_url(redis_url, decode_responses=True)
    except Exception as e:
        logger.warning(f"Failed to connect to Redis: {e}")
        return None

def publish_event(queue_url: str, event: EventEnvelope):
    if not queue_url:
        logger.warning(f"No queue URL provided for event {event.event_type}. Skipping publish.")
        return
    
    sqs = get_sqs_client()
    try:
        msg_body = event.model_dump(mode='json') # handles dates
        
        # Standard queues do not support MessageGroupId. Only FIFO do.
        sqs.send_message(
            QueueUrl=queue_url,
            MessageBody=json.dumps(msg_body)
        )
        logger.info(f"Published event {event.event_type} to {queue_url}")
    except botocore.exceptions.ClientError as e:
        logger.error(f"Failed to publish event {event.event_type}: {e}")
    except Exception as e:
        logger.error(f"Unknown error publishing event: {e}")

def process_with_idempotency(event_data: dict, handler: Callable[[EventEnvelope], Any]):
    redis_client = get_redis_client()
    event_id = event_data.get("event_id")
    
    if not event_id:
        logger.error("Event missing event_id, skipping idempotency check.")
        envelope = EventEnvelope(**event_data)
        return handler(envelope)
        
    redis_key = f"processed:{event_id}"
    
    if redis_client:
        try:
            if redis_client.get(redis_key):
                logger.info(f"Event {event_id} already processed. Skipping.")
                return
        except Exception as e:
            logger.warning(f"Redis get failed: {e}")

    envelope = EventEnvelope(**event_data)
    
    try:
        handler(envelope)
        if redis_client:
            try:
                redis_client.setex(redis_key, 86400, "1")
            except Exception as e:
                logger.warning(f"Redis set failed: {e}")
    except Exception as e:
        logger.error(f"Error handling event {event_id}: {e}")
        raise e

def poll_queue(queue_url_env_var: str, handler: Callable[[EventEnvelope], Any]):
    queue_url = os.getenv(queue_url_env_var)
    if not queue_url:
        logger.warning(f"SQS queue URL env var {queue_url_env_var} not set. Polling disabled.")
        return

    sqs = get_sqs_client()
    logger.info(f"Starting to poll {queue_url}")
    while True:
        try:
            response = sqs.receive_message(
                QueueUrl=queue_url,
                MaxNumberOfMessages=10,
                WaitTimeSeconds=20
            )
            messages = response.get('Messages', [])
            for msg in messages:
                receipt_handle = msg['ReceiptHandle']
                body = msg['Body']
                try:
                    event_data = json.loads(body)
                    process_with_idempotency(event_data, handler)
                    sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=receipt_handle)
                except Exception as e:
                    logger.error(f"Failed to process message {body}: {e}")
        except botocore.exceptions.NoCredentialsError:
            logger.error("No AWS credentials found. Retrying in 30s...")
            import time
            time.sleep(30)
        except Exception as e:
            logger.error(f"Error polling queue: {e}")
            import time
            time.sleep(5)
