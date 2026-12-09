import asyncio
import logging
import time
import json
from collections import deque
from typing import Dict, Any, Optional
from datetime import datetime

import aio_pika
from aio_pika.exceptions import AMQPError, ChannelPreconditionFailed
import httpx

from semantic_model_aggregator.config import (
    RABBITMQ_URL,
    QUEUE_NAMES,
    DEAD_LETTER_EXCHANGE,
    DEAD_LETTER_QUEUES,
    DLQ_MAPPING,
    QUEUE_TO_PART_MAPPING,
    MAX_BUFFER_SIZE,
    BUFFER_TIMEOUT,
    BUFFER_CLEANUP_INTERVAL,
    MAX_RETRIES,
    RETRY_DELAY_BASE,
    GRAPH_URI,
    UPDATE_INFO_QUEUE,
    UPDATE_INFO_DLQ
)
from semantic_model_aggregator.fuseki_client import FusekiClient
from semantic_model_aggregator.status_publisher import StatusPublisher

logger = logging.getLogger(__name__)


class Aggregator:
    def __init__(self, queue_names=None):
        self.queue_names = [q.strip() for q in (queue_names or QUEUE_NAMES)]
        self.expected_queue_count = len(self.queue_names)

        # Improved buffer structure from score_csv_receptor reference implementation
        # buffer[update_id] = {
        #     "parts": {
        #         1: {"ttl": "...", "message": aio_pika.IncomingMessage, "queue_name": str},
        #         2: {...},
        #         3: {...}
        #     },
        #     "arrival_time": float,  # Timestamp for timeout tracking
        #     "queue_types_seen": {"foundation_model_queue", "qaXtac_model_queue"}  # Duplicate detection
        # }
        self.buffer: Dict[str, Dict[str, Any]] = {}
        
        # FIFO queue for arrival order tracking (oldest first)
        self.arrival_order = deque()
        
        # Retry tracking (persists across requeue operations)
        self.retry_counts: Dict[str, int] = {}
        
        # Recently processed cache: Tracks successfully processed update_ids
        # to prevent redelivered messages from being processed again
        # Format: {update_id: completion_timestamp}
        self.recently_processed: Dict[str, float] = {}
        self.recently_processed_ttl = 300  # 5 minutes

        self.fuseki = FusekiClient()
        
        # Lock to prevent parallel Fuseki uploads (prevents race conditions)
        self.fuseki_upload_lock = asyncio.Lock()
        
        # Connection tracking for health checks
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.is_healthy = False
        
        # Status publisher
        self.status_publisher = StatusPublisher("semantic_model_aggregator")
        
        # Update info queue (for complementary_data_receptor notifications)
        self.update_info_queue_obj: Optional[aio_pika.Queue] = None
        
        # Cleanup task
        self.cleanup_task: Optional[asyncio.Task] = None
        
        logger.info(f"Aggregator initialized with buffer config: MAX_SIZE={MAX_BUFFER_SIZE}, "
                    f"TIMEOUT={BUFFER_TIMEOUT}s, CLEANUP_INTERVAL={BUFFER_CLEANUP_INTERVAL}s, "
                    f"MAX_RETRIES={MAX_RETRIES}, RETRY_DELAY_BASE={RETRY_DELAY_BASE}s")

    async def start(self):
        """Starts the aggregator with automatic retry on connection failures"""
        logger.info(f"Starting aggregator. Queues: {self.queue_names}")
        logger.info(f"Dead Letter Queues: {DEAD_LETTER_QUEUES}")
        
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

                # QoS: max 1 unacknowledged message at a time (from score_csv_receptor reference)
                # This prevents buffer overflow and ensures fair load distribution
                await self.channel.set_qos(prefetch_count=1)

                # Declare all queues (input + DLQ + update_info_queue)
                await self._declare_queues()
                
                # Initialize status publisher
                await self.status_publisher.initialize(self.channel)

                # Start background cleanup task for timeout handling
                self.cleanup_task = asyncio.create_task(self._cleanup_expired_buffers())
                logger.info("Background cleanup task started")

                # Start consuming
                tasks = []
                for queue_name in self.queue_names:
                    queue = await self.channel.get_queue(queue_name)
                    tasks.append(asyncio.create_task(self._consume_queue(queue, queue_name)))
                    logger.info(f"Queue '{queue_name}' ready for consumption")

                self.is_healthy = True
                logger.info("All queues successfully declared, starting consumption")
                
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
                logger.error(f"Unexpected error starting aggregator: {e}")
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
        for queue_name in self.queue_names:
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
        
        # 4. Declare Update Info Queue with DLX (for complementary_data_receptor)
        try:
            logger.info(f"Declaring update info queue: {UPDATE_INFO_QUEUE} with DLX -> {UPDATE_INFO_DLQ}")
            
            # Declare DLQ for update_info_queue
            update_info_dlq = await self.channel.declare_queue(
                UPDATE_INFO_DLQ,
                durable=True
            )
            await update_info_dlq.bind(dlx_exchange, routing_key=UPDATE_INFO_DLQ)
            logger.info(f"Update info DLQ '{UPDATE_INFO_DLQ}' successfully declared and bound")
            
            # Declare update_info_queue
            self.update_info_queue_obj = await self.channel.declare_queue(
                UPDATE_INFO_QUEUE,
                durable=True,
                arguments={
                    "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE,
                    "x-dead-letter-routing-key": UPDATE_INFO_DLQ
                }
            )
            logger.info(f"Update info queue '{UPDATE_INFO_QUEUE}' successfully declared with DLX")
            
        except ChannelPreconditionFailed as e:
            logger.warning(f"Update info queue already exists: {e}")
            self.channel = await self.connection.channel()
            await self.channel.set_qos(prefetch_count=1)
            
            # Re-declare exchange after channel recreation
            dlx_exchange = await self.channel.declare_exchange(
                DEAD_LETTER_EXCHANGE,
                type=aio_pika.ExchangeType.DIRECT,
                durable=True
            )
            
            self.update_info_queue_obj = await self.channel.declare_queue(UPDATE_INFO_QUEUE, passive=True)
            logger.info(f"Update info queue '{UPDATE_INFO_QUEUE}' connected (passive)")
            
        except AMQPError as e:
            logger.error(f"AMQP error declaring update info queue: {e}")
            raise

    async def _consume_queue(self, queue: aio_pika.Queue, queue_name: str):
        logger.info(f"Subscribing to queue: {queue_name}")

        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                try:
                    await self._handle_message(message, queue_name)
                except Exception as e:
                    # Extract update_id for error event (if available)
                    try:
                        update_id = message.headers.get("update-id") if message.headers else None
                        if update_id:
                            await self.status_publisher.publish("ERROR", update_id, error_details=str(e))
                    except Exception as status_error:
                        logger.warning(f"Failed to publish ERROR status event: {status_error}")
                    # Continue processing next messages

    async def _handle_message(self, message: aio_pika.IncomingMessage, consumed_from_queue: str):
        """
        Handles incoming messages with robust buffering mechanism from score_csv_receptor.
        
        Critical errors → DLQ (requeue=False):
        - Invalid headers, wrong queue-part mapping, duplicate from same queue
        
        Temporary errors → Requeue with exponential backoff (requeue=True):
        - Fuseki unavailable, incomplete buffer, network errors
        """
        headers = message.headers or {}
        update_id = headers.get("update-id")
        update_part = headers.get("update-part")
        
        # Use the queue from which message was consumed (reliable!)
        queue_name = consumed_from_queue
        
        # Phase 0: Check Recently Processed Cache
        # If this update_id was recently completed, ACK and skip
        if update_id in self.recently_processed:
            logger.info(f"Skipping redelivered message for already processed update_id={update_id} (part={update_part}) -> ACK")
            await message.ack()
            return
        
        # Phase 1: Critical Header Validation → DLQ
        if not update_id or update_part is None:
            await message.reject(requeue=False)
            error_msg = "Missing update-id or update-part header -> REJECTED (DLQ)"
            logger.error(error_msg)
            # Try to publish ERROR event (best effort)
            try:
                if update_id:
                    await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
            except Exception:
                pass
            return
        
        # Type validation → DLQ
        try:
            update_part = int(update_part)
        except ValueError as e:
            await message.reject(requeue=False)
            error_msg = f"Invalid update-part: {update_part} -> REJECTED (DLQ)"
            logger.error(error_msg)
            await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
            return
        
        # Queue-to-Part validation → DLQ
        expected_part = QUEUE_TO_PART_MAPPING.get(queue_name)
        if expected_part is not None and update_part != expected_part:
            await message.reject(requeue=False)
            error_msg = f"Wrong update-part {update_part} for queue {queue_name} (expected {expected_part}) -> REJECTED (DLQ)"
            logger.error(error_msg)
            await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
            return
        
        # Decode TTL data - critical error if fails → DLQ
        try:
            ttl_data = message.body.decode("utf-8")
        except UnicodeDecodeError as e:
            await message.reject(requeue=False)
            error_msg = f"Failed to decode message body -> REJECTED (DLQ)"
            logger.error(f"{error_msg}: {e}")
            await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
            return
        
        # Phase 2: Queue-Type Duplicate Detection → DLQ
        if update_id in self.buffer:
            if queue_name in self.buffer[update_id]["queue_types_seen"]:
                await message.reject(requeue=False)
                error_msg = f"Duplicate message from queue_type '{queue_name}' for update_id={update_id} -> REJECTED (DLQ)"
                logger.error(error_msg)
                await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
                return
        
        # Phase 3: Buffer Management
        # Check buffer overflow
        if len(self.buffer) >= MAX_BUFFER_SIZE and update_id not in self.buffer:
            # Buffer is full and this is a new update_id
            # Discard oldest incomplete update_id
            await self._discard_oldest_incomplete()
        
        # Add to buffer (new or existing update_id)
        if update_id not in self.buffer:
            # New update_id
            self.buffer[update_id] = {
                "parts": {},
                "arrival_time": time.time(),
                "queue_types_seen": set()
            }
            self.arrival_order.append(update_id)
            logger.info(f"New update_id={update_id} buffered (buffer size: {len(self.buffer)}/{MAX_BUFFER_SIZE})")
        
        # Add part to buffer
        self.buffer[update_id]["parts"][update_part] = {
            "ttl": ttl_data,
            "message": message,
            "queue_name": queue_name
        }
        self.buffer[update_id]["queue_types_seen"].add(queue_name)
        
        # Publish PROCESSING status event (only for FIRST part of new update_id)
        if len(self.buffer[update_id]["parts"]) == 1:
            await self.status_publisher.publish("PROCESSING", update_id)
        
        logger.info(f"Message buffered: update_id={update_id}, part={update_part}, queue={queue_name}, "
                    f"parts_count={len(self.buffer[update_id]['parts'])}/3")
        
        # Check if all 3 parts are present
        if self._is_complete(update_id):
            logger.info(f"All 3 parts for update_id={update_id} present -> aggregating")
            try:
                await self._process_complete_message(update_id)
            except Exception as e:
                logger.error(f"Error processing complete message for update_id={update_id}: {e}")
                # Handle retry logic for temporary errors
                await self._handle_processing_error(update_id, str(e))
        else:
            logger.debug(f"Waiting for more parts for update_id={update_id}, have parts: {list(self.buffer[update_id]['parts'].keys())}")
    
    def _is_complete(self, update_id: str) -> bool:
        """Check if all 3 required parts are present"""
        if update_id not in self.buffer:
            return False
        required_parts = [1, 2, 3]
        return all(part in self.buffer[update_id]["parts"] for part in required_parts)
    
    async def _process_complete_message(self, update_id: str):
        """
        Process complete message (all 3 parts present).
        Raises exception on failure to trigger requeue logic.
        """
        parts_data = self.buffer[update_id]["parts"]
        
        # Combine TTL in correct order (1 -> 2 -> 3)
        ttl_combined = "\n".join(parts_data[i]["ttl"] for i in range(1, 4))
        
        # Log TTL size for debugging
        ttl_size_kb = len(ttl_combined.encode('utf-8')) / 1024
        logger.info(f"Combined TTL size for update_id={update_id}: {ttl_size_kb:.2f} KB")
        
        # Graph URI
        graph_uri = GRAPH_URI
        
        try:
            # Push TTL to Fuseki (override - replaces old model completely) with lock to prevent race conditions
            async with self.fuseki_upload_lock:
                await self.fuseki.override(ttl_combined, graph_uri)
            logger.info(f"Update {update_id} successfully saved to Fuseki (graph={graph_uri})")
            
            # Publish COMPLETED status event (AFTER successful Fuseki upload, BEFORE ACK)
            await self.status_publisher.publish("COMPLETED", update_id)
            
            # Send update notification to complementary_data_receptor
            await self._send_update_notification(update_id)
            
            # Invalidate BOTH cache layers (provider in-memory + nginx gateway)
            # so the updated model is served immediately
            await self._invalidate_caches()
            
            # ✅ ATOMIC ACK: ACK all 3 messages together
            for part_num, part_data in parts_data.items():
                await part_data["message"].ack()
                logger.debug(f"ACKed: update_id={update_id}, part={part_num}")
            
            # Add to recently processed cache (prevents redelivery duplicates)
            self.recently_processed[update_id] = time.time()
            
            # Clean up buffer and tracking
            del self.buffer[update_id]
            self.arrival_order.remove(update_id)
            if update_id in self.retry_counts:
                del self.retry_counts[update_id]
            
            logger.info(f"Successfully processed and ACKed update_id={update_id}")
            
        except Exception as e:
            logger.error(f"Error pushing to Fuseki for update_id={update_id}: {e}")
            # Re-raise so it's handled by _handle_processing_error
            raise
    
    async def _handle_processing_error(self, update_id: str, error_details: str):
        """
        Handle processing errors with retry logic and exponential backoff.
        Temporary errors → Requeue with delay
        Max retries exceeded → DLQ
        """
        current_retry_count = self.retry_counts.get(update_id, 0)
        
        # Check if max retries exceeded
        if current_retry_count >= MAX_RETRIES:
            # Max retries exceeded → DLQ
            logger.error(f"Max retries ({MAX_RETRIES}) exceeded for update_id={update_id} -> REJECTED to DLQ")
            error_msg = f"Max retries ({MAX_RETRIES}) exceeded: {error_details}"
            
            # Publish ERROR event
            try:
                await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
            except Exception as status_error:
                logger.warning(f"Failed to publish ERROR status event: {status_error}")
            
            # ❌ ATOMIC REJECT: Reject all parts to DLQ
            parts_data = self.buffer[update_id]["parts"]
            for part_num, part_data in parts_data.items():
                await part_data["message"].reject(requeue=False)
                logger.debug(f"Rejected to DLQ: update_id={update_id}, part={part_num}")
            
            # Clean up
            del self.buffer[update_id]
            self.arrival_order.remove(update_id)
            del self.retry_counts[update_id]
            
        else:
            # Retry with exponential backoff
            self.retry_counts[update_id] = current_retry_count + 1
            current_retry = self.retry_counts[update_id]
            
            # Exponential backoff: base * (2 ^ (retry - 1))
            delay = RETRY_DELAY_BASE * (2 ** (current_retry - 1))
            
            logger.warning(f"Requeuing update_id={update_id} after {delay}s delay (retry {current_retry}/{MAX_RETRIES})")
            
            # Wait before requeue
            await asyncio.sleep(delay)
            
            # ♻️ ATOMIC REQUEUE: Requeue all parts
            parts_data = self.buffer[update_id]["parts"]
            for part_num, part_data in parts_data.items():
                await part_data["message"].reject(requeue=True)
                logger.debug(f"Requeued: update_id={update_id}, part={part_num}")
            
            # Clean up buffer (messages will come back)
            del self.buffer[update_id]
            self.arrival_order.remove(update_id)
            # Keep retry_counts[update_id] - it persists across requeue!
    
    async def _send_update_notification(self, update_id: str):
        """
        Sends an update notification to update_info_queue for complementary_data_receptor.
        Called after successful Fuseki upload.
        """
        if not self.update_info_queue_obj:
            logger.warning(f"Update info queue not initialized, skipping notification for update_id={update_id}")
            return
        
        try:
            # Create notification payload
            notification = {
                "update_id": update_id,
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "event_type": "COMPLETED",
                "service_name": "semantic_model_aggregator"
            }
            
            # Create message
            message = aio_pika.Message(
                body=json.dumps(notification).encode('utf-8'),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                content_type="application/json"
            )
            
            # Publish to update_info_queue
            await self.channel.default_exchange.publish(
                message,
                routing_key=UPDATE_INFO_QUEUE
            )
            
            logger.info(f"Sent update notification to {UPDATE_INFO_QUEUE} for update_id={update_id}")
            
        except Exception as e:
            # Log error but don't raise - notification failure should not break main flow
            logger.error(f"Failed to send update notification for update_id={update_id}: {e}")
    
    async def _invalidate_caches(self):
        """
        Invalidate all cache layers after a successful model update.

        Calls the provider's unified clear endpoint, which clears the provider's
        in-memory cache AND then purges the nginx gateway proxy_cache (in that
        order). Purging only nginx would leave the provider serving its stale
        in-memory model for up to 24h, which nginx would immediately re-cache.

        Non-critical operation - failures are logged but don't affect main flow.
        """
        clear_url = "http://nginx/api/admin/model/cache/clear"
        timeout = 10.0

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(clear_url)

                if response.status_code == 200:
                    result = response.json()
                    logger.info(
                        "Caches invalidated after model update: %s (nginx_cache_purged=%s)",
                        result.get("message", "OK"),
                        result.get("nginx_cache_purged"),
                    )
                else:
                    logger.warning(
                        f"Cache invalidation returned status {response.status_code}: {response.text}"
                    )

        except httpx.TimeoutException:
            logger.warning(f"Cache invalidation timeout after {timeout}s (non-critical)")
        except httpx.RequestError as e:
            logger.warning(f"Cache invalidation request failed (non-critical): {e}")
        except Exception as e:
            logger.warning(f"Unexpected error during cache invalidation (non-critical): {e}")
    
    async def _discard_oldest_incomplete(self):
        """
        Discard oldest incomplete update_id when buffer is full.
        Called when buffer overflow occurs.
        """
        if not self.arrival_order:
            return
        
        # Get oldest update_id
        oldest_update_id = self.arrival_order[0]
        
        # Check if incomplete
        if not self._is_complete(oldest_update_id):
            logger.warning(f"Buffer overflow: discarding oldest incomplete update_id={oldest_update_id} "
                           f"(parts: {list(self.buffer[oldest_update_id]['parts'].keys())}/3)")
            
            error_msg = f"Buffer overflow: discarded due to buffer size limit ({MAX_BUFFER_SIZE})"
            
            # Publish ERROR event
            try:
                await self.status_publisher.publish("ERROR", oldest_update_id, error_details=error_msg)
            except Exception as status_error:
                logger.warning(f"Failed to publish ERROR status event: {status_error}")
            
            # Reject all parts to DLQ
            parts_data = self.buffer[oldest_update_id]["parts"]
            for part_num, part_data in parts_data.items():
                await part_data["message"].reject(requeue=False)
                logger.debug(f"Rejected to DLQ (buffer overflow): update_id={oldest_update_id}, part={part_num}")
            
            # Clean up
            del self.buffer[oldest_update_id]
            self.arrival_order.remove(oldest_update_id)
            if oldest_update_id in self.retry_counts:
                del self.retry_counts[oldest_update_id]
    
    async def _cleanup_expired_buffers(self):
        """
        Background task to clean up expired incomplete buffers and recently processed cache.
        Runs continuously every BUFFER_CLEANUP_INTERVAL seconds.
        """
        logger.info(f"Cleanup task started (interval: {BUFFER_CLEANUP_INTERVAL}s, timeout: {BUFFER_TIMEOUT}s)")
        
        while True:
            try:
                await asyncio.sleep(BUFFER_CLEANUP_INTERVAL)
                
                now = time.time()
                
                # Clean up recently processed cache (TTL expired)
                expired_processed = [
                    uid for uid, completion_time in self.recently_processed.items()
                    if now - completion_time > self.recently_processed_ttl
                ]
                for uid in expired_processed:
                    del self.recently_processed[uid]
                    logger.debug(f"Removed from recently_processed cache: {uid}")
                
                if expired_processed:
                    logger.info(f"Cleaned up {len(expired_processed)} expired entries from recently_processed cache")
                
                # Clean up expired incomplete buffers
                expired_ids = []
                
                # Find all expired incomplete update_ids
                for update_id, data in list(self.buffer.items()):
                    age = now - data["arrival_time"]
                    
                    # Unvollständig UND Timeout überschritten?
                    if age > BUFFER_TIMEOUT and not self._is_complete(update_id):
                        expired_ids.append(update_id)
                        logger.warning(f"TIMEOUT: update_id={update_id} after {age:.1f}s "
                                       f"(parts: {list(data['parts'].keys())}/3) -> DLQ")
                
                # Discard expired update_ids
                for update_id in expired_ids:
                    error_msg = f"Timeout: incomplete after {age:.1f}s (timeout: {BUFFER_TIMEOUT}s)"
                    
                    # Publish ERROR event
                    try:
                        await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
                    except Exception as status_error:
                        logger.warning(f"Failed to publish ERROR status event: {status_error}")
                    
                    # Reject all parts to DLQ
                    parts_data = self.buffer[update_id]["parts"]
                    for part_num, part_data in parts_data.items():
                        await part_data["message"].reject(requeue=False)
                        logger.debug(f"Rejected to DLQ (timeout): update_id={update_id}, part={part_num}")
                    
                    # Clean up
                    del self.buffer[update_id]
                    self.arrival_order.remove(update_id)
                    if update_id in self.retry_counts:
                        del self.retry_counts[update_id]
                
            except Exception as e:
                logger.error(f"Error in cleanup task: {e}")
    
    async def stop(self):
        """Cleanup and shutdown"""
        logger.info("Stopping aggregator...")
        
        # Cancel cleanup task
        if self.cleanup_task:
            self.cleanup_task.cancel()
            try:
                await self.cleanup_task
            except asyncio.CancelledError:
                pass
        
        # Close connection
        if self.connection:
            await self.connection.close()
        
        logger.info("Aggregator stopped")
