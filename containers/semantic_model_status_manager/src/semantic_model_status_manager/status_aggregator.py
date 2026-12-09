import logging
from typing import Dict, List, Optional
from collections import OrderedDict
from datetime import datetime

from semantic_model_status_manager.models import StatusEvent, StatusResponse, EventSummary
from semantic_model_status_manager.config import MAX_CACHED_UPDATES

logger = logging.getLogger(__name__)


class StatusAggregator:
    """
    Aggregates status events and maintains FIFO cache of update statuses.
    Max 10 update_ids cached with FIFO eviction policy.
    """
    
    def __init__(self):
        # OrderedDict für FIFO-Verhalten (älteste zuerst)
        self._cache: OrderedDict[str, List[StatusEvent]] = OrderedDict()
        self._max_cached = MAX_CACHED_UPDATES
        logger.info(f"StatusAggregator initialized with max {self._max_cached} cached updates")
    
    def clear_update(self, update_id: str) -> bool:
        """
        Löscht alle Events für eine bestimmte update_id aus dem Cache.
        Wird verwendet, wenn ein Neustart für die gleiche update_id erkannt wird.
        
        Returns:
            True wenn update_id existierte und gelöscht wurde, False sonst
        """
        if update_id in self._cache:
            event_count = len(self._cache[update_id])
            del self._cache[update_id]
            logger.info(
                f"Cleared cache for update_id: {update_id} "
                f"(removed {event_count} events)"
            )
            return True
        return False
    
    def add_event(self, event: StatusEvent) -> None:
        """
        Fügt ein Event zum Cache hinzu. Bei Überschreitung der Cache-Größe
        wird der älteste Eintrag (FIFO) entfernt.
        
        WICHTIG: Wenn semantic_model_data_receptor ein PROCESSING Event für eine
        bereits existierende update_id sendet, werden alle bisherigen Events
        für diese ID gelöscht (= Neustart der Verarbeitung).
        """
        update_id = event.update_id
        
        # Prüfe auf Neustart: PROCESSING Event vom data_receptor für existierende ID
        is_restart = (
            update_id in self._cache and
            event.service_name == "semantic_model_data_receptor" and
            event.event_type == "PROCESSING"
        )
        
        if is_restart:
            logger.warning(
                f"Detected restart for update_id: {update_id}. "
                f"Clearing {len(self._cache[update_id])} existing events."
            )
            self.clear_update(update_id)
        
        # Event zur Liste hinzufügen (oder neue Liste erstellen)
        if update_id not in self._cache:
            # Check if cache is full -> remove oldest entry (FIFO)
            if len(self._cache) >= self._max_cached:
                oldest_id = next(iter(self._cache))
                removed = self._cache.pop(oldest_id)
                logger.info(
                    f"Cache full, removed oldest update_id: {oldest_id} "
                    f"({len(removed)} events)"
                )
            
            self._cache[update_id] = []
            logger.info(f"New update_id added to cache: {update_id}")
        
        # Event hinzufügen
        self._cache[update_id].append(event)
        
        # Update_id an das Ende verschieben (markiert als "recently used")
        self._cache.move_to_end(update_id)
        
        logger.debug(
            f"Event added: update_id={update_id}, service={event.service_name}, "
            f"type={event.event_type}, total_events={len(self._cache[update_id])}"
        )
    
    def get_status(self, update_id: str) -> Optional[StatusResponse]:
        """
        Gibt den aktuellen Status für eine update_id zurück.
        Returns None wenn update_id nicht im Cache.
        """
        if update_id not in self._cache:
            logger.debug(f"update_id not found in cache: {update_id}")
            return None
        
        events = self._cache[update_id]
        
        if not events:
            logger.warning(f"update_id {update_id} has no events (should not happen)")
            return None
        
        # Events nach Timestamp sortieren
        sorted_events = sorted(events, key=lambda e: e.timestamp)
        
        # Overall Status berechnen
        overall_status = self._calculate_overall_status(sorted_events)
        
        # Current Service ermitteln (letztes PROCESSING Event ohne COMPLETED/ERROR)
        current_service = self._get_current_service(sorted_events)
        
        # Errors prüfen
        has_errors = any(e.event_type == "ERROR" for e in sorted_events)
        error_details = None
        if has_errors:
            first_error = next(e for e in sorted_events if e.event_type == "ERROR")
            error_details = first_error.metadata.get("error_details") if first_error.metadata else None
        
        # DB-Written Status (semantic_model_aggregator COMPLETED)
        is_db_written = any(
            e.service_name == "semantic_model_aggregator" and e.event_type == "COMPLETED"
            for e in sorted_events
        )
        
        # EventSummary Liste erstellen
        event_summaries = [
            EventSummary(
                timestamp=e.timestamp,
                event_type=e.event_type,
                service=e.service_name,
                error_details=e.metadata.get("error_details") if e.metadata and e.event_type == "ERROR" else None
            )
            for e in sorted_events
        ]
        
        return StatusResponse(
            update_id=update_id,
            overall_status=overall_status,
            initiated_at=sorted_events[0].timestamp,
            last_updated=sorted_events[-1].timestamp,
            current_service=current_service,
            events=event_summaries,
            has_errors=has_errors,
            error_details=error_details,
            is_db_written=is_db_written
        )
    
    def _calculate_overall_status(self, sorted_events: List[StatusEvent]) -> str:
        """
        Berechnet den Gesamtstatus basierend auf den Events:
        - "failed" wenn mindestens ein ERROR
        - "completed" wenn mindestens ein COMPLETED von semantic_model_aggregator
        - "processing" sonst
        """
        # Check for errors
        if any(e.event_type == "ERROR" for e in sorted_events):
            return "failed"
        
        # Check for completion (semantic_model_aggregator COMPLETED = final step)
        if any(
            e.service_name == "semantic_model_aggregator" and e.event_type == "COMPLETED"
            for e in sorted_events
        ):
            return "completed"
        
        return "processing"
    
    def _get_current_service(self, sorted_events: List[StatusEvent]) -> Optional[str]:
        """
        Ermittelt den aktuell verarbeitenden Service:
        Letztes PROCESSING Event ohne nachfolgendes COMPLETED/ERROR für diesen Service.
        """
        service_status = {}  # service_name -> last_event_type
        
        for event in sorted_events:
            service_status[event.service_name] = event.event_type
        
        # Finde Services die auf PROCESSING stehen (nicht COMPLETED/ERROR)
        processing_services = [
            service for service, status in service_status.items()
            if status == "PROCESSING"
        ]
        
        # Gib den letzten zurück (basierend auf Event-Reihenfolge)
        if processing_services:
            # Finde letztes PROCESSING Event
            for event in reversed(sorted_events):
                if event.event_type == "PROCESSING" and event.service_name in processing_services:
                    return event.service_name
        
        return None
    
    def get_cache_size(self) -> int:
        """Returns current number of cached update_ids"""
        return len(self._cache)
    
    def get_cached_update_ids(self) -> List[str]:
        """Returns list of all cached update_ids (FIFO order)"""
        return list(self._cache.keys())
