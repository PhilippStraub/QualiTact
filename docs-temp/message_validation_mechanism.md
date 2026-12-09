# Nachrichtenverarbeitungs-Mechanismen: RabbitMQ Message Validation & Buffering

**Basiert auf:** `score_csv_receptor` Service  
**Datum:** Februar 2026  
**Zweck:** Referenz-Implementierung für robuste Multi-Part-Message-Verarbeitung

---

## **1. Buffer-Architektur**

### **Datenstruktur**
```python
buffer = {
    "update_id_1": {
        "parts": {
            2: {
                "csv_data": bytes,
                "message": aio_pika.IncomingMessage,
                "filename_prefix": str,
                "queue_type": str
            },
            3: {...}
        },
        "arrival_time": float,  # Timestamp für Timeout-Tracking
        "queue_types_seen": {"qaxtac", "tacxtac"}  # Duplikat-Erkennung
    },
    "update_id_2": {...}
}

# Separate FIFO-Queue für Arrival-Order-Tracking
arrival_order = deque(["update_id_1", "update_id_2", ...])

# Retry-Tracking (persistiert über Requeue hinweg)
retry_counts = {
    "update_id_1": 1,  # Anzahl Retry-Versuche
    "update_id_2": 0
}
```

### **Konfigurierbare Parameter**
| Parameter | Default | Beschreibung | Env Variable |
|-----------|---------|--------------|--------------|
| `MAX_BUFFER_SIZE` | 5 | Max. parallele update_ids | `MAX_BUFFER_SIZE` |
| `BUFFER_TIMEOUT` | 300s | Timeout für unvollständige Messages | `BUFFER_TIMEOUT` |
| `BUFFER_CLEANUP_INTERVAL` | 30s | Cleanup-Task-Intervall | `BUFFER_CLEANUP_INTERVAL` |
| `MAX_RETRIES` | 3 | Max. Retry-Versuche bei temp. Fehlern | `MAX_RETRIES` |
| `RETRY_DELAY_BASE` | 5s | Basis-Delay für exponentiellen Backoff | `RETRY_DELAY_BASE` |

---

## **2. Message-Validierung (vor Buffering)**

### **Phase 1: Kritische Header-Validierung**

**Alle folgenden Fehler → DLQ (requeue=False):**

```python
# 1. Header-Prüfung
if not update_id or update_part is None:
    await message.reject(requeue=False)  # → DLQ
    raise ValueError("Missing headers")

# 2. Type-Validierung
try:
    update_part = int(update_part)
except ValueError:
    await message.reject(requeue=False)  # → DLQ
    raise

# 3. Queue-Zuordnung (erwarteter Part für Queue-Type)
if update_part != expected_update_part:
    await message.reject(requeue=False)  # → DLQ
    raise ValueError("Wrong update_part for queue")

# 4. Body-Verarbeitung
try:
    csv_data = message.body
except Exception:
    await message.reject(requeue=False)  # → DLQ
    raise
```

### **Phase 2: Queue-Type-Duplikat-Erkennung**

```python
# Verhindert mehrere Nachrichten vom selben Queue-Type
if update_id in buffer:
    if queue_type in buffer[update_id]["queue_types_seen"]:
        # DUPLIKAT! → DLQ
        await message.reject(requeue=False)
        raise ValueError("Duplicate message from same queue_type")
```

**Beispiel-Szenario:**
```
Zeit  Nachricht                     Buffer                    Aktion
t1    Part2 (tacxtac, v1)    →     v1:{tacxtac}              ✅ OK
t2    Part2 (tacxtac, v1)    →     -                         ❌ DLQ (Duplikat)
t3    Part3 (qaxtac, v1)     →     v1:{tacxtac, qaxtac}      ✅ OK (andere Queue)
```

---

## **3. Buffer-Management**

### **3.1 Neue update_id**

#### **Fall A: Buffer hat Platz**
```python
if len(buffer) < MAX_BUFFER_SIZE:
    buffer[update_id] = {
        "parts": {update_part: {...}},
        "arrival_time": time.time(),
        "queue_types_seen": {queue_type}
    }
    arrival_order.append(update_id)
    # Nachricht bleibt UNACKNOWLEDGED in RabbitMQ
```

#### **Fall B: Buffer ist voll**
```python
if len(buffer) >= MAX_BUFFER_SIZE:
    # 1. Älteste unvollständige update_id finden
    oldest_update_id = arrival_order[0]
    
    # 2. Prüfen ob unvollständig
    if not is_complete(buffer[oldest_update_id]):
        # 3. Alle Parts verwerfen → DLQ
        for part_num, part_data in buffer[oldest_update_id]["parts"].items():
            await part_data["message"].reject(requeue=False)
        
        # 4. Buffer aufräumen
        del buffer[oldest_update_id]
        arrival_order.remove(oldest_update_id)
    
    # 5. Neue Nachricht buffern
    buffer[new_update_id] = {...}
```

### **3.2 Existierende update_id (Part hinzufügen)**

```python
if update_id in buffer:
    # Queue-Type-Validierung (siehe Phase 2)
    
    # Part hinzufügen
    buffer[update_id]["parts"][update_part] = {...}
    buffer[update_id]["queue_types_seen"].add(queue_type)
    
    # Nachricht bleibt UNACKNOWLEDGED
```

---

## **4. Vervollständigung & ACK-Mechanismus**

### **4.1 Vervollständigungs-Bedingung**

```python
# Alle erwarteten Parts vorhanden?
required_parts = [2, 3]  # Konfigurierbar je nach Service

if all(part in buffer[update_id]["parts"] for part in required_parts):
    # ✅ Vollständig → Verarbeitung starten
    await process_complete_message(update_id)
```

### **4.2 Erfolgreiche Verarbeitung**

```python
async def process_complete_message(update_id):
    try:
        # Schritt 1: Alte Versionen löschen (optional)
        await mongodb.delete_old_versions(update_id)
        
        # Schritt 2: Alle Parts persistieren
        for part_num, part_data in buffer[update_id]["parts"].items():
            await mongodb.store_csv(
                csv_data=part_data["csv_data"],
                filename=f"{part_data['filename_prefix']}_{update_id}.csv",
                update_id=update_id,
                update_part=part_num
            )
        
        # Schritt 3: Verifikation
        if not await mongodb.verify_all_parts_exist(update_id, required_parts):
            raise ValueError("Verification failed")
        
        # Schritt 4: Status-Event publizieren
        await status_publisher.publish("COMPLETED", update_id)
        
        # Schritt 5: ✅ ALLE NACHRICHTEN ACKen (atomar)
        for part_num, part_data in buffer[update_id]["parts"].items():
            await part_data["message"].ack()
            logger.debug(f"ACKed: update_id={update_id}, part={part_num}")
        
        # Schritt 6: Buffer aufräumen
        del buffer[update_id]
        arrival_order.remove(update_id)
        
    except Exception as e:
        logger.error(f"Processing failed: {e}")
        
        # ♻️ ALLE NACHRICHTEN REQUEUEN (atomar)
        for part_num, part_data in buffer[update_id]["parts"].items():
            await part_data["message"].reject(requeue=True)
            logger.warning(f"Requeued: update_id={update_id}, part={part_num}")
        
        # Buffer aufräumen
        del buffer[update_id]
        arrival_order.remove(update_id)
        
        raise  # Exception weitergeben für Error-Handling
```

---

## **5. ACK-Regeln: Die 3 Szenarien**

### **✅ Szenario 1: ACK (Erfolgreiche Verarbeitung)**

**Kommando:**
```python
await message.ack()
```

**Bedingungen (ALLE müssen erfüllt sein):**
1. ✅ Alle erforderlichen Parts sind im Buffer
2. ✅ Alte Versionen erfolgreich gelöscht (falls applicable)
3. ✅ Alle Parts erfolgreich persistiert (MongoDB/GridFS/etc.)
4. ✅ Verifikation erfolgreich
5. ✅ Status-Event erfolgreich publiziert

**Wichtig:** 
- **Atomare Operation:** Alle Parts einer update_id werden zusammen ACKed
- **Erst nach Persistierung:** Niemals vor erfolgreicher Speicherung ACKen
- **Nach ACK:** Nachricht ist permanent aus RabbitMQ entfernt

---

### **❌ Szenario 2: NACK mit Requeue (Temporärer Fehler)**

**Kommando:**
```python
await message.reject(requeue=True)
```

**Bedingungen:**
- MongoDB/Datenbank nicht erreichbar
- Persistierung fehlgeschlagen (Disk voll, Netzwerk-Timeout)
- Verifikation fehlgeschlagen (inkonsistenter State)
- Status-Publisher nicht erreichbar

**Verhalten:**
- Nachricht geht zurück in die Queue
- Wird zu späterem Zeitpunkt erneut zugestellt
- **Exponentieller Backoff:** Delay vor Requeue steigt mit jedem Versuch
- **Max Retries:** Nach 3 Versuchen → DLQ

**Implementierte Retry-Logik:**
```python
# Retry-Count aus separatem Dict lesen (persistiert über Requeue)
current_retry_count = retry_counts.get(update_id, 0)

# Max Retries Check
if current_retry_count >= MAX_RETRIES:
    # Nach 3 Versuchen → DLQ
    await message.reject(requeue=False)
    await status_publisher.publish("ERROR", update_id, 
        error_details=f"Max retries ({MAX_RETRIES}) exceeded")
    del retry_counts[update_id]
else:
    # Retry-Count erhöhen
    retry_counts[update_id] = current_retry_count + 1
    current_retry = retry_counts[update_id]
    
    # Exponentieller Backoff: base * (2 ^ (retry - 1))
    delay = RETRY_DELAY_BASE * (2 ** (current_retry - 1))
    # Retry 1: 5s, Retry 2: 10s, Retry 3: 20s
    
    # Warten vor Requeue (gibt Services Zeit zum Recovery)
    await asyncio.sleep(delay)
    
    # Dann requeue
    await message.reject(requeue=True)
```

**Retry-Beispiel:**
```
Zeit  Versuch  Delay   retry_count  Aktion
t0    1        0s      0            Erster Versuch fails → MongoDB down
t0    -        5s      1            Sleep 5s, dann requeue
t5    2        -       1            Zweiter Versuch fails → immer noch down  
t5    -        10s     2            Sleep 10s, dann requeue
t15   3        -       2            Dritter Versuch fails
t15   -        20s     3            Sleep 20s, dann requeue
t35   4        -       3            Vierter Versuch fails
t35   -        -       3            MAX_RETRIES erreicht → DLQ + ERROR-Event
```

---

### **❌ Szenario 3: NACK ohne Requeue → DLQ (Kritischer Fehler)**

**Kommando:**
```python
await message.reject(requeue=False)
```

**Bedingungen:**

| Fehlertyp | Beschreibung | Beispiel |
|-----------|--------------|----------|
| **Invalide Headers** | `update-id` oder `update-part` fehlt/ungültig | Header ist `None` |
| **Type-Mismatch** | `update-part` ist kein Integer | `update-part: "abc"` |
| **Wrong Queue-Part** | Falscher Part für Queue-Type | Part 3 in tacxtac-Queue |
| **Body-Fehler** | Message Body kann nicht gelesen werden | Korrupte Daten |
| **Queue-Type-Duplikat** | Zweite Nachricht vom selben Queue-Type | 2x Part 2 von tacxtac |
| **Buffer-Overflow** | Buffer voll, älteste unvollständige | 6. update_id bei MAX=5 |
| **Timeout** | Unvollständig nach BUFFER_TIMEOUT | Part 2 liegt 5min ohne Part 3 |
| **Max Retries Exceeded** | Retry-Limit überschritten | 3 Requeue-Versuche fehlgeschlagen |

**Verhalten:**
- Nachricht wird in Dead Letter Queue (DLQ) verschoben
- Ermöglicht manuelle Inspektion und Debugging
- Keine automatische Wiederverarbeitung

---

## **6. Background-Cleanup (Timeout-Mechanismus)**

### **Cleanup-Task**

```python
async def cleanup_expired_buffers():
    """Läuft kontinuierlich alle BUFFER_CLEANUP_INTERVAL Sekunden"""
    
    while True:
        await asyncio.sleep(BUFFER_CLEANUP_INTERVAL)  # Default: 30s
        
        now = time.time()
        expired_ids = []
        
        # Alle Buffer-Einträge prüfen
        for update_id, data in buffer.items():
            age = now - data["arrival_time"]
            parts = data["parts"]
            
            # Unvollständig UND Timeout überschritten?
            if age > BUFFER_TIMEOUT and not is_complete(parts):
                expired_ids.append(update_id)
        
        # Abgelaufene verwerfen
        for update_id in expired_ids:
            logger.warning(f"TIMEOUT: {update_id} after {age:.1f}s → DLQ")
            
            # Alle Parts → DLQ
            for part_num, part_data in buffer[update_id]["parts"].items():
                await part_data["message"].reject(requeue=False)
            
            # Aufräumen
            del buffer[update_id]
            arrival_order.remove(update_id)
```

### **Konfiguration: Environment Variables**

```bash
# Buffer Configuration
MAX_BUFFER_SIZE=5           # Max parallele update_ids
BUFFER_TIMEOUT=300          # 5 Minuten Timeout für unvollständige Messages
BUFFER_CLEANUP_INTERVAL=30  # Prüfung alle 30 Sekunden

# Retry Configuration
MAX_RETRIES=3               # Max Retry-Versuche bevor DLQ
RETRY_DELAY_BASE=5          # Basis-Delay (5s) für exponentiellen Backoff
                            # Retry 1: 5s, Retry 2: 10s, Retry 3: 20s

# Beispiel-Konfigurationen:

# Standard (konservativ, empfohlen)
MAX_BUFFER_SIZE=5
BUFFER_TIMEOUT=300
BUFFER_CLEANUP_INTERVAL=30
MAX_RETRIES=3
RETRY_DELAY_BASE=5

# Hoher Durchsatz (mehr Toleranz)
MAX_BUFFER_SIZE=10
BUFFER_TIMEOUT=600
BUFFER_CLEANUP_INTERVAL=60
MAX_RETRIES=5
RETRY_DELAY_BASE=10

# Niedrige Latenz (aggressiv)
MAX_BUFFER_SIZE=3
BUFFER_TIMEOUT=120
BUFFER_CLEANUP_INTERVAL=15
MAX_RETRIES=2
RETRY_DELAY_BASE=3
```

---

## **7. RabbitMQ-Konfiguration**

### **7.1 QoS-Settings**

```python
await channel.set_qos(prefetch_count=1)
```

**Effekt:**
- Nur **1 unacknowledged Message** gleichzeitig pro Consumer
- Verhindert Buffer-Überflutung
- Fairere Lastverteilung bei mehreren Consumern
- **Trade-off:** Geringerer Durchsatz, höhere Zuverlässigkeit

**Alternative für höheren Durchsatz:**
```python
await channel.set_qos(prefetch_count=10)
# Erlaubt bis zu 10 unacknowledged Messages
# Erfordert größeren MAX_BUFFER_SIZE
```

### **7.2 Dead Letter Exchange Setup**

```python
# 1. Dead Letter Exchange deklarieren
dlx_exchange = await channel.declare_exchange(
    "csv_provider_dlx",
    type=aio_pika.ExchangeType.DIRECT,
    durable=True
)

# 2. Dead Letter Queue deklarieren
dlq = await channel.declare_queue(
    "qaXtac_score_csv_dlq",
    durable=True
)

# 3. DLQ an DLX binden
await dlq.bind(dlx_exchange, routing_key="qaXtac_score_csv_dlq")

# 4. Input Queue mit DLX-Reference
input_queue = await channel.declare_queue(
    "qaXtac_score_csv_queue",
    durable=True,
    arguments={
        "x-dead-letter-exchange": "csv_provider_dlx",
        "x-dead-letter-routing-key": "qaXtac_score_csv_dlq"
    }
)
```

**Effekt:**
- `reject(requeue=False)` → Nachricht wird zu DLX geroutet → landet in DLQ
- DLQ kann später manuell inspiziert werden
- Ermöglicht Replay nach Fehlerkorrektur

---

## **8. Status-Events**

### **Event-Lifecycle**

```python
# Event 1: Erste Part-Nachricht empfangen
if len(buffer[update_id]["parts"]) == 1:
    await status_publisher.publish("PROCESSING", update_id)

# Event 2: Beide Parts erfolgreich gespeichert
# (VOR dem ACK, NACH der Persistierung)
if successfully_stored:
    await status_publisher.publish("COMPLETED", update_id)
    # DANN erst ACKen

# Event 3: Fehler während Verarbeitung (Message Handler)
except Exception as e:
    if update_id:  # Falls verfügbar
        await status_publisher.publish("ERROR", update_id, error_details=str(e))

# Event 4: Buffer-Overflow (älteste update_id verworfen)
if buffer_full:
    error_msg = f"Buffer overflow: discarded due to buffer size limit ({MAX_BUFFER_SIZE})"
    await status_publisher.publish("ERROR", oldest_update_id, error_details=error_msg)
    # DANN reject(requeue=False) → DLQ

# Event 5: Timeout (unvollständig nach BUFFER_TIMEOUT)
if age > BUFFER_TIMEOUT and not is_complete(update_id):
    error_msg = f"Timeout: incomplete after {age:.1f}s (timeout: {BUFFER_TIMEOUT}s)"
    await status_publisher.publish("ERROR", update_id, error_details=error_msg)
    # DANN reject(requeue=False) → DLQ
```

### **Status-Event-Struktur** (Beispiel)

```python
{
    "status": "PROCESSING" | "COMPLETED" | "ERROR",
    "update_id": "v1_2024-01-15",
    "timestamp": "2024-01-15T10:30:00Z",
    "service": "score_csv_receptor",
    "error_details": "..."  # Optional, nur bei ERROR
}
```

### **ERROR-Event-Details nach Fehlertyp**

| Fehlertyp | error_details Beispiel |
|-----------|------------------------|
| Invalide Header | `"Missing headers"` oder `"Invalid update-part: abc"` |
| Wrong Queue-Part | `"Wrong update-part 3 for queue tacxtac (expected 2)"` |
| Queue-Type-Duplikat | `"Duplicate message from queue_type 'tacxtac'"` |
| Buffer-Overflow | `"Buffer overflow: discarded due to buffer size limit (5)"` |
| Timeout | `"Timeout: incomplete after 301.2s (timeout: 300s)"` |
| **Max Retries Exceeded** | `"Max retries (3) exceeded for update_id=v1 -> REJECTED"` |
| MongoDB-Fehler | `"Error storing CSV files: Connection refused"` (mit Requeue + Delay) |

**Wichtig:** ERROR-Events werden für **ALLE** DLQ-Verwerfungen publiziert (inkl. Buffer-Overflow und Timeout).

---

## **9. Implementierungs-Checkliste für andere Komponenten**

### **Kern-Features (im score_csv_receptor implementiert)**

- [x] **Header-Validierung:** `update-id`, `update-part` validieren
- [x] **Atomares ACK:** Alle Parts zusammen ACKen oder alle requeuen
- [x] **Kritische Fehler → DLQ:** `reject(requeue=False)` für invalide Messages
- [x] **Temporäre Fehler → Requeue mit Delay:** Exponentieller Backoff implementiert
- [x] **DLX/DLQ Setup:** Dead Letter Exchange und Queues konfiguriert
- [x] **QoS Setting:** `prefetch_count=1` gesetzt
- [x] **Multi-Update-Buffer:** Mehrere update_ids parallel (bis MAX_BUFFER_SIZE)
- [x] **Queue-Type-Validierung:** Duplikat-Erkennung verhindert doppelte Messages
- [x] **Buffer-Size-Limit:** Overflow-Handling mit älteste-zuerst-Verwerfung
- [x] **Arrival-Order-Tracking:** FIFO-Queue für Priorisierung
- [x] **Timeout-Mechanismus:** Background-Task räumt abgelaufene Messages auf
- [x] **Retry-Counter mit Exponential Backoff:** Max 3 Retries mit 5s, 10s, 20s Delays
- [x] **ERROR-Events:** Für alle DLQ-Verwerfungen (inkl. Timeout, Overflow, Max Retries)

### **Empfohlene Monitoring-Metriken**

- **Buffer-Größe:** Aktuelle Anzahl gebufferter update_ids (log bei jedem Buffering)
- **Timeout-Rate:** Anzahl Timeouts pro Stunde
- **DLQ-Verwerfungen:** Nach Typ gruppiert (Timeout, Duplikat, Overflow, Max Retries)
- **ERROR-Events:** Alle DLQ-Verwerfungen produzieren ERROR-Events
- **Retry-Statistiken:** Durchschnittliche Anzahl Retries pro erfolgreichem ACK
- **ACK/NACK-Ratio:** Erfolgsquote der Verarbeitung
- **Verarbeitungszeit:** Von erstem Part-Empfang bis ACK
- **Requeue-Delays:** Tracking der exponentiellen Backoff-Zeiten

---

## **10. Kritische Fehlerszenarien & Verhalten**

| Szenario | Service-Verhalten | RabbitMQ-State | ERROR-Event | Resultat |
|----------|-------------------|----------------|-------------|----------|
| **Part 2 kommt, Part 3 nie** | Timeout nach 300s → beide Parts reject(requeue=False) | Beide → DLQ | ✅ "Timeout: incomplete..." | ❌ Beide verworfen |
| **Beide Parts, MongoDB down (kurz)** | Retry 1: wait 5s + requeue, Retry 2: wait 10s + requeue | Beide → zurück in Queue | ❌ Keine (nur bei max retries) | ♻️ Erfolg nach Recovery |
| **Beide Parts, MongoDB down (dauerhaft)** | Nach 3 Retries (35s total) → DLQ | Beide → DLQ | ✅ "Max retries (3) exceeded..." | ❌ Beide verworfen |
| **6 parallele Updates bei MAX=5** | Älteste unvollständige → reject(requeue=False) | Älteste → DLQ | ✅ "Buffer overflow..." | ❌ Älteste verworfen |
| **2x Part 2 (Duplikat)** | Zweite Nachricht → reject(requeue=False) | Duplikat → DLQ | ✅ "Duplicate message..." | ❌ Duplikat verworfen |
| **Service Restart während Buffering** | Buffer geleert, retry_counts bleiben, Messages unacked | Alle → zurück in Queue | ❌ Keine | ♻️ Neuverarbeitung (retry_count bleibt) |
| **Korrupte Message-Body** | reject(requeue=False) | → DLQ | ✅ "Failed to process message body..." | ❌ Sofort verworfen |
| **GridFS speichert nur Part 2** | Rollback + retry mit delay (3x) | Beide → zurück in Queue | ❌ Keine (Retry-Mechanismus) | ♻️ Retry mit Backoff |

---

## **11. Best Practices**

### **✅ DO (Implementiert im score_csv_receptor)**

1. **Immer atomar ACKen:** Alle zusammengehörigen Nachrichten zusammen
2. **Erst persistieren, dann ACKen:** Niemals vor erfolgreicher Speicherung
3. **Rollback bei Partial Failure:** Inkonsistente States vermeiden
4. **Strukturiertes Logging:** `update_id`, `part`, `queue_type`, `retry_count` loggen
5. **Timeout implementieren:** Background-Task räumt nach 300s auf
6. **DLQ nutzen:** Alle kritischen Fehler und max retries landen in DLQ
7. **Retry mit Exponential Backoff:** 5s, 10s, 20s Delays geben Services Zeit zur Recovery
8. **Max Retries begrenzen:** Nach 3 Versuchen automatisch in DLQ
9. **ERROR-Events publizieren:** Bei allen DLQ-Verwerfungen (auch Timeout, Overflow, Max Retries)
10. **Retry-Counts persistent tracken:** Separate Dict überlebt Requeue

### **❌ DON'T**

1. **Nicht einzeln ACKen:** Part 2 ACKen, Part 3 requeuen → inkonsistent
2. **Nicht vor Persistierung ACKen:** Datenverlust bei Crash
3. **Nicht endlos requeuen:** MAX_RETRIES verhindert Endless Loops
4. **Nicht ohne Delay requeuen:** Exponentieller Backoff ist essentiell
5. **Nicht ohne Timeout buffern:** Cleanup-Task verhindert Memory-Leaks
6. **Nicht ohne DLX:** Kritische Fehler würden Queue blockieren
7. **Nicht `prefetch_count` ignorieren:** =1 verhindert Buffer-Überflutung
8. **Nicht ERROR-Events vergessen:** Vollständige Historie für Debugging nötig

---

## **12. Code-Template für andere Services**

```python
import asyncio
import time
from collections import deque
from typing import Dict, Any, Optional

class MessageProcessor:
    def __init__(self):
        self.buffer: Dict[str, Dict[str, Any]] = {}
        self.arrival_order: deque = deque()
        self.retry_counts: Dict[str, int] = {}  # Persistiert über Requeue
        self.max_buffer_size = 5
        self.buffer_timeout = 300  # seconds
        self.cleanup_interval = 30  # seconds
        self.max_retries = 3
        self.retry_delay_base = 5  # seconds
        self.cleanup_task: Optional[asyncio.Task] = None
    
    async def start(self):
        """Start message processing and cleanup task"""
        self.cleanup_task = asyncio.create_task(self._cleanup_expired_buffers())
        await self._consume_messages()
    
    async def _consume_messages(self):
        """Main message consumption loop"""
        async with queue.iterator() as queue_iter:
            async for message in queue_iter:
                try:
                    await self._handle_message(message)
                except Exception as e:
                    logger.error(f"Error handling message: {e}")
                    # Continue processing
    
    async def _handle_message(self, message):
        """Process single message with validation and buffering"""
        
        # 1. Header validation
        update_id = message.headers.get("update-id")
        update_part = message.headers.get("update-part")
        
        if not update_id or update_part is None:
            await message.reject(requeue=False)  # → DLQ
            raise ValueError("Missing headers")
        
        # 2. Max retries check
        current_retry_count = self.retry_counts.get(update_id, 0)
        if current_retry_count >= self.max_retries:
            error_msg = f"Max retries ({self.max_retries}) exceeded"
            await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
            await message.reject(requeue=False)  # → DLQ
            del self.retry_counts[update_id]
            raise ValueError(error_msg)
        
        # 3. Queue-type duplicate check
        if update_id in self.buffer:
            if self._is_duplicate(update_id, queue_type):
                await message.reject(requeue=False)  # → DLQ
                raise ValueError("Duplicate queue_type")
        
        # 3. Buffer size management
        if update_id not in self.buffer and len(self.buffer) >= self.max_buffer_size:
            await self._discard_oldest_incomplete()
        
        # 4. Add to buffer
        if update_id not in self.buffer:
            self.buffer[update_id] = {
                "parts": {},
                "arrival_time": time.time(),
                "queue_types_seen": set()
            }
            self.arrival_order.append(update_id)
        
        self.buffer[update_id]["parts"][update_part] = {
            "data": message.body,
            "message": message,
            "queue_type": queue_type
        }
        self.buffer[update_id]["queue_types_seen"].add(queue_type)
        
        # 5. Check if complete
        if self._is_complete(update_id):
            await self._process_complete(update_id)
    
    async def _process_complete(self, update_id):
        """Process complete message set"""
        try:
            # Persist all parts
            await self._persist_all_parts(update_id)
            
            # Verify
            await self._verify_persistence(update_id)
            
            # ACK all messages atomically
            for part_data in self.buffer[update_id]["parts"].values():
                await part_data["message"].ack()
            
            # Cleanup
            del self.buffer[update_id]
            self.arrival_order.remove(update_id)
            
            # Clean up retry count on success
            if update_id in self.retry_counts:
                del self.retry_counts[update_id]
            
        except Exception as e:
            logger.error(f"Processing failed: {e}")
            
            # Increment retry count
            self.retry_counts[update_id] = self.retry_counts.get(update_id, 0) + 1
            current_retry = self.retry_counts[update_id]
            
            # Calculate exponential backoff: base * (2 ^ (retry - 1))
            delay = self.retry_delay_base * (2 ** (current_retry - 1))
            
            logger.info(f"Waiting {delay}s before requeue (retry {current_retry}/{self.max_retries})")
            
            # Wait to give services time to recover
            await asyncio.sleep(delay)
            
            # Requeue all messages atomically
            for part_data in self.buffer[update_id]["parts"].values():
                await part_data["message"].reject(requeue=True)
            
            # Cleanup
            del self.buffer[update_id]
            self.arrival_order.remove(update_id)
            raise
    
    async def _cleanup_expired_buffers(self):
        """Background task for timeout handling"""
        while True:
            await asyncio.sleep(self.cleanup_interval)
            
            now = time.time()
            for update_id, data in list(self.buffer.items()):
                age = now - data["arrival_time"]
                
                if age > self.buffer_timeout and not self._is_complete(update_id):
                    logger.warning(f"Timeout: {update_id} → DLQ")
                    
                    # Publish ERROR event for timeout
                    error_msg = f"Timeout: incomplete after {age:.1f}s (timeout: {self.buffer_timeout}s)"
                    try:
                        await self.status_publisher.publish("ERROR", update_id, error_details=error_msg)
                    except Exception as e:
                        logger.warning(f"Failed to publish ERROR event: {e}")
                    
                    # Reject to DLQ
                    for part_data in data["parts"].values():
                        await part_data["message"].reject(requeue=False)
                    
                    del self.buffer[update_id]
                    self.arrival_order.remove(update_id)
                    
                    # Clean up retry count
                    if update_id in self.retry_counts:
                        del self.retry_counts[update_id]
    
    async def _discard_oldest_incomplete(self):
        """Discard oldest incomplete buffer when full"""
        if not self.arrival_order:
            return
        
        oldest_update_id = self.arrival_order[0]
        
        if oldest_update_id in self.buffer and not self._is_complete(oldest_update_id):
            logger.warning(f"Buffer overflow: discarding {oldest_update_id}")
            
            # Publish ERROR event for buffer overflow
            error_msg = f"Buffer overflow: discarded due to buffer size limit ({self.max_buffer_size})"
            try:
                await self.status_publisher.publish("ERROR", oldest_update_id, error_details=error_msg)
            except Exception as e:
                logger.warning(f"Failed to publish ERROR event: {e}")
            
            # Reject to DLQ
            for part_data in self.buffer[oldest_update_id]["parts"].values():
                await part_data["message"].reject(requeue=False)
            
            del self.buffer[oldest_update_id]
            self.arrival_order.remove(oldest_update_id)
            
            # Clean up retry count
            if oldest_update_id in self.retry_counts:
                del self.retry_counts[oldest_update_id]
    
    def _is_complete(self, update_id) -> bool:
        """Check if all required parts are present"""
        required_parts = [2, 3]  # Customize per service
        return all(p in self.buffer[update_id]["parts"] for p in required_parts)
    
    async def stop(self):
        """Cleanup and shutdown"""
        if self.cleanup_task:
            self.cleanup_task.cancel()
```

---

## **Änderungshistorie**

| Datum | Version | Änderung |
|-------|---------|----------|
| 2026-02 | 1.0 | Initiale Version basierend auf score_csv_receptor |
| 2026-02 | 1.1 | ERROR-Events für Buffer-Overflow und Timeout ergänzt |
| 2026-02 | 1.2 | Retry-Mechanismus mit Exponential Backoff (MAX_RETRIES=3) implementiert |

---

**Lizenz:** Interne Dokumentation  
**Kontakt:** QualiTact Development Team
