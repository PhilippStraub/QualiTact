"""
Shared Status Publisher Module for Status Event Publishing to RabbitMQ Topic Exchange.

This module provides a reusable StatusPublisher class that can be integrated into
any service to publish status events to the semantic_model.status topic exchange.

Usage:
    from status_publisher import StatusPublisher
    
    # In your service class __init__:
    self.status_publisher = StatusPublisher("my_service_name")
    
    # After establishing RabbitMQ connection:
    await self.status_publisher.initialize(your_channel)
    
    # When starting processing:
    await self.status_publisher.publish("PROCESSING", update_id)
    
    # After successful completion:
    await self.status_publisher.publish("COMPLETED", update_id)
    
    # On error:
    await self.status_publisher.publish("ERROR", update_id, error_details=str(e))
"""

import json
import logging
from datetime import datetime
from typing import Optional

import aio_pika

logger = logging.getLogger(__name__)


class StatusPublisher:
    """
    Publishes status events to semantic_model.status topic exchange.
    
    Status events track the progress of semantic model updates through the system.
    Each service publishes PROCESSING, COMPLETED, or ERROR events with update_id.
    """
    
    # Exchange configuration (same for all services)
    EXCHANGE_NAME = "semantic_model.status"
    ROUTING_KEY = "updates"
    
    def __init__(self, service_name: str):
        """
        Initialize StatusPublisher for a specific service.
        
        Args:
            service_name: Name of the service (e.g., "semantic_model_data_receptor")
        """
        self.service_name = service_name
        self.channel: Optional[aio_pika.Channel] = None
        self.exchange: Optional[aio_pika.Exchange] = None
        self.is_initialized = False
        
        logger.info(f"StatusPublisher created for service: {service_name}")
    
    async def initialize(self, channel: aio_pika.Channel):
        """
        Initialize the status publisher with a RabbitMQ channel.
        Declares the topic exchange (idempotent operation).
        
        Args:
            channel: Active RabbitMQ channel
        """
        self.channel = channel
        
        try:
            # Declare topic exchange (idempotent - safe to call multiple times)
            logger.info(f"[{self.service_name}] Declaring topic exchange: {self.EXCHANGE_NAME}")
            self.exchange = await self.channel.declare_exchange(
                self.EXCHANGE_NAME,
                type=aio_pika.ExchangeType.TOPIC,
                durable=True
            )
            self.is_initialized = True
            logger.info(
                f"[{self.service_name}] StatusPublisher initialized "
                f"(exchange: {self.EXCHANGE_NAME}, routing_key: {self.ROUTING_KEY})"
            )
        except Exception as e:
            logger.error(f"[{self.service_name}] Failed to initialize StatusPublisher: {e}")
            raise
    
    async def publish(
        self,
        event_type: str,
        update_id: str,
        error_details: Optional[str] = None
    ):
        """
        Publishesstatatus event to the topic exchange.
        
        Args:
            event_type: One of "PROCESSING", "COMPLETED", "ERROR"
            update_id: Unique identifier for the update
            error_details: Optional error description (only for ERROR events)
        
        Raises:
            RuntimeError: If publisher is not initialized
            ValueError: If event_type is invalid
        """
        if not self.is_initialized or not self.exchange:
            logger.warning(
                f"[{self.service_name}] StatusPublisher not initialized, "
                f"skipping event: {event_type} for update_id={update_id}"
            )
            return
        
        # Validate event_type
        valid_types = {"PROCESSING", "COMPLETED", "ERROR"}
        if event_type not in valid_types:
            raise ValueError(
                f"Invalid event_type: {event_type}. Must be one of {valid_types}"
            )
        
        # Create event payload
        event = {
            "update_id": update_id,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "event_type": event_type,
            "service_name": self.service_name,
            "metadata": {"error_details": error_details} if error_details else None
        }
        
        try:
            # Publish to topic exchange
            message = aio_pika.Message(
                body=json.dumps(event).encode('utf-8'),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                content_type="application/json"
            )
            
            await self.exchange.publish(
                message,
                routing_key=self.ROUTING_KEY
            )
            
            log_msg = (
                f"[{self.service_name}] Published status event: "
                f"{event_type} for update_id={update_id}"
            )
            if error_details:
                log_msg += f" (error: {error_details[:100]}...)"
            
            logger.info(log_msg)
            
        except Exception as e:
            # Log error but don't raise - status publishing should not break main flow
            logger.error(
                f"[{self.service_name}] Failed to publish status event "
                f"{event_type} for update_id={update_id}: {e}"
            )
