"""SPARQL Query Templates for Fuseki"""

from semantic_model_provider.config import GRAPH_URI


def get_full_model_query() -> str:
    """
    CONSTRUCT query to retrieve the complete model from the named graph.
    Returns all triples including RDF-star annotations.
    """
    return f"""
    CONSTRUCT {{ ?s ?p ?o }}
    WHERE {{
        GRAPH <{GRAPH_URI}> {{
            ?s ?p ?o
        }}
    }}
    """


def get_quality_attributes_query() -> str:
    """
    SELECT query to retrieve all Quality Attributes.
    Returns unique QA identifiers (Characteristics and SubCharacteristics).
    
    Note: QAs are now organized hierarchically:
    - Characteristic (top-level QAs)
    - SubCharacteristic (sub-level QAs)
    """
    return f"""
    PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    PREFIX : <http://example.org/>
    
    SELECT DISTINCT ?qa
    WHERE {{
        GRAPH <{GRAPH_URI}> {{
            ?qa rdf:type ?type .
            FILTER (?type = :Characteristic || ?type = :SubCharacteristic)
        }}
    }}
    ORDER BY ?qa
    """


def get_all_tactics_query() -> str:
    """
    SELECT query to retrieve all Tactics with their types.
    """
    return f"""
    PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    PREFIX : <http://example.org/>
    
    SELECT DISTINCT ?tactic ?type
    WHERE {{
        GRAPH <{GRAPH_URI}> {{
            ?tactic rdf:type ?type .
            FILTER (?type = :DesignTactic || ?type = :ImplementationTactic || ?type = :Tactic)
        }}
    }}
    ORDER BY ?tactic
    """


def get_design_tactics_query() -> str:
    """
    SELECT query to retrieve Design Tactics only.
    """
    return f"""
    PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    PREFIX : <http://example.org/>
    
    SELECT DISTINCT ?tactic
    WHERE {{
        GRAPH <{GRAPH_URI}> {{
            ?tactic rdf:type :DesignTactic .
        }}
    }}
    ORDER BY ?tactic
    """


def get_implementation_tactics_query() -> str:
    """
    SELECT query to retrieve Implementation Tactics only.
    """
    return f"""
    PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    PREFIX : <http://example.org/>
    
    SELECT DISTINCT ?tactic
    WHERE {{
        GRAPH <{GRAPH_URI}> {{
            ?tactic rdf:type :ImplementationTactic .
        }}
    }}
    ORDER BY ?tactic
    """


def get_relevant_tactics_query(qa_uris: list[str], min_qa_score: float, min_tactic_score: float, include_relations: bool) -> str:
    """
    Query to retrieve relevant tactics based on Quality Attributes.
    
    Args:
        qa_uris: List of full QA URIs (e.g., ['http://example.org/Security', ...])
        min_qa_score: Minimum score threshold for QA-Tactic relations (impacts)
        min_tactic_score: Minimum score threshold for Tactic-Tactic relations (affects)
        include_relations: Whether to include tactic-to-tactic relations
    
    Returns SPARQL query that finds:
    1. All tactics that impact the selected QAs with score >= min_qa_score, including QA and impact scores
    2. Optionally: affects/affectedBy relations between those tactics with score >= min_tactic_score
    """
    
    # Build QA filter
    qa_values = ", ".join([f"<{uri}>" for uri in qa_uris])
    
    if include_relations:
        # Complex query with tactic relations
        return f"""
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        PREFIX : <http://example.org/>
        
        SELECT DISTINCT ?tactic ?tacticType ?qa ?qaScore
                        ?relatedTactic ?relatedTacticType ?relation ?score
        WHERE {{
            GRAPH <{GRAPH_URI}> {{
                # Find relevant tactics with their QA impacts
                << ?tactic :impacts ?qa >> :Score ?qaScore .
                ?tactic rdf:type ?tacticType .
                FILTER (?tacticType = :DesignTactic || ?tacticType = :ImplementationTactic || ?tacticType = :Tactic)
                FILTER (?qa IN ({qa_values}))
                FILTER (?qaScore >= {min_qa_score})

                # Find relations between relevant tactics
                OPTIONAL {{
                    {{
                        << ?tactic :affects ?relatedTactic >> :Score ?score .
                        ?relatedTactic rdf:type ?relatedTacticType .
                        FILTER (?relatedTacticType = :DesignTactic || ?relatedTacticType = :ImplementationTactic || ?relatedTacticType = :Tactic)
                        FILTER (ABS(?score) >= {min_tactic_score})
                        BIND("affects" AS ?relation)
                        
                        # Ensure relatedTactic is also relevant
                        << ?relatedTactic :impacts ?qa2 >> :Score ?impactScore2 .
                        FILTER (?qa2 IN ({qa_values}))
                        FILTER (?impactScore2 >= {min_qa_score})
                    }}
                    UNION
                    {{
                        << ?relatedTactic :affects ?tactic >> :Score ?score .
                        ?relatedTactic rdf:type ?relatedTacticType .
                        FILTER (?relatedTacticType = :DesignTactic || ?relatedTacticType = :ImplementationTactic || ?relatedTacticType = :Tactic)
                        FILTER (ABS(?score) >= {min_tactic_score})
                        BIND("affectedBy" AS ?relation)
                        
                        # Ensure relatedTactic is also relevant
                        << ?relatedTactic :impacts ?qa2 >> :Score ?impactScore2 .
                        FILTER (?qa2 IN ({qa_values}))
                        FILTER (?impactScore2 >= {min_qa_score})
                    }}
                }}
            }}
        }}
        ORDER BY ?tactic ?qa ?relatedTactic
        """
    else:
        # Simple query without relations
        return f"""
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        PREFIX : <http://example.org/>
        
        SELECT DISTINCT ?tactic ?tacticType ?qa ?qaScore
        WHERE {{
            GRAPH <{GRAPH_URI}> {{
                << ?tactic :impacts ?qa >> :Score ?qaScore .
                ?tactic rdf:type ?tacticType .
                FILTER (?tacticType = :DesignTactic || ?tacticType = :ImplementationTactic || ?tacticType = :Tactic)
                FILTER (?qa IN ({qa_values}))
                FILTER (?qaScore >= {min_qa_score})
            }}
        }}
        ORDER BY ?tactic ?qa
        """


def get_quality_attributes_taxonomy_query() -> str:
    """
    SELECT query to retrieve Quality Attributes taxonomy.
    Returns Characteristics with their SubCharacteristics.
    
    Returns:
        - ?characteristic: URI of the Characteristic
        - ?subCharacteristic: URI of the SubCharacteristic (if any)
    """
    return f"""
    PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    PREFIX : <http://example.org/>
    
    SELECT DISTINCT ?characteristic ?subCharacteristic
    WHERE {{
        GRAPH <{GRAPH_URI}> {{
            # Get all Characteristics
            ?characteristic rdf:type :Characteristic .
            
            # Optionally get their SubCharacteristics
            OPTIONAL {{
                ?characteristic :hasSubQualityAttribute ?subCharacteristic .
                ?subCharacteristic rdf:type :SubCharacteristic .
            }}
        }}
    }}
    ORDER BY ?characteristic ?subCharacteristic
    """


def get_tactics_taxonomy_query() -> str:
    """
    SELECT query to retrieve Tactics taxonomy.
    Returns Categories with their associated Tactics.
    
    Returns:
        - ?category: URI of the Category
        - ?tactic: URI of the Tactic (if any)
        - ?tacticType: Type of the Tactic (DesignTactic or ImplementationTactic)
    """
    return f"""
    PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
    PREFIX : <http://example.org/>
    
    SELECT DISTINCT ?category ?tactic ?tacticType
    WHERE {{
        GRAPH <{GRAPH_URI}> {{
            # Get all Categories
            ?category rdf:type :Category .
            
            # Optionally get Tactics that belong to this Category
            OPTIONAL {{
                ?tactic :hasCategory ?category .
                ?tactic rdf:type ?tacticType .
                FILTER (?tacticType = :DesignTactic || ?tacticType = :ImplementationTactic || ?tacticType = :Tactic)
            }}
        }}
    }}
    ORDER BY ?category ?tactic
    """
