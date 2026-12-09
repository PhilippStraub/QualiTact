import asyncio
import json
import logging
from typing import Optional
from datetime import datetime

import aio_pika
from aio_pika.exceptions import AMQPError, ChannelPreconditionFailed

from semantic_model_status_manager.config import (
    RABBITMQ_URL,
    STATUS_TOPIC_EXCHANGE,
    STATUS_TOPIC_ROUTING_KEY,
    STATUS_QUEUE_NAME
)
from semantic_model_status_manager.models import StatusEvent
from semantic_model_status_manager.status_aggregator import StatusAggregator

logger = logging.getLogger(__name__)


class StatusConsumer:
    """
    RabbitMQ Consumer für Status-Updates.
    Hört auf Topic Exchange 'semantic_model.status' mit Routing Key 'updates'.
    """
    
    def __init__(self, aggregator: StatusAggregator):
        self.connection: Optional[aio_pika.Connection] = None
        self.channel: Optional[aio_pika.Channel] = None
        self.aggregator = aggregator
        self.is_healthy = False
    
    async def start(self):
        """Starts the status consumer with automatic retry on connection failures"""
        logger.info("Starting Status Consumer Service...")
        logger.info(f"Exchange: {STATUS_TOPIC_EXCHANGE}")
        logger.info(f"Routing Key: {STATUS_TOPIC_ROUTING_KEY}")
        logger.info(f"Queue: {STATUS_QUEUE_NAME}")
        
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
                
                # Declare exchange and queue
                await self._declare_exchange_and_queue()
                
                self.is_healthy = True
                logger.info("Exchange and queue successfully declared, starting consumption")
                
                # Start consuming
                queue = await self.channel.get_queue(STATUS_QUEUE_NAME)
                await self._consume_queue(queue)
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
                logger.error(f"Unexpected error starting consumer: {e}")
                self.is_healthy = False
                raise
    
    async def _declare_exchange_and_queue(self):
        """Declares Topic Exchange and binds queue"""
        
        # 1. Declare Topic Exchange
        try:
            logger.info(f"Declaring Topic Exchange: {STATUS_TOPIC_EXCHANGE}")
            exchange = await self.channel.declare_exchange(
                STATUS_TOPIC_EXCHANGE,
                type=aio_pika.ExchangeType.TOPIC,
                durable=True
            )
            logger.info(f"Topic Exchange '{STATUS_TOPIC_EXCHANGE}' successfully declared")
        except Exception as e:
            logger.error(f"Error declaring Topic Exchange: {e}")
            raise
        
        # 2. Declare Queue
        try:
            logger.info(f"Declaring Queue: {STATUS_QUEUE_NAME}")
            queue = await self.channel.declare_queue(
                STATUS_QUEUE_NAME,
                durable=True,
                arguments={}
            )
            logger.info(f"Queue '{STATUS_QUEUE_NAME}' successfully declared")
        except ChannelPreconditionFailed as e:
            logger.warning(f"Queue '{STATUS_QUEUE_NAME}' already exists: {e}")
            # Recreate channel and reconnect passively
            self.channel = await self.connection.channel()
            await self.channel.set_qos(prefetch_count=1)
            exchange = await self.channel.declare_exchange(
                STATUS_TOPIC_EXCHANGE,
                type=aio_pika.ExchangeType.TOPIC,
                durable=True
            )
            queue = await self.channel.declare_queue(STATUS_QUEUE_NAME, passive=True)
            logger.info(f"Queue '{STATUS_QUEUE_NAME}' connected (passive)")
        except AMQPError as e:
            logger.error(f"AMQP error declaring Queue '{STATUS_QUEUE_NAME}': {e}")
            raise
        
        # 3. Bind Queue to Exchange with Routing Key
        try:
            logger.info(
                f"Binding queue '{STATUS_QUEUE_NAME}' to exchange '{STATUS_TOPIC_EXCHANGE}' "
                f"with routing key '{STATUS_TOPIC_ROUTING_KEY}'"
            )
            await queue.bind(exchange, routing_key=STATUS_TOPIC_ROUTING_KEY)
            logger.info("Queue successfully bound to exchange")
        except Exception as e:
            logger.error(f"Error binding queue to exchange: {e}")
            raise
    
    async def _consume_queue(self, queue: aio_pika.Queue):
        """Consumes messages from the status queue"""
        logger.info(f"Starting to consume messages from queue: {queue.name}")
        
        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                async with message.process(requeue=True):
                    try:
                        await self._process_message(message)
                    except Exception as e:
                        logger.error(f"Error processing message: {e}")
                        # Message wird automatisch requeued durch process(requeue=True)
                        raise
    
    async def _process_message(self, message: aio_pika.IncomingMessage):
        """Processes a single status update message"""
        try:
            # Parse JSON
            body = json.loads(message.body.decode())
            logger.debug(f"Received status update: {body}")
            
            # Validate and parse as StatusEvent
            # Handle ISO timestamp string -> datetime conversion
            if "timestamp" in body and isinstance(body["timestamp"], str):
                body["timestamp"] = datetime.fromisoformat(body["timestamp"].replace("Z", "+00:00"))
            
            event = StatusEvent(**body)
            
            # Add to aggregator
            self.aggregator.add_event(event)
            
            logger.info(
                f"Status event processed: update_id={event.update_id}, "
                f"service={event.service_name}, type={event.event_type}"
            )
            
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in message: {e}")
            logger.error(f"Message body: {message.body}")
            raise
        except Exception as e:
            logger.error(f"Error processing status event: {e}")
            logger.error(f"Message body: {message.body}")
            raise
    
    async def close(self):
        """Closes RabbitMQ connection"""
        if self.connection and not self.connection.is_closed:
            await self.connection.close()
            logger.info("RabbitMQ connection closed")
