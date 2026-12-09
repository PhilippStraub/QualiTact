import asyncio
import json
import logging
from typing import Optional

import aio_pika
from aio_pika.exceptions import AMQPError, ChannelPreconditionFailed
from rdflib import Literal, XSD

from semantic_model_generator.config import (
    RABBITMQ_URL,
    QUEUE_CONFIG,
    INPUT_QUEUES,
    OUTPUT_QUEUES,
    DEAD_LETTER_QUEUES,
    DEAD_LETTER_EXCHANGE,
    DLQ_MAPPING
)
from semantic_model_generator.models import EmbeddedTriple, Triple, generate_ttl_model
from semantic_model_generator.status_publisher import StatusPublisher

logger = logging.getLogger(__name__)


class Generator:
    def __init__(self):
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.is_healthy = False
        
        # Output queue references für publishing
        self.output_queues = {}
        
        # Status publishers for both queue types (qaXtac and tacXtac)
        self.status_publishers = {
            "qaXtac": StatusPublisher("semantic_model_generator_qaxtac"),
            "tacXtac": StatusPublisher("semantic_model_generator_tacxtac")
        }

    async def start(self):
        """Starts the generator with automatic retry on connection failures"""
        logger.info("Starting Semantic Model Generator...")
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
                
                # Initialize status publishers for both queue types
                for queue_type, publisher in self.status_publishers.items():
                    await publisher.initialize(self.channel)
                    logger.info(f"StatusPublisher initialized for {queue_type}")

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
                    # Extract update_id and publish ERROR event
                    try:
                        update_id = message.headers.get("update-id") if message.headers else None
                        if update_id:
                            status_publisher = self.status_publishers.get(queue_type)
                            if status_publisher:
                                await status_publisher.publish("ERROR", update_id, error_details=str(e))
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
            except ValueError as e:
                error_msg = f"[{queue_type}] Invalid update-part value '{update_part}' -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg) from e
            
            # Validate update-part matches expected value
            if update_part != expected_part:
                error_msg = (
                    f"[{queue_type}] Invalid update-part: expected {expected_part}, got {update_part} "
                    f"(update-id={update_id}) -> REJECTED (moved to DLQ)"
                )
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            logger.info(f"[{queue_type}] Processing message: update-id={update_id}, update-part={update_part}")
            
            # Publish PROCESSING status event
            status_publisher = self.status_publishers.get(queue_type)
            if status_publisher:
                await status_publisher.publish("PROCESSING", update_id)
            
            # Parse JSON
            try:
                json_data = json.loads(message.body.decode("utf-8"))
            except json.JSONDecodeError as e:
                error_msg = f"[{queue_type}] Invalid JSON (update-id={update_id}): {e} -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg) from e
            
            # Generate TTL model
            try:
                ttl_model = self._generate_ttl_from_json(json_data, queue_type)
                
                # Log excerpt of generated model
                lines = ttl_model.split("\n")
                excerpt_lines = min(10, len(lines))
                excerpt = "\n".join(lines[:excerpt_lines])
                logger.info(f"[{queue_type}] Generated TTL model (first {excerpt_lines} lines):\n{excerpt}")
                
                # Publish to output queue
                await self._publish_model(ttl_model, config["output_queue"], update_id, update_part)
                
                # Publish COMPLETED status event (after successful queue publish)
                status_publisher = self.status_publishers.get(queue_type)
                if status_publisher:
                    await status_publisher.publish("COMPLETED", update_id)
                
                logger.info(f"[{queue_type}] Successfully processed and published (update-id={update_id})")
                
            except Exception as e:
                error_msg = f"[{queue_type}] Error processing message (update-id={update_id}): {e} -> REJECTED (moved to DLQ)"
                logger.error(error_msg)
                raise ValueError(error_msg) from e

    def _generate_ttl_from_json(self, data: dict, queue_type: str) -> str:
        """Generates TTL model from JSON data"""
        triples = []
        
        # Validate Scores array exists
        if "Scores" not in data or not data["Scores"]:
            raise ValueError("Invalid JSON structure: missing 'Scores' array")
        
        first_score = data["Scores"][0]
        
        # Determine structure based on queue type and validate JSON content
        if queue_type == "qaXtac":
            # QualityAttribute-Tactic structure (from qaXtac_score_queue)
            # Validate that JSON contains expected fields
            if "QualityAttribute" not in first_score or "Tactic" not in first_score:
                raise ValueError(
                    f"Invalid JSON for qaXtac queue: expected 'QualityAttribute' and 'Tactic' fields, "
                    f"but found: {list(first_score.keys())}"
                )
            name1 = 'Tactic'
            name2 = 'QualityAttribute'
            predicate = 'impacts'
            logger.debug(f"[{queue_type}] Using QualityAttribute-Tactic structure")
            
        elif queue_type == "tacXtac":
            # Tactic-Tactic structure (from tacXtac_score_queue)
            # Validate that JSON contains expected fields
            if "Tactic1" not in first_score or "Tactic2" not in first_score:
                raise ValueError(
                    f"Invalid JSON for tacXtac queue: expected 'Tactic1' and 'Tactic2' fields, "
                    f"but found: {list(first_score.keys())}"
                )
            name1 = 'Tactic1'
            name2 = 'Tactic2'
            predicate = 'affects'
            logger.debug(f"[{queue_type}] Using Tactic-Tactic structure")
            
        else:
            raise ValueError(f"Unknown queue type: {queue_type}")
        
        # Process all scores
        for score_data in data['Scores']:
            # Validate required fields exist (second instance validation)
            try:
                entity1 = score_data[name1]
                entity2 = score_data[name2]
                score = score_data['Score']
                confidence = score_data['Confidence']
                score_minus_conf = score_data['Score_minus_conf']
            except KeyError as e:
                raise ValueError(
                    f"Missing required field in JSON for {queue_type} structure: {e}. "
                    f"Expected fields: {name1}, {name2}, Score, Confidence, Score_minus_conf"
                )
            
            # Sanitize names for RDF
            subject = entity1.replace(" ", "_").replace("/", "_or_").replace(",", "_or_")
            obj = entity2.replace(" ", "_").replace("/", "_or_").replace(",", "_or_")
            
            # Create embedded triple
            inner = EmbeddedTriple(subject, predicate, obj)
            
            # Create triples with scores
            triples.append(Triple(inner, "Score", Literal(score, datatype=XSD.float)))
            triples.append(Triple(inner, "Confidence", Literal(confidence, datatype=XSD.float)))
            triples.append(Triple(inner, "ScoreMinusConf", Literal(score_minus_conf, datatype=XSD.float)))
        
        # Generate complete TTL model
        ttl_model = generate_ttl_model(triples)
        
        logger.info(f"[{queue_type}] Generated model with {len(triples)} triples from {len(data['Scores'])} scores")
        
        return ttl_model

    async def _publish_model(self, ttl_model: str, output_queue_name: str, update_id: str, update_part: int):
        """Publishes generated TTL model to output queue"""
        message = aio_pika.Message(
            body=ttl_model.encode("utf-8"),
            headers={
                "update-id": update_id,
                "update-part": update_part,
                "content-type": "text/turtle"
            },
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT
        )
        
        # Publish to default exchange with queue name as routing key
        await self.channel.default_exchange.publish(
            message,
            routing_key=output_queue_name
        )
        
        logger.debug(f"Published to {output_queue_name}: update-id={update_id}, update-part={update_part}")
