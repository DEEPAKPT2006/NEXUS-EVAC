"""
NEXUS-EVAC Simulation Assumptions & Mathematical Hyperparameters
Explicitly encodes cyber-physical, behavioral, kinematics, and multiplex coupling parameters.
"""

from typing import Tuple
from pydantic import BaseModel, Field


class SimulationAssumptions(BaseModel):
    """
    Strongly-typed configuration encoding all physical, behavioral,
    hazard-coupled, and multiplex community graph assumptions.
    """

    # --- Community Compliance & Agent Behavioral Dynamics ---
    # 90% follow community directives; 10% act as rogue selfish agents departing at t=0 on greedy shortest paths
    compliance_rate: float = Field(
        default=0.90,
        ge=0.0,
        le=1.0,
        description="Fraction of evacuee population complying with orchestrated departure directives."
    )
    communication_latency_bounds_sec: Tuple[float, float] = Field(
        default=(2.0, 8.0),
        description="Bounds [t_min, t_max] in seconds for cellular/mesh emergency broadcast propagation."
    )

    # --- Symbiotic Ride-Sharing & Boarding Kinematics ---
    symbiotic_boarding_dwell_mean_sec: float = Field(
        default=180.0,
        gt=0.0,
        description="Mean dwell time (seconds) for loading high-priority vulnerable evacuees into host vehicles."
    )
    symbiotic_boarding_dwell_std_sec: float = Field(
        default=45.0,
        ge=0.0,
        description="Standard deviation of boarding dwell time (seconds)."
    )
    symbiotic_pickup_radius_m: float = Field(
        default=250.0,
        gt=0.0,
        description="Maximum pedestrian walking radius for vulnerable evacuee rendez-vous with host vehicles."
    )
    avg_spare_seats_per_vehicle: float = Field(
        default=2.2,
        ge=0.0,
        description="Expected surplus seat capacity per private evacuating passenger vehicle (kappa_spare)."
    )

    # --- Pedestrian & Micro-Mobility Kinematics (Hoogendoorn & Bovy) ---
    walking_speed_able_mps: Tuple[float, float] = Field(
        default=(1.34, 0.21),
        description="Mean and std dev of pedestrian walking speed (m/s) for able-bodied evacuees."
    )
    walking_speed_vulnerable_mps: float = Field(
        default=0.75,
        gt=0.0,
        description="Walking speed (m/s) for mobility-impaired or elderly evacuees."
    )

    # --- Bureau of Public Roads (BPR) Congestion Function ---
    bpr_alpha: float = Field(
        default=0.15,
        ge=0.0,
        description="BPR function alpha_0 coefficient for travel time degradation under congestion."
    )
    bpr_beta: float = Field(
        default=4.0,
        ge=1.0,
        description="BPR function beta_0 exponent."
    )

    # --- Hazard Propagation & Edge Degradation Constants ---
    hazard_crit_threshold: float = Field(
        default=0.85,
        ge=0.0,
        le=1.0,
        description="Critical hazard intensity (h_crit) above which road edges suffer total physical blockage."
    )
    hazard_gamma: float = Field(
        default=2.5,
        ge=1.0,
        description="Nonlinear exponent gamma governing capacity degradation as hazard intensity rises."
    )
    hazard_beta: float = Field(
        default=2.0,
        ge=1.0,
        description="Nonlinear exponent beta governing free-flow speed reduction under hazard exposure."
    )
    hazard_sensor_noise_std: float = Field(
        default=0.05,
        ge=0.0,
        description="Standard deviation of zero-mean Gaussian sensor observation noise."
    )

    # --- Contraflow Operation Boost ---
    contraflow_capacity_multiplier: float = Field(
        default=0.65,
        ge=0.0,
        description="Incremental capacity gain factor (+65%) when reversible contraflow lanes are activated."
    )

    # --- 4-Layer Multiplex Community Graph (G_C(t)) Weights & Radii ---
    # (theta_1: Hazard, theta_2: Mobility, theta_3: Route overlap)
    multiplex_weights: Tuple[float, float, float] = Field(
        default=(0.35, 0.30, 0.35),
        description="Weights (theta_1, theta_2, theta_3) balancing hazard, mobility, and route overlap affinities."
    )
    spatial_sigma_m: float = Field(
        default=250.0,
        gt=0.0,
        description="Characteristic spatial Gaussian kernel bandwidth (sigma_d) in meters."
    )
    spatial_max_radius_m: float = Field(
        default=600.0,
        gt=0.0,
        description="Maximum distance cut-off (r_max) for Layer 1 spatial adjacency."
    )
    hazard_sigma_sec: float = Field(
        default=900.0,
        gt=0.0,
        description="Time-to-impact temporal proximity bandwidth (sigma_h) in seconds."
    )

    # --- Psychological Stress & Panic Dynamics (Helbing et al.) ---
    panic_hazard_weight: float = Field(
        default=0.6,
        ge=0.0,
        le=1.0,
        description="Relative weight of direct hazard intensity in cumulative psychological stress."
    )
    panic_wait_time_scale_sec: float = Field(
        default=1800.0,
        gt=0.0,
        description="Characteristic waiting duration (seconds) causing severe psychological panic escalation."
    )

    class Config:
        arbitrary_types_allowed = True
        validate_assignment = True


# Global default instance
DEFAULT_ASSUMPTIONS = SimulationAssumptions()

