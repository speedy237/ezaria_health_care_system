from .base import Connector, FetchContext
from .ctgov import CTGovConnector
from .europepmc import EuropePMCConnector
from .pmc_oa import PMCOAConnector
from .pubmed import PubMedConnector
from .synthea import SyntheaConnector

CONNECTORS: dict[str, type[Connector]] = {
    "pubmed": PubMedConnector,
    "europepmc": EuropePMCConnector,
    "pmc_oa": PMCOAConnector,
    "ctgov": CTGovConnector,
    "synthea": SyntheaConnector,
}

__all__ = ["CONNECTORS", "Connector", "FetchContext"]
