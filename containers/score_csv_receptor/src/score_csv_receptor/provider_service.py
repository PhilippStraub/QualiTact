import asyncio
import logging
import time
from collections import defaultdict, deque
from typing import Optional, Dict, Any

import aio_pika
from aio_pika.exceptions import AMQPError, ChannelPreconditionFailed

from score_csv_receptor.config import (
    RABBITMQ_URL,
    QUEUE_CONFIG,
    INPUT_QUEUES,
    DEAD_LETTER_QUEUES,
    DEAD_LETTER_EXCHANGE,
    DLQ_MAPPING,
    MAX_BUFFER_SIZE,
    BUFFER_TIMEOUT,
    BUFFER_CLEANUP_INTERVAL,
    MAX_RETRIES,
    RETRY_DELAY_BASE
)
from score_csv_receptor.mongodb_client import MongoDBClient
from score_csv_receptor.status_publisher import StatusPublisher

logger = logging.getLogger(__name__)


class CSVProvider:
    """
    CSV Provider Service that receives CSV score files from analysis services,
    buffers them, and stores them in MongoDB GridFS when both parts are received.
    """
    
    def __init__(self):
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.mongodb: MongoDBClient = MongoDBClient()
        self.is_healthy = False
        
        # Buffer structure with metadata:
        # buffer[update_id] = {
        #     "parts": {update_part: {"csv_data": bytes, "message": Message, "filename_prefix": str, "queue_type": str}},
        #     "arrival_time": float,
        #     "queue_types_seen": set()  # Track which queue types have messages buffered
        # }
        self.buffer: Dict[str, Dict[str, Any]] = {}
        
        # Track arrival order for FIFO processing
        self.arrival_order: deque = deque()
        
        # Retry tracking (persists across requeue)
        # retry_counts[update_id] = number of retry attempts
        self.retry_counts: Dict[str, int] = {}
        
        # Status publisher
        self.status_publisher = StatusPublisher("score_csv_receptor")
        
        # Background cleanup task
        self.cleanup_task: Optional[asyncio.Task] = None
        
    async def start(self):
        """Starts the CSV provider with automatic retry on connection failures"""
        logger.info("Starting CSV Provider Service...")
        logger.info(f"Input Queues: {INPUT_QUEUES}")
        logger.info(f"Dead Letter Queues: {DEAD_LETTER_QUEUES}")
        
        # Connect to MongoDB first
        await self.mongodb.connect()
        
        max_retries = 10
        retry_delay = 5
        
        for attempt in range(1, max_retries + 1):
            try:
                # Connect to RabbitMQ
                logger.info(f"Connection attempt {attempt}/{max_retries} to RabbitMQ: {RABBITMQ_URL}")
                self.connection = await aio_pika.connect_robust(
                    RABBITMQ_URL,
                    timeout=30
                )
                self.channel = await self.connection.channel()

                # QoS: sequential processing to ensure proper buffering
                await self.channel.set_qos(prefetch_count=1)

                # Declare all queues (input + DLQ)
                await self._declare_queues()
                
                # Initialize status publisher
                await self.status_publisher.initialize(self.channel)

                self.is_healthy = True
                logger.info("All queues successfully declared, starting consumption")
                
                # Start buffer cleanup task
                self.cleanup_task = asyncio.create_task(self._cleanup_expired_buffers())
                logger.info(f"Buffer cleanup task started (interval: {BUFFER_CLEANUP_INTERVAL}s, timeout: {BUFFER_TIMEOUT}s)")
                
                # Start consuming from input queues
                tasks = []
                for queue_type, config in QUEUE_CONFIG.items():
                    queue_name = config["queue"]
                    queue = await self.channel.get_queue(queue_name)
                    tasks.append(
                        asyncio.create_task(
                            self._consume_queue(queue, queue_type, config)
                        )
                    )
                    logger.info(f"Queue '{queue_name}' ready for consumption (type: {queue_type})")
                
                # Add cleanup task to the gather
                tasks.append(self.cleanup_task)
                
                await asyncio.gather(*tasks)
                break  # Successfully connected, exit loop
                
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
                    logger.error(f"URL: {RABBITMQ_URL}")
                    raise
                    
            except Exception as e:
                logger.error(f"Unexpected error starting CSV provider: {e}")
                self.is_healthy = False
                raise
    
    async def _declare_queues(self):
        """Declares all input and dead letter queues with DLX configuration"""
        
        # 1. Declare Dead Letter Exchange
        try:
            logger.info(f"Declaring Dead Letter Exchange: {DEAD_LETTER_EXCHANGE}")
            dlx_exchange = await self.channel.declare_exchange(
                DEAD_LETTER_EXCHANGE,
                type=aio_pika.ExchangeType.DIRECT,
                durable=True
            )
            logger.info(f"Dead Letter Exchange '{DEAD_LETTER_EXCHANGE}' successfully declared")
        except Exception as e:
            logger.error(f"Error declaring Dead Letter Exchange: {e}")
            raise
        
        # 2. Declare and bind Dead Letter Queues
        for dlq_name in DEAD_LETTER_QUEUES:
            try:
                logger.info(f"Declaring Dead Letter Queue: {dlq_name}")
                dlq = await self.channel.declare_queue(
                    dlq_name,
                    durable=True,
                    arguments={}
                )
                
                # Bind DLQ to DLX with queue name as routing key
                await dlq.bind(dlx_exchange, routing_key=dlq_name)
                logger.info(f"Dead Letter Queue '{dlq_name}' successfully declared and bound")
                
            except ChannelPreconditionFailed as e:
                logger.warning(f"Dead Letter Queue '{dlq_name}' already exists: {e}")
                self.channel = await self.connection.channel()
                await self.channel.set_qos(prefetch_count=1)
                
                # Re-declare exchange after channel recreation
                dlx_exchange = await self.channel.declare_exchange(
                    DEAD_LETTER_EXCHANGE,
                    type=aio_pika.ExchangeType.DIRECT,
                    durable=True
                )
                
                dlq = await self.channel.declare_queue(dlq_name, passive=True)
                logger.info(f"Dead Letter Queue '{dlq_name}' connected (passive)")
                
            except AMQPError as e:
                logger.error(f"AMQP error declaring Dead Letter Queue '{dlq_name}': {e}")
                raise
        
        # 3. Declare Input Queues with Dead Letter Exchange configuration
        for queue_name in INPUT_QUEUES:
            dlq_name = DLQ_MAPPING.get(queue_name)
            
            try:
                logger.info(f"Declaring input queue: {queue_name} with DLX -> {dlq_name}")
                queue = await self.channel.declare_queue(
                    queue_name,
                    durable=True,
                    arguments={
                        "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE,
                        "x-dead-letter-routing-key": dlq_name
                    }
                )
                logger.info(f"Input queue '{queue_name}' successfully declared with DLX")
                
            except ChannelPreconditionFailed as e:
                logger.warning(
                    f"Input queue '{queue_name}' already exists with different parameters: {e}"
                )
                logger.info(f"Using existing queue '{queue_name}' (passive mode, DLX may not be configured)")
                
                self.channel = await self.connection.channel()
                await self.channel.set_qos(prefetch_count=1)
                
                # Re-declare exchange after channel recreation
                await self.channel.declare_exchange(
                    DEAD_LETTER_EXCHANGE,
                    type=aio_pika.ExchangeType.DIRECT,
                    durable=True
                )
                
                queue = await self.channel.declare_queue(queue_name, passive=True)
                logger.warning(f"Input queue '{queue_name}' connected without DLX reconfiguration")
                
            except AMQPError as e:
                logger.error(f"AMQP error declaring input queue '{queue_name}': {e}")
                raise
    
    async def _consume_queue(self, queue: aio_pika.Queue, queue_type: str, config: dict):
        """Consumes messages from a queue"""
        logger.info(f"Subscribing to queue: {queue.name} (type: {queue_type})")
        
        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                try:
                    await self._handle_message(message, queue_type, config)
                except Exception as e:
                    # Extract update_id for error event (if available)
                    try:
                        update_id = message.headers.get("update-id") if message.headers else None
                        if update_id:
                            await self.status_publisher.publish("ERROR", update_id, error_details=str(e))
                    except Exception as status_error:
                        logger.warning(f"Failed to publish ERROR status event: {status_error}")
                    # Continue processing next messages
    
    async def _handle_message(self, message: aio_pika.IncomingMessage, queue_type: str, config: dict):
        """
        Handles incoming CSV messages with improved buffering:
        - Supports multiple update_ids simultaneously (up to MAX_BUFFER_SIZE)
        - Queue-type validation: only one message per queue-type per update_id
        - Retry mechanism with exponential backoff (max MAX_RETRIES attempts)
        - Critical errors (invalid format, missing headers, wrong update_part, duplicate queue-type, max retries) -> DLQ
        - Temporary errors (MongoDB unavailable) -> requeue BOTH messages with delay
        
        Messages are buffered and only ACKed AFTER both are successfully stored in GridFS.
        This ensures atomicity: either both messages are processed or both are requeued.
        """
        headers = message.headers or {}
        update_id = headers.get("update-id")
        update_part = headers.get("update-part")
        expected_update_part = config["expected_update_part"]
        
        # Critical validation: missing headers -> DLQ
        if not update_id or update_part is None:
            async with message.process(requeue=False):
                error_msg = f"Message without update-id or update-part header -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg)
        
        # Retry limit check: If max retries exceeded -> DLQ
        current_retry_count = self.retry_counts.get(update_id, 0)
        if current_retry_count >= MAX_RETRIES:
            async with message.process(requeue=False):
                error_msg = (
                    f"Max retries ({MAX_RETRIES}) exceeded for update_id={update_id} "
                    f"-> REJECTED (moved to DLQ)"
                )
                logger.error(error_msg)
                
                # Publish ERROR event
                try:
                    await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
                except Exception as e:
                    logger.warning(f"Failed to publish ERROR event for {update_id}: {e}")
                
                # Clean up retry count
                if update_id in self.retry_counts:
                    del self.retry_counts[update_id]
                
                raise ValueError(error_msg)
        
        # Critical validation: invalid update-part type -> DLQ
        try:
            update_part = int(update_part)
        except ValueError as e:
            async with message.process(requeue=False):
                error_msg = f"Invalid update-part: {update_part} -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg) from e
        
        # Critical validation: wrong update-part for this queue -> DLQ
        if update_part != expected_update_part:
            async with message.process(requeue=False):
                error_msg = (
                    f"Wrong update-part {update_part} for queue {queue_type} "
                    f"(expected {expected_update_part}) -> REJECTED (moved to DLQ)"
                )
                logger.error(error_msg)
                raise ValueError(error_msg)
        
        # Decode CSV data - critical error if fails
        try:
            csv_data = message.body  # Keep as bytes for GridFS
        except Exception as e:
            # Any decoding/processing error is critical -> reject to DLQ
            async with message.process(requeue=False):
                logger.error(f"Failed to process message body for update_id={update_id}: {e} -> REJECTED (moved to DLQ)")
                raise ValueError(f"Message processing failed: {e}") from e
        
        # Queue-type validation: Check if we already have a message from this queue_type for this update_id
        if update_id in self.buffer:
            if queue_type in self.buffer[update_id]["queue_types_seen"]:
                # Duplicate message from same queue type -> REJECT to DLQ
                async with message.process(requeue=False):
                    error_msg = (
                        f"Duplicate message from queue_type '{queue_type}' for update_id={update_id} "
                        f"-> REJECTED (moved to DLQ). Already have part from this queue."
                    )
                    logger.error(error_msg)
                    raise ValueError(error_msg)
        
        # Buffer size management: If buffer is full and this is a new update_id
        if update_id not in self.buffer and len(self.buffer) >= MAX_BUFFER_SIZE:
            logger.warning(
                f"Buffer full ({len(self.buffer)}/{MAX_BUFFER_SIZE}). "
                f"Discarding oldest incomplete update_id to make room for {update_id}"
            )
            await self._discard_oldest_incomplete()
        
        # Initialize buffer entry for new update_id
        if update_id not in self.buffer:
            self.buffer[update_id] = {
                "parts": {},
                "arrival_time": time.time(),
                "queue_types_seen": set()
            }
            self.arrival_order.append(update_id)
            logger.info(f"New update_id {update_id} added to buffer (position: {len(self.arrival_order)})")
        
        # Add to buffer
        self.buffer[update_id]["parts"][update_part] = {
            "csv_data": csv_data,
            "message": message,
            "filename_prefix": config["filename_prefix"],
            "queue_type": queue_type
        }
        self.buffer[update_id]["queue_types_seen"].add(queue_type)
        
        # Publish PROCESSING status event (only for FIRST part of new update_id)
        if len(self.buffer[update_id]["parts"]) == 1:  # First part just added
            await self.status_publisher.publish("PROCESSING", update_id)
        
        logger.info(
            f"Message buffered: update_id={update_id}, part={update_part}, "
            f"type={queue_type}, size={len(csv_data)} bytes, "
            f"buffer_size={len(self.buffer)}/{MAX_BUFFER_SIZE}"
        )
        
        # Check if both parts are present (2 and 3)
        if all(part in self.buffer[update_id]["parts"] for part in [2, 3]):
            logger.info(f"Both parts for update_id={update_id} present -> storing to GridFS")
            
            try:
                await self._store_to_gridfs(update_id)
                
                # ACK both messages only after successful storage
                for part_num, part_data in self.buffer[update_id]["parts"].items():
                    await part_data["message"].ack()
                    logger.debug(f"ACKed message for update_id={update_id}, part={part_num}")
                
                # Clean up buffer and arrival order
                del self.buffer[update_id]
                self.arrival_order.remove(update_id)
                
                # Clean up retry count on success
                if update_id in self.retry_counts:
                    del self.retry_counts[update_id]
                
            except Exception as e:
                logger.error(f"Error storing to GridFS: {e}")
                
                # Increment retry count
                self.retry_counts[update_id] = self.retry_counts.get(update_id, 0) + 1
                current_retry = self.retry_counts[update_id]
                
                logger.warning(
                    f"Requeue attempt {current_retry}/{MAX_RETRIES} for update_id={update_id}"
                )
                
                # Calculate exponential backoff delay: base * (2 ^ (retry - 1))
                # Retry 1: 5s, Retry 2: 10s, Retry 3: 20s
                delay = RETRY_DELAY_BASE * (2 ** (current_retry - 1))
                
                logger.info(
                    f"Waiting {delay}s before requeuing update_id={update_id} "
                    f"(exponential backoff, retry {current_retry}/{MAX_RETRIES})"
                )
                
                # Wait before requeuing to give services time to recover
                await asyncio.sleep(delay)
                
                # Requeue BOTH messages atomically
                for part_num, part_data in self.buffer[update_id]["parts"].items():
                    await part_data["message"].reject(requeue=True)
                    logger.warning(f"Requeued message for update_id={update_id}, part={part_num}")
                
                # Clean up buffer and arrival order
                del self.buffer[update_id]
                self.arrival_order.remove(update_id)
                raise
        else:
            # Not all parts present yet - keep buffered (NOT ACKed yet)
            logger.debug(
                f"Buffered message: update_id={update_id}, part={update_part}. "
                f"Waiting for parts: {[p for p in [2, 3] if p not in self.buffer[update_id]['parts']]}"
            )
    
    async def _store_to_gridfs(self, update_id: str):
        """
        Stores both CSV files (parts 2 and 3) to GridFS.
        Implements rollback if either file fails to store.
        Raises exception on failure to trigger requeue of BOTH messages.
        """
        parts_dict = self.buffer[update_id]["parts"]
        stored_files = []
        
        try:
            # Delete old versions before storing new ones
            await self.mongodb.delete_old_versions(update_id)
            
            # Store both CSV files
            for part_num in [2, 3]:
                part_data = parts_dict[part_num]
                filename_prefix = part_data["filename_prefix"]
                filename = f"{filename_prefix}_{update_id}.csv"
                
                file_id = await self.mongodb.store_csv(
                    csv_data=part_data["csv_data"],
                    filename=filename,
                    update_id=update_id,
                    update_part=part_num
                )
                
                stored_files.append((filename, file_id))
            
            # Verify both files are stored
            if not await self.mongodb.verify_both_files_exist(update_id, [2, 3]):
                raise ValueError(f"Verification failed: Not all files stored for update_id={update_id}")
            
            logger.info(
                f"Successfully stored both CSV files for update_id={update_id}: "
                f"{[f[0] for f in stored_files]}"
            )
            
            # Publish COMPLETED status event (after successful MongoDB write)
            await self.status_publisher.publish("COMPLETED", update_id)
            
        except Exception as e:
            logger.error(f"Error storing CSV files for update_id={update_id}: {e}")
            logger.warning(f"Rolling back: Deleting partially stored files for update_id={update_id}")
            
            # Rollback: Delete any files that were stored
            await self.mongodb.delete_files_by_update_id(update_id)
            
            # Re-raise so BOTH messages get requeued atomically
            raise
    
    async def _discard_oldest_incomplete(self):
        """
        Discards the oldest incomplete update_id from the buffer to make room.
        Uses arrival_order to determine the oldest entry.
        
        Incomplete messages are rejected (requeue=False) to send them to DLQ.
        """
        if not self.arrival_order:
            return
        
        # Get oldest update_id from arrival order
        oldest_update_id = self.arrival_order[0]
        
        # Check if it's incomplete
        if oldest_update_id in self.buffer:
            parts_dict = self.buffer[oldest_update_id]["parts"]
            
            # Only discard if incomplete
            if not all(part in parts_dict for part in [2, 3]):
                logger.warning(
                    f"DISCARDING oldest incomplete buffer: update_id={oldest_update_id}, "
                    f"parts: {list(parts_dict.keys())}, reason: Buffer full ({MAX_BUFFER_SIZE})"
                )
                
                # Publish ERROR status event
                error_msg = f"Buffer overflow: discarded due to buffer size limit ({MAX_BUFFER_SIZE})"
                try:
                    await self.status_publisher.publish("ERROR", oldest_update_id, error_details=error_msg)
                except Exception as e:
                    logger.warning(f"Failed to publish ERROR event for {oldest_update_id}: {e}")
                
                for part_num, part_data in parts_dict.items():
                    await part_data["message"].reject(requeue=False)
                    logger.warning(
                        f"Rejected to DLQ: update_id={oldest_update_id}, part={part_num}, "
                        f"size={len(part_data['csv_data'])} bytes"
                    )
                
                # Clean up
                del self.buffer[oldest_update_id]
                self.arrival_order.remove(oldest_update_id)
                
                # Clean up retry count
                if oldest_update_id in self.retry_counts:
                    del self.retry_counts[oldest_update_id]
                
                logger.info(f"Buffer space freed. Current size: {len(self.buffer)}/{MAX_BUFFER_SIZE}")
    
    async def _cleanup_expired_buffers(self):
        """
        Background task that periodically checks for expired buffered messages.
        Runs every BUFFER_CLEANUP_INTERVAL seconds and discards messages
        older than BUFFER_TIMEOUT seconds.
        """
        logger.info(
            f"Starting buffer cleanup task: interval={BUFFER_CLEANUP_INTERVAL}s, "
            f"timeout={BUFFER_TIMEOUT}s"
        )
        
        while True:
            try:
                await asyncio.sleep(BUFFER_CLEANUP_INTERVAL)
                
                now = time.time()
                expired_ids = []
                
                # Find all expired and incomplete entries
                for update_id, data in self.buffer.items():
                    age = now - data["arrival_time"]
                    parts_dict = data["parts"]
                    
                    # Check if expired and incomplete
                    if age > BUFFER_TIMEOUT and not all(part in parts_dict for part in [2, 3]):
                        expired_ids.append(update_id)
                
                # Discard expired entries
                for update_id in expired_ids:
                    parts_dict = self.buffer[update_id]["parts"]
                    age = now - self.buffer[update_id]["arrival_time"]
                    
                    logger.warning(
                        f"TIMEOUT: update_id={update_id} incomplete after {age:.1f}s "
                        f"(timeout: {BUFFER_TIMEOUT}s), parts: {list(parts_dict.keys())} -> DLQ"
                    )
                    
                    # Publish ERROR status event
                    error_msg = f"Timeout: incomplete after {age:.1f}s (timeout: {BUFFER_TIMEOUT}s)"
                    try:
                        await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
                    except Exception as e:
                        logger.warning(f"Failed to publish ERROR event for {update_id}: {e}")
                    
                    for part_num, part_data in parts_dict.items():
                        await part_data["message"].reject(requeue=False)
                        logger.warning(
                            f"Rejected to DLQ due to timeout: update_id={update_id}, "
                            f"part={part_num}, age={age:.1f}s"
                        )
                    
                    # Clean up
                    del self.buffer[update_id]
                    self.arrival_order.remove(update_id)
                    
                    # Clean up retry count
                    if update_id in self.retry_counts:
                        del self.retry_counts[update_id]
                
                if expired_ids:
                    logger.info(
                        f"Cleaned up {len(expired_ids)} expired buffer(s). "
                        f"Current buffer size: {len(self.buffer)}/{MAX_BUFFER_SIZE}"
                    )
                
            except Exception as e:
                logger.error(f"Error in buffer cleanup task: {e}", exc_info=True)
                # Continue running despite errors
    
    async def stop(self):
        """Stops the service and closes connections"""
        logger.info("Stopping CSV Provider Service...")
        
        # Cancel cleanup task
        if self.cleanup_task and not self.cleanup_task.done():
            self.cleanup_task.cancel()
            try:
                await self.cleanup_task
            except asyncio.CancelledError:
                logger.info("Buffer cleanup task cancelled")
        
        if self.connection and not self.connection.is_closed:
            await self.connection.close()
        
        await self.mongodb.close()
        
        logger.info("CSV Provider Service stopped")
