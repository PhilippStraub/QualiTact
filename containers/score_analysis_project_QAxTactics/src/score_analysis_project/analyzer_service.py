import asyncio
import base64
import json
import logging
import traceback
from typing import Optional

import aio_pika
from aio_pika.exceptions import AMQPError, ChannelPreconditionFailed

from score_analysis_project.config import (
    RABBITMQ_URL,
    QUEUE_CONFIG,
    INPUT_QUEUES,
    OUTPUT_QUEUES_PASSIVE,
    OUTPUT_QUEUES_CREATE,
    DEAD_LETTER_QUEUES,
    DEAD_LETTER_EXCHANGE,
    DLQ_MAPPING
)
from score_analysis_project.analyzer import analyze_scores
from score_analysis_project.status_publisher import StatusPublisher

logger = logging.getLogger(__name__)


class ScoreAnalyzer:
    def __init__(self):
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.is_healthy = False
        
        # Output queue references for publishing
        self.output_queues = {}
        
        # Status publisher
        self.status_publisher = StatusPublisher("score_analysis_project_QAxTactics")

    async def start(self):
        """Starts the score analyzer with automatic retry on connection failures"""
        logger.info("Starting Score Analyzer Service...")
        logger.info(f"Input Queues: {INPUT_QUEUES}")
        logger.info(f"Output Queues (create): {OUTPUT_QUEUES_CREATE}")
        logger.info(f"Output Queues (passive): {OUTPUT_QUEUES_PASSIVE}")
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

                # QoS: sequential processing
                await self.channel.set_qos(prefetch_count=1)

                # Declare all queues (input + output passive)
                await self._declare_queues()
                
                # Initialize status publisher
                await self.status_publisher.initialize(self.channel)

                self.is_healthy = True
                logger.info("All queues successfully declared/connected, starting consumption")
                
                # Start consuming from input queues
                tasks = []
                for queue_type, config in QUEUE_CONFIG["input"].items():
                    queue_name = config["queue"]
                    queue = await self.channel.get_queue(queue_name)
                    tasks.append(
                        asyncio.create_task(
                            self._consume_queue(queue, queue_type, config)
                        )
                    )
                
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
                logger.error(f"Unexpected error starting analyzer: {e}")
                self.is_healthy = False
                raise

    async def _declare_queues(self):
        """Declares all input, output and dead letter queues with DLX configuration"""
        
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
        
        # 4. Declare Output Queues (we create them for downstream services)
        for queue_name in OUTPUT_QUEUES_CREATE:
            try:
                logger.info(f"Declaring output queue: {queue_name}")
                queue = await self.channel.declare_queue(
                    queue_name,
                    durable=True
                )
                
                # Store output queue references for publishing
                self.output_queues[queue_name] = queue
                logger.info(f"Output queue '{queue_name}' successfully declared")
                
            except ChannelPreconditionFailed as e:
                logger.warning(f"Output queue '{queue_name}' already exists: {e}")
                
                # Recreate channel after precondition failed
                self.channel = await self.connection.channel()
                await self.channel.set_qos(prefetch_count=1)
                
                # Re-declare exchange after channel recreation
                await self.channel.declare_exchange(
                    DEAD_LETTER_EXCHANGE,
                    type=aio_pika.ExchangeType.DIRECT,
                    durable=True
                )
                
                queue = await self.channel.declare_queue(queue_name, passive=True)
                self.output_queues[queue_name] = queue
                logger.info(f"Output queue '{queue_name}' connected (passive)")
                
            except AMQPError as e:
                logger.error(f"AMQP error declaring output queue '{queue_name}': {e}")
                raise
        
        # 5. Connect to Output Queues (passive mode - created by other services)
        for queue_name in OUTPUT_QUEUES_PASSIVE:
            try:
                logger.info(f"Connecting to output queue: {queue_name} (passive mode)")
                queue = await self.channel.declare_queue(
                    queue_name,
                    passive=True  # Don't create, just connect to existing queue
                )
                
                # Store output queue references for publishing
                self.output_queues[queue_name] = queue
                logger.info(f"Output queue '{queue_name}' connected (passive)")
                
            except AMQPError as e:
                logger.error(f"AMQP error connecting to output queue '{queue_name}': {e}")
                logger.error(f"Make sure the queue is created by semantic-model-generator first")
                raise

    async def _consume_queue(self, queue: aio_pika.Queue, queue_type: str, config: dict):
        """Consumes messages from a specific queue"""
        queue_name = config["queue"]
        expected_part = config["expected_update_part"]
        
        logger.info(f"Subscribing to queue: {queue_name} (type: {queue_type}, expected update-part: {expected_part})")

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
                    
                    # Log error with full traceback but continue processing next messages
                    logger.error(f"[{queue_type}] Error processing message: {e}")
                    logger.error(f"[{queue_type}] Traceback:\n{traceback.format_exc()}")
                    logger.info(f"[{queue_type}] Consumer continues with next message...")
                    # Service bleibt am Leben und verarbeitet weitere Nachrichten

    async def _handle_message(self, message: aio_pika.IncomingMessage, queue_type: str, config: dict):
        """Handles a single message from input queue"""
        async with message.process(requeue=False):
            headers = message.headers or {}
            update_id = headers.get("update-id")
            update_part = headers.get("update-part")
            
            expected_part = config["expected_update_part"]
            queue_name = config["queue"]
            output_queue_json = config["output_queue_json"]
            output_queue_csv = config["output_queue_csv"]
            
            # Log received message for debugging
            logger.debug(f"[{queue_type}] Received message - update-id: {update_id}, update-part: {update_part}")
            
            # Validate headers
            if not update_id:
                error_msg = f"[{queue_type}] Message without update-id header -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            if update_part is None:
                error_msg = f"[{queue_type}] Message without update-part header -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            # Convert to int
            try:
                update_part = int(update_part)
            except (ValueError, TypeError):
                error_msg = f"[{queue_type}] Invalid update-part value: {update_part} -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            # Validate expected update-part
            if update_part != expected_part:
                error_msg = (
                    f"[{queue_type}] Invalid update-part: {update_part}, "
                    f"expected: {expected_part} -> REJECTED (moved to DLQ)"
                )
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            logger.info(f"[{queue_type}] Processing message with update-id: {update_id}, update-part: {update_part}")
            
            # Publish PROCESSING status event
            await self.status_publisher.publish("PROCESSING", update_id)
            
            # Parse message body
            try:
                body = json.loads(message.body.decode())
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                error_msg = f"[{queue_type}] Invalid JSON in message body: {e} -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            # Validate required fields
            qa_file_b64 = body.get("qa_file")
            tactics_file_b64 = body.get("tactics_file")
            
            if not qa_file_b64 or not tactics_file_b64:
                error_msg = (
                    f"[{queue_type}] Missing required fields (qa_file or tactics_file) "
                    f"-> REJECTED (moved to DLQ)"
                )
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            # Decode Excel files
            try:
                qa_file = base64.b64decode(qa_file_b64)
                tactics_file = base64.b64decode(tactics_file_b64)
            except Exception as e:
                error_msg = f"[{queue_type}] Error decoding base64 files: {e} -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            # Process Excel files and generate scores
            try:
                json_output, csv_df = await analyze_scores(qa_file, tactics_file)
                logger.info(f"[{queue_type}] Successfully analyzed scores for update-id: {update_id}")
                logger.info(f"[{queue_type}] Generated {len(json_output['Scores'])} score entries")
            except Exception as e:
                error_msg = f"[{queue_type}] Error analyzing scores: {e}"
                logger.error(error_msg)
                logger.error(f"[{queue_type}] Analysis failed for update-id: {update_id}")
                raise
            
            # Publish JSON to output queue
            try:
                await self._publish_json(output_queue_json, json_output, update_id, update_part)
            except Exception as e:
                error_msg = f"[{queue_type}] Error publishing JSON to '{output_queue_json}': {e}"
                logger.error(error_msg)
                raise
            
            # Publish CSV to output queue
            try:
                await self._publish_csv(output_queue_csv, csv_df, update_id, update_part)
            except Exception as e:
                error_msg = f"[{queue_type}] Error publishing CSV to '{output_queue_csv}': {e}"
                logger.error(error_msg)
                raise
            
            # Publish COMPLETED status event (after BOTH queue publishes)
            await self.status_publisher.publish("COMPLETED", update_id)
            
            logger.info(
                f"[{queue_type}] Successfully processed and published scores for update-id: {update_id}"
            )

    async def _publish_json(self, output_queue_name: str, json_output: dict, update_id: str, update_part: int):
        """
        Publishes generated JSON scores to output queue
        
        Args:
            output_queue_name: Name of the output queue
            json_output: JSON dictionary to publish
            update_id: Update ID from input message
            update_part: Update part from input message
        """
        try:
            output_queue = self.output_queues.get(output_queue_name)
            
            if not output_queue:
                raise ValueError(f"Output queue '{output_queue_name}' not found")
            
            # Create message
            json_body = json.dumps(json_output, ensure_ascii=False)
            message = aio_pika.Message(
                body=json_body.encode('utf-8'),
                headers={
                    "update-id": update_id,
                    "update-part": update_part,
                    "content-type": "application/json"
                },
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT
            )
            
            # Publish to output queue
            await self.channel.default_exchange.publish(
                message,
                routing_key=output_queue_name
            )
            
            logger.info(f"Published JSON scores to queue '{output_queue_name}' with update-id: {update_id}")
        except Exception as e:
            logger.error(f"Failed to publish JSON to queue '{output_queue_name}': {e}")
            raise

    async def _publish_csv(self, output_queue_name: str, csv_df, update_id: str, update_part: int):
        """
        Publishes generated CSV scores to output queue
        
        Args:
            output_queue_name: Name of the output queue
            csv_df: Pandas DataFrame to convert to CSV
            update_id: Update ID from input message
            update_part: Update part from input message
        """
        try:
            output_queue = self.output_queues.get(output_queue_name)
            
            if not output_queue:
                raise ValueError(f"Output queue '{output_queue_name}' not found")
            
            # Convert DataFrame to CSV string
            csv_content = csv_df.to_csv(index=False)
            
            # Create message
            message = aio_pika.Message(
                body=csv_content.encode('utf-8'),
                headers={
                    "update-id": update_id,
                    "update-part": update_part,
                    "content-type": "text/csv"
                },
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT
            )
            
            # Publish to output queue
            await self.channel.default_exchange.publish(
                message,
                routing_key=output_queue_name
            )
            
            logger.info(f"Published CSV scores to queue '{output_queue_name}' with update-id: {update_id}")
        except Exception as e:
            logger.error(f"Failed to publish CSV to queue '{output_queue_name}': {e}")
            raise
