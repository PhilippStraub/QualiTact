import logging
import asyncio
import json
from typing import Optional

import aio_pika
from aio_pika.exceptions import AMQPError

from complementary_data_receptor.config import (
    RABBITMQ_URL,
    UPDATE_INFO_QUEUE,
    UPDATE_INFO_DLQ,
    DEAD_LETTER_EXCHANGE
)
from complementary_data_receptor.sync_service import SyncService

logger = logging.getLogger(__name__)


class RabbitMQConsumer:
    """RabbitMQ consumer for update_info_queue"""
    
    def __init__(self, sync_service: SyncService):
        self.sync_service = sync_service
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.is_healthy = False
        
    async def start(self):
        """Starts the RabbitMQ consumer with automatic retry"""
        logger.info("Starting RabbitMQ consumer...")
        
        max_retries = 10
        retry_delay = 5
        
        for attempt in range(1, max_retries + 1):
            try:
                logger.info(f"Connection attempt {attempt}/{max_retries} to RabbitMQ: {RABBITMQ_URL}")
                self.connection = await aio_pika.connect_robust(
                    RABBITMQ_URL,
                    timeout=30
                )
                self.channel = await self.connection.channel()
                
                # QoS: max 1 unacknowledged message at a time
                await self.channel.set_qos(prefetch_count=1)
                
                # Declare queues
                await self._declare_queues()
                
                # Start consuming
                queue = await self.channel.get_queue(UPDATE_INFO_QUEUE)
                await queue.consume(self._process_message)
                
                self.is_healthy = True
                logger.info(f"Successfully connected to RabbitMQ and consuming from {UPDATE_INFO_QUEUE}")
                
                # Keep the consumer running
                await asyncio.Future()  # Run forever
                break
                
            except aio_pika.exceptions.AMQPConnectionError as e:
                self.is_healthy = False
                if attempt < max_retries:
                    logger.warning(
                        f"RabbitMQ connection failed (attempt {attempt}/{max_retries}): {e}"
                    )
                    logger.info(f"Retrying in {retry_delay} seconds...")
                    await asyncio.sleep(retry_delay)
                else:
                    logger.error(f"RabbitMQ connection failed after {max_retries} attempts: {e}")
                    raise
                    
            except Exception as e:
                logger.error(f"Unexpected error starting RabbitMQ consumer: {e}")
                self.is_healthy = False
                raise
    
    async def _declare_queues(self):
        """Declares update_info_queue and its DLQ (passive mode, as aggregator creates them)"""
        try:
            # The update_info_queue is already created by semantic_model_aggregator
            # We just need to declare it in passive mode to use it
            logger.info(f"Connecting to existing Dead Letter Exchange: {DEAD_LETTER_EXCHANGE}")
            dlx = await self.channel.declare_exchange(
                DEAD_LETTER_EXCHANGE,
                type=aio_pika.ExchangeType.DIRECT,
                durable=True,
                passive=False  # Exchange should already exist, but declaring is idempotent
            )
            
            # Connect to DLQ (created by aggregator) in passive mode
            logger.info(f"Connecting to existing DLQ: {UPDATE_INFO_DLQ}")
            dlq = await self.channel.declare_queue(
                UPDATE_INFO_DLQ,
                passive=True  # Just connect, don't validate arguments
            )
            
            # Connect to main queue (created by aggregator with DLX) in passive mode
            logger.info(f"Connecting to existing queue: {UPDATE_INFO_QUEUE}")
            queue = await self.channel.declare_queue(
                UPDATE_INFO_QUEUE,
                passive=True  # Just connect, don't validate arguments
            )
            
            logger.info("Successfully connected to queues (created by semantic_model_aggregator)")
            
        except Exception as e:
            logger.error(f"Failed to connect to queues: {e}")
            raise
    
    async def _process_message(self, message: aio_pika.IncomingMessage):
        """Processes incoming update notification messages"""
        async with message.process():
            try:
                # Parse message
                body = message.body.decode('utf-8')
                logger.info(f"Received update notification: {body}")
                
                data = json.loads(body)
                update_id = data.get("update_id")
                event_type = data.get("event_type")
                
                if not update_id:
                    logger.warning("Message missing update_id, skipping")
                    return
                
                # Only process COMPLETED events
                if event_type != "COMPLETED":
                    logger.info(f"Ignoring {event_type} event for update_id {update_id}")
                    return
                
                logger.info(f"Processing COMPLETED event for update_id: {update_id}")
                
                # Perform synchronization
                result = await self.sync_service.perform_full_sync()
                
                logger.info(
                    f"Synchronization triggered by update_id {update_id} completed: "
                    f"{result['tactics_created']} tactics created, "
                    f"{result['quality_attributes_created']} quality attributes created, "
                    f"{result['tactics_deleted']} tactics removed, "
                    f"{result['quality_attributes_deleted']} quality attributes removed"
                )
                
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse message JSON: {e}")
                # Message will be rejected and sent to DLQ
                raise
                
            except Exception as e:
                logger.error(f"Error processing message: {e}")
                # Message will be rejected and sent to DLQ
                raise
    
    async def close(self):
        """Closes RabbitMQ connection"""
        if self.connection and not self.connection.is_closed:
            await self.connection.close()
            self.is_healthy = False
            logger.info("RabbitMQ connection closed")
