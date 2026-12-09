import asyncio
import base64
import io
import json
import logging
from typing import Optional

import aio_pika
from aio_pika.exceptions import AMQPError, ChannelPreconditionFailed
import pandas as pd

from foundational_semantic_model_generator.config import (
    RABBITMQ_URL,
    QUEUE_CONFIG,
    INPUT_QUEUES,
    OUTPUT_QUEUES,
    DEAD_LETTER_QUEUES,
    DEAD_LETTER_EXCHANGE,
    DLQ_MAPPING
)
from foundational_semantic_model_generator.models import Triple
from foundational_semantic_model_generator.status_publisher import StatusPublisher

logger = logging.getLogger(__name__)


class Generator:
    def __init__(self):
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.is_healthy = False
        
        # Output queue references für publishing
        self.output_queues = {}
        
        # Status publisher
        self.status_publisher = StatusPublisher("foundational_semantic_model_generator")

    async def start(self):
        """Starts the generator with automatic retry on connection failures"""
        logger.info("Starting Foundational Semantic Model Generator...")
        logger.info(f"Input Queues: {INPUT_QUEUES}")
        logger.info(f"Output Queues: {OUTPUT_QUEUES}")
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

                # Declare all queues (input + output)
                await self._declare_queues()
                
                # Initialize status publisher
                await self.status_publisher.initialize(self.channel)

                self.is_healthy = True
                logger.info("All queues successfully declared, starting consumption")
                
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
                logger.error(f"Unexpected error starting generator: {e}")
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
        
        # 4. Connect to Output Queues (passive mode - created by aggregator with DLX)
        for queue_name in OUTPUT_QUEUES:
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
                    
                    # Log error but continue processing next messages
                    logger.error(f"[{queue_type}] Error processing message: {e}")
                    logger.error(f"[{queue_type}] Consumer continues with next message...")

    async def _handle_message(self, message: aio_pika.IncomingMessage, queue_type: str, config: dict):
        """Handles a single message from input queue"""
        async with message.process(requeue=False):
            headers = message.headers or {}
            update_id = headers.get("update-id")
            update_part = headers.get("update-part")
            
            expected_part = config["expected_update_part"]
            queue_name = config["queue"]
            output_queue = config["output_queue"]
            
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
            tactics_file_b64 = body.get("tactics_file")
            qa_file_b64 = body.get("qa_file")
            
            if not tactics_file_b64 or not qa_file_b64:
                error_msg = (
                    f"[{queue_type}] Missing required fields (tactics_file or qa_file) "
                    f"-> REJECTED (moved to DLQ)"
                )
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            # Decode Excel files
            try:
                tactics_file = base64.b64decode(tactics_file_b64)
                qa_file = base64.b64decode(qa_file_b64)
            except Exception as e:
                error_msg = f"[{queue_type}] Error decoding base64 files: {e} -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            # Process Excel files and generate TTL
            try:
                ttl_content = await self._process_excel_files(tactics_file, qa_file)
                logger.info(f"[{queue_type}] Successfully generated TTL model for update-id: {update_id}")
                
                # Log excerpt of generated model
                lines = ttl_content.split("\n")
                excerpt_lines = min(10, len(lines))
                excerpt = "\n".join(lines[:excerpt_lines])
                logger.info(f"[{queue_type}] Generated TTL model (first {excerpt_lines} lines):\n{excerpt}")
            except Exception as e:
                error_msg = f"[{queue_type}] Error processing Excel files: {e}"
                logger.error(error_msg)
                raise
            
            # Publish to output queue
            await self._publish_model(output_queue, ttl_content, update_id, update_part)
            
            # Publish COMPLETED status event (after successful queue publish)
            await self.status_publisher.publish("COMPLETED", update_id)
            
            logger.info(
                f"[{queue_type}] Successfully processed and published model for update-id: {update_id}"
            )

    async def _process_excel_files(self, tactics_file: bytes, qa_file: bytes) -> str:
        """
        Processes Excel files and generates Turtle (TTL) model
        
        Args:
            tactics_file: Tactics Excel file as bytes
            qa_file: Quality Attributes Excel file as bytes
            
        Returns:
            TTL string
        """
        turtle_content = []
        
        # Process Tactics Excel
        try:
            df_tactics = pd.read_excel(io.BytesIO(tactics_file))
            logger.info(f"Successfully loaded tactics Excel file with {len(df_tactics)} rows")
            
            # Extract unique types and create subClassOf triples
            unique_types = df_tactics['Type'].dropna().unique()
            for tactic_type in unique_types:
                type_subject = str(tactic_type).replace(" ", "_")
                # type_triple = Triple(type_subject, "rdf:type", "rdfs:Class")
                subclass_triple = Triple(type_subject, "rdfs:subClassOf", "Tactic")
                # turtle_content.append(str(type_triple))
                turtle_content.append(str(subclass_triple))

            # Extract unique categories
            unique_categories = df_tactics['Category'].dropna().unique()
            for category_type in unique_categories:
                category_subject = str(category_type).replace(" ", "_")
                category_triple = Triple(category_subject, "rdf:type", "Category")
                turtle_content.append(str(category_triple))

            # Extract each tactic as triple
            for index, row in df_tactics.iterrows():
                tactic = row.get('Tactics')
                tactic_type = row['Type']
                tactic_category = row['Category']
                
                if pd.notna(tactic):
                    subject = str(tactic).replace(" ", "_").replace("/", "_or_").replace(",", "_or_")
                    obj_type = str(tactic_type).replace(" ", "_")
                    obj_category = str(tactic_category).replace(" ", "_")
                    
                    triple_type = Triple(subject, "rdf:type", obj_type)
                    triple_cat = Triple(subject, "hasCategory", obj_category)
                    turtle_content.append(str(triple_type))
                    turtle_content.append(str(triple_cat))
                    
        except Exception as e:
            logger.error(f"Error processing tactics Excel file: {e}")
            raise
        
        # Process Quality Attributes Excel
        try:
            df_qa = pd.read_excel(io.BytesIO(qa_file))
            logger.info(f"Successfully loaded quality attributes Excel file with {len(df_qa)} rows")
            
            for index, row in df_qa.iterrows():
                quality_attribute = row.get('Quality Attribute')
                qa_type = row['Type according to ISO25059']
                qa_part_of_characteristic = row['Part of Charateristic']
                
                if pd.notna(quality_attribute):
                    subject = str(quality_attribute).replace(" ", "_").replace("/", "_or_").replace(",", "_or_")
                    obj_type = str(qa_type).replace(" ", "_").replace("/", "_or_").replace(",", "_or_")

                    triple = Triple(subject, "rdf:type", obj_type)
                    turtle_content.append(str(triple))
                    if obj_type == "SubCharacteristic":
                        subject_char = str(qa_part_of_characteristic).replace(" ", "_").replace("/", "_or_").replace(",", "_or_")
                        object = subject
                        triple_char = Triple(subject_char, "hasSubQualityAttribute", object)
                        turtle_content.append(str(triple_char))
                    



        except Exception as e:
            logger.error(f"Error processing quality attributes Excel file: {e}")
            raise
        
        # Build complete TTL content
        ttl_lines = [
            "@prefix : <http://example.org/> .",
            "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .",
            "@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
            "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .",
            "",
            ":Tactic rdf:type rdfs:Class .",
            ":Category rdf:type rdfs:Class .",
            ":hasCategory rdf:type rdf:Property ; rdfs:domain :Tactic ; rdfs:range :Category .",
            "",
            ":QualityAttribute rdf:type rdfs:Class .",
            ":Characteristic rdf:type rdfs:Class ; rdfs:subClassOf :QualityAttribute .",
            ":SubCharacteristic rdf:type rdfs:Class ; rdfs:subClassOf :Characteristic .",
            ":hasSubQualityAttribute rdf:type rdf:Property ; rdfs:domain :QualityAttribute ; rdfs:range :QualityAttribute ."
        ]
        
        ttl_lines.extend(turtle_content)
        
        return "\n".join(ttl_lines)

    async def _publish_model(self, output_queue_name: str, ttl_content: str, update_id: str, update_part: int):
        """
        Publishes generated TTL model to output queue
        
        Args:
            output_queue_name: Name of the output queue
            ttl_content: TTL string to publish
            update_id: Update ID from input message
            update_part: Update part from input message
        """
        output_queue = self.output_queues.get(output_queue_name)
        
        if not output_queue:
            raise ValueError(f"Output queue '{output_queue_name}' not found")
        
        # Create message
        message = aio_pika.Message(
            body=ttl_content.encode('utf-8'),
            headers={
                "update-id": update_id,
                "update-part": update_part,
                "content-type": "text/turtle"
            },
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT
        )
        
        # Publish to output queue
        await self.channel.default_exchange.publish(
            message,
            routing_key=output_queue_name
        )
        
        logger.info(f"Published TTL model to queue '{output_queue_name}' with update-id: {update_id}")
