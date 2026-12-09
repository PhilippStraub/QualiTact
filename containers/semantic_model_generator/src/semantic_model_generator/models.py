from dataclasses import dataclass
from typing import Union, List
from rdflib import Literal, XSD
from pydantic import BaseModel, ConfigDict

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
    """Standard RDF Triple with literal object"""
    subject: Union[RDFTerm, EmbeddedTriple]
    predicate: RDFTerm
    obj: Union[RDFTerm, Literal]

    def __str__(self):
        # Standard Triple: subject :predicate "object"^^xsd:float .
        return f"{self.subject} :{self.predicate} \"{self.obj}\"^^xsd:float ."


def generate_ttl_model(triples: list[Triple]) -> str:
    """
    Generates a complete Turtle (TTL) model from a list of triples.
    
    Args:
        triples: List of Triple objects
        
    Returns:
        Complete TTL string with prefixes and all triples
    """
    lines = [
        ""
    ]
    
    for triple in triples:
        lines.append(str(triple))
    
    return "\n".join(lines)
