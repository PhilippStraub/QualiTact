import asyncio
import base64
import json
import logging
from typing import Optional, Dict

import aio_pika
from aio_pika.exceptions import AMQPError

from semantic_model_data_receptor.config import (
    RABBITMQ_URL,
    OUTPUT_QUEUES,
    QUEUE_CONFIG
)
from semantic_model_data_receptor.status_publisher import StatusPublisher

logger = logging.getLogger(__name__)


class DataDispatcher:
    """Manages RabbitMQ connection and dispatches model update data to queues"""
    
    def __init__(self):
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.is_healthy = False
        
        # Output queue references for publishing
        self.output_queues = {}
        
        # Status publisher for tracking
        self.status_publisher = StatusPublisher("semantic_model_data_receptor")

    async def start(self):
        """Starts the dispatcher with automatic retry on connection failures"""
        logger.info("Starting Data Dispatcher Service...")
        logger.info(f"Output Queues (passive): {OUTPUT_QUEUES}")
        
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

                # Connect to all output queues (passive mode)
                await self._connect_queues()
                
                # Initialize status publisher
                await self.status_publisher.initialize(self.channel)

                self.is_healthy = True
                logger.info("All queues successfully connected (passive mode)")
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
                logger.error(f"Unexpected error starting dispatcher: {e}")
                self.is_healthy = False
                raise

    async def _connect_queues(self):
        """Connects to all output queues in passive mode (queues must exist)"""
        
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
                logger.error(
                    f"Make sure the queue is created by the consuming service first "
                    f"(foundational-semantic-model-generator, score-analysis-project, "
                    f"score-analysis-project-tacxtac)"
                )
                raise

    async def dispatch_update(
        self, 
        update_id: str,
        files: Dict[str, bytes]
    ) -> None:
        """
        Dispatches model update data to all three queues
        
        Args:
            update_id: Unique update identifier
            files: Dictionary with file contents {filename: bytes}
            
        Raises:
            ValueError: If required files are missing
            AMQPError: If publishing to queues fails
        """
        if not self.is_healthy or not self.connection or self.connection.is_closed:
            raise RuntimeError("Dispatcher is not connected to RabbitMQ")
        
        logger.info(f"Dispatching update {update_id} to queues...")
        
        # Validate that all required files are present
        required_files = set(QUEUE_CONFIG["foundation"]["files"].values())
        required_files.update(QUEUE_CONFIG["tacxtac"]["files"].values())
        required_files.update(QUEUE_CONFIG["qaxtac"]["files"].values())
        
        # Map actual filenames to expected keys
        file_mapping = {
            "quality-attribute-classification-overview.xlsx": None,
            "tactic-classification-overview.xlsx": None,
            "data-quality-attributes.xlsx": None,
            "data-tactics.xlsx": None
        }
        
        for filename, content in files.items():
            if filename in file_mapping:
                file_mapping[filename] = content
        
        # Check for missing files
        missing = [name for name, content in file_mapping.items() if content is None]
        if missing:
            raise ValueError(f"Missing required files: {', '.join(missing)}")
        
        # Encode files to base64
        qa_classification_b64 = base64.b64encode(
            file_mapping["quality-attribute-classification-overview.xlsx"]
        ).decode()
        tactic_classification_b64 = base64.b64encode(
            file_mapping["tactic-classification-overview.xlsx"]
        ).decode()
        qa_data_b64 = base64.b64encode(
            file_mapping["data-quality-attributes.xlsx"]
        ).decode()
        tactic_data_b64 = base64.b64encode(
            file_mapping["data-tactics.xlsx"]
        ).decode()
        
        # Track successful publishes for error handling
        published_queues = []
        
        try:
            # 1. Publish to foundation_data_queue (update_part=1)
            foundation_config = QUEUE_CONFIG["foundation"]
            foundation_body = {
                "qa_file": qa_classification_b64,
                "tactics_file": tactic_classification_b64
            }
            await self._publish_to_queue(
                foundation_config["queue"],
                foundation_body,
                update_id,
                foundation_config["update_part"]
            )
            published_queues.append(foundation_config["queue"])
            
            # 2. Publish to tacXtac_data_queue (update_part=2)
            tacxtac_config = QUEUE_CONFIG["tacxtac"]
            tacxtac_body = {
                "tactics_file": tactic_data_b64
            }
            await self._publish_to_queue(
                tacxtac_config["queue"],
                tacxtac_body,
                update_id,
                tacxtac_config["update_part"]
            )
            published_queues.append(tacxtac_config["queue"])
            
            # 3. Publish to qaXtac_data_queue (update_part=3)
            qaxtac_config = QUEUE_CONFIG["qaxtac"]
            qaxtac_body = {
                "qa_file": qa_data_b64,
                "tactics_file": tactic_data_b64
            }
            await self._publish_to_queue(
                qaxtac_config["queue"],
                qaxtac_body,
                update_id,
                qaxtac_config["update_part"]
            )
            published_queues.append(qaxtac_config["queue"])
            
            logger.info(
                f"Successfully dispatched update {update_id} to all queues: "
                f"{', '.join(published_queues)}"
            )
            
            # Publish COMPLETED status event (after ALL queues successful)
            await self.status_publisher.publish("COMPLETED", update_id)
            
        except Exception as e:
            # Log which queues were successful before the failure
            error_msg = str(e)
            if published_queues:
                error_detail = f"Partial failure. Successfully published to: {', '.join(published_queues)}. Error: {error_msg}"
                logger.error(f"Partial failure dispatching update {update_id}. {error_detail}")
            else:
                error_detail = f"Failed to dispatch to any queue. Error: {error_msg}"
                logger.error(f"Failed to dispatch update {update_id} to any queue")
            
            # Publish ERROR status event
            await self.status_publisher.publish("ERROR", update_id, error_details=error_detail)
            raise

    async def _publish_to_queue(
        self,
        queue_name: str,
        body: dict,
        update_id: str,
        update_part: int
    ) -> None:
        """
        Publishes a message to a specific queue
        
        Args:
            queue_name: Name of the queue
            body: Message body as dictionary
            update_id: Update identifier for header
            update_part: Update part number for header
        """
        queue = self.output_queues.get(queue_name)
        if not queue:
            raise ValueError(f"Queue '{queue_name}' not found in connected queues")
        
        # Create message
        message_body = json.dumps(body).encode()
        message = aio_pika.Message(
            body=message_body,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            headers={
                "update-id": update_id,
                "update-part": update_part
            }
        )
        
        # Publish to queue via default exchange
        await self.channel.default_exchange.publish(
            message,
            routing_key=queue_name
        )
        
        logger.info(
            f"Published message to '{queue_name}' - "
            f"update-id: {update_id}, update-part: {update_part}"
        )

    async def close(self):
        """Closes the RabbitMQ connection"""
        if self.connection and not self.connection.is_closed:
            await self.connection.close()
            logger.info("RabbitMQ connection closed")
        self.is_healthy = False
