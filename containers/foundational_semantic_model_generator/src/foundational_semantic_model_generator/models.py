from dataclasses import dataclass
from rdflib import Literal
from pydantic import BaseModel, ConfigDict
from typing import List

# ===== Health Check Models =====
class HealthMetadata(BaseModel):
    """Metadata for health check response"""
    timestamp: str
    service: str


class HealthStatus(BaseModel):
    """Health status information"""
    status: str
    rabbitmq: str
    generator: str


class HealthData(BaseModel):
    """Data container for health response"""
    metadata: HealthMetadata
    health: List[HealthStatus]


class HealthCheckResponse(BaseModel):
    """Response wrapper for /health endpoint"""
    model_config = ConfigDict(by_alias=True)
    
    response: HealthData


# ===== RDF Models =====
# Typen für RDF-Terme
RDFTerm = str  # str = URIRef/Literal/BNode


@dataclass(frozen=True)
class EmbeddedTriple:
    """RDF* Embedded Triple: << :subject :predicate :object >>"""
    subject: RDFTerm
    predicate: RDFTerm
    obj: RDFTerm

    def __str__(self):
        # RDF*-Triple: << :subject :predicate :object >>
        return f"<< :{self.subject} :{self.predicate} :{self.obj} >>"


@dataclass(frozen=True)
class Triple:
    """Standard RDF Triple"""
    subject: RDFTerm
    predicate: RDFTerm
    obj: RDFTerm

    def __str__(self):
        # Support for rdf: and rdfs: prefixes
        if self.predicate.startswith("rdf:") or self.predicate.startswith("rdfs:"):
            return f":{self.subject} {self.predicate} :{self.obj} ."
        
        # Check if object is a Literal
        if isinstance(self.obj, Literal):
            return f":{self.subject} :{self.predicate} {self.obj.n3()} ."
        
        # Standard triple
        return f":{self.subject} :{self.predicate} :{self.obj} ."
