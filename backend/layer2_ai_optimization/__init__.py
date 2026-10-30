"""
NEXUS-EVAC Layer 2 AI & Topological Optimization Core
Exports:
  - PhysicsInformedEvolveGCN, LineGraphExtractor, EvolveGCNHLayer
  - DifferentiableSinkhornAllocator, get_primary_and_split_shelters
  - CCMLeidenPartitioner, run_standard_louvain, run_unconstrained_leiden
  - CausalShockwaveReconfigurator
  - Layer2OptimizationOrchestrator
"""

from backend.layer2_ai_optimization.pi_evolvegcn import (
    PhysicsInformedEvolveGCN,
    LineGraphExtractor,
    EvolveGCNHLayer
)
from backend.layer2_ai_optimization.sinkhorn_optimal_transport import (
    DifferentiableSinkhornAllocator,
    get_primary_and_split_shelters
)
from backend.layer2_ai_optimization.ccm_leiden_partitioner import (
    CCMLeidenPartitioner,
    run_standard_louvain,
    run_unconstrained_leiden
)
from backend.layer2_ai_optimization.causal_shockwave_surgery import (
    CausalShockwaveReconfigurator
)
from backend.layer2_ai_optimization.layer2_orchestrator import (
    Layer2OptimizationOrchestrator
)

__all__ = [
    "PhysicsInformedEvolveGCN",
    "LineGraphExtractor",
    "EvolveGCNHLayer",
    "DifferentiableSinkhornAllocator",
    "get_primary_and_split_shelters",
    "CCMLeidenPartitioner",
    "run_standard_louvain",
    "run_unconstrained_leiden",
    "CausalShockwaveReconfigurator",
    "Layer2OptimizationOrchestrator"
]

