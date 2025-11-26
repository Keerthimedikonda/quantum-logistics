"""QUBO formulation module for TSP encoding.

This module converts Traveling Salesman Problem instances into
Quadratic Unconstrained Binary Optimization (QUBO) format suitable
for quantum optimization algorithms like QAOA.
"""

import numpy as np
from typing import Tuple, Optional
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def build_tsp_qubo(
    dist: np.ndarray,
    penalty_A: float = 500.0,
    penalty_B: float = 500.0
) -> np.ndarray:
    """Construct QUBO matrix for TSP with n cities.
    
    The TSP is encoded using binary decision variables x_{i,p} where:
    - x_{i,p} = 1 if city i is visited at position p in the route
    - x_{i,p} = 0 otherwise
    
    The QUBO formulation includes:
    1. Objective: Minimize total travel distance
    2. Constraint A: Each position p has exactly one city (sum_i x_{i,p} = 1)
    3. Constraint B: Each city i appears exactly once (sum_p x_{i,p} = 1)
    
    Args:
        dist: Distance/cost matrix (n x n) where dist[i][j] is cost from city i to j
        penalty_A: Weight for constraint A (each position has one city)
        penalty_B: Weight for constraint B (each city appears once)
    
    Returns:
        QUBO matrix Q of size (n² x n²) where n is the number of cities
        The QUBO objective is: minimize x^T Q x for binary vector x
    
    Raises:
        ValueError: If distance matrix is not square or penalties are non-positive
    
    Example:
        >>> dist = np.array([[0, 10, 15], [10, 0, 20], [15, 20, 0]])
        >>> Q = build_tsp_qubo(dist, penalty_A=500, penalty_B=500)
        >>> print(Q.shape)
        (9, 9)
    """
    # Validate inputs
    if dist.shape[0] != dist.shape[1]:
        raise ValueError(f"Distance matrix must be square, got shape {dist.shape}")
    
    if penalty_A <= 0 or penalty_B <= 0:
        raise ValueError(f"Penalties must be positive, got A={penalty_A}, B={penalty_B}")
    
    n = dist.shape[0]
    n_vars = n * n  # Total number of binary variables
    
    # Initialize QUBO matrix
    Q = np.zeros((n_vars, n_vars), dtype=float)
    
    def idx(i: int, p: int) -> int:
        """Convert (city, position) to flat variable index."""
        return i * n + p
    
    # 1. Add objective terms (travel costs)
    # For each consecutive pair of positions (p, q)
    for p in range(n):
        q = (p + 1) % n  # Next position (wraps around)
        
        for i in range(n):
            for j in range(n):
                if i == j:
                    continue  # Skip same city
                
                # Cost of going from city i at position p to city j at position q
                # This appears in both Q[idx(i,p), idx(j,q)] and Q[idx(j,q), idx(i,p)]
                # We split the coefficient to maintain symmetry
                Q[idx(i, p), idx(j, q)] += dist[i, j] / 2.0
                Q[idx(j, q), idx(i, p)] += dist[i, j] / 2.0
    
    # 2. Add constraint A: Each position p has exactly one city
    # Penalty term: A * (sum_i x_{i,p} - 1)^2
    # Expanded: A * (sum_i x_{i,p}^2 + sum_{i<j} 2*x_{i,p}*x_{j,p} - 2*sum_i x_{i,p} + 1)
    # Since x_{i,p}^2 = x_{i,p} for binary variables:
    # = A * (sum_i x_{i,p} + sum_{i<j} 2*x_{i,p}*x_{j,p} - 2*sum_i x_{i,p} + 1)
    # = A * (sum_{i<j} 2*x_{i,p}*x_{j,p} - sum_i x_{i,p} + 1)
    
    for p in range(n):
        # Linear terms: -A for each x_{i,p}
        for i in range(n):
            Q[idx(i, p), idx(i, p)] += penalty_A * (1 - 2)  # = -A
        
        # Quadratic terms: 2A for each pair x_{i,p} * x_{j,p}
        for i in range(n):
            for j in range(i + 1, n):
                Q[idx(i, p), idx(j, p)] += 2 * penalty_A
    
    # 3. Add constraint B: Each city i appears exactly once
    # Penalty term: B * (sum_p x_{i,p} - 1)^2
    # Similar expansion as constraint A
    
    for i in range(n):
        # Linear terms: -B for each x_{i,p}
        for p in range(n):
            Q[idx(i, p), idx(i, p)] += penalty_B * (1 - 2)  # = -B
        
        # Quadratic terms: 2B for each pair x_{i,p} * x_{i,q}
        for p in range(n):
            for q in range(p + 1, n):
                Q[idx(i, p), idx(i, q)] += 2 * penalty_B
    
    # 4. Symmetrize the matrix (required for QUBO)
    Q = (Q + Q.T) / 2
    
    logger.info(f"Built QUBO matrix for {n} cities with shape {Q.shape}")
    logger.info(f"Penalty weights: A={penalty_A}, B={penalty_B}")
    
    return Q


def validate_qubo(Q: np.ndarray, tolerance: float = 1e-10) -> bool:
    """Check if QUBO matrix is valid (symmetric and finite).
    
    Args:
        Q: QUBO matrix to validate
        tolerance: Tolerance for symmetry check
    
    Returns:
        True if matrix is valid, False otherwise
    
    Example:
        >>> Q = build_tsp_qubo(dist_matrix)
        >>> assert validate_qubo(Q)
    """
    # Check if matrix is square
    if Q.shape[0] != Q.shape[1]:
        logger.error(f"QUBO matrix is not square: {Q.shape}")
        return False
    
    # Check if matrix is symmetric
    if not np.allclose(Q, Q.T, atol=tolerance):
        logger.error("QUBO matrix is not symmetric")
        max_diff = np.abs(Q - Q.T).max()
        logger.error(f"Maximum asymmetry: {max_diff}")
        return False
    
    # Check if all values are finite
    if not np.all(np.isfinite(Q)):
        logger.error("QUBO matrix contains non-finite values")
        return False
    
    logger.info("QUBO matrix validation passed")
    return True


def decode_solution(
    solution: np.ndarray,
    n_cities: int
) -> Tuple[np.ndarray, bool]:
    """Decode binary solution vector into route representation.
    
    Args:
        solution: Binary vector of length n² representing x_{i,p} values
        n_cities: Number of cities in the problem
    
    Returns:
        Tuple of (route, is_valid)
        - route: Array of city indices in visit order
        - is_valid: Whether the solution satisfies TSP constraints
    
    Example:
        >>> solution = np.array([1,0,0, 0,1,0, 0,0,1])  # 3 cities
        >>> route, valid = decode_solution(solution, 3)
        >>> print(route)
        [0, 1, 2]
    """
    n = n_cities
    
    # Reshape solution into n x n matrix
    x = solution.reshape(n, n)
    
    # Extract route: for each position p, find which city i has x_{i,p} = 1
    route = []
    is_valid = True
    
    for p in range(n):
        cities_at_position = np.where(x[:, p] == 1)[0]
        
        if len(cities_at_position) == 0:
            logger.warning(f"No city assigned to position {p}")
            is_valid = False
            route.append(-1)  # Placeholder
        elif len(cities_at_position) > 1:
            logger.warning(f"Multiple cities assigned to position {p}: {cities_at_position}")
            is_valid = False
            route.append(cities_at_position[0])  # Take first
        else:
            route.append(cities_at_position[0])
    
    # Check if each city appears exactly once
    if len(set(route)) != n or -1 in route:
        is_valid = False
    
    return np.array(route), is_valid


def calculate_qubo_cost(solution: np.ndarray, Q: np.ndarray) -> float:
    """Calculate the QUBO objective value for a given solution.
    
    Args:
        solution: Binary solution vector
        Q: QUBO matrix
    
    Returns:
        Objective value: x^T Q x
    
    Example:
        >>> cost = calculate_qubo_cost(solution, Q)
    """
    return float(solution @ Q @ solution)


def save_qubo(Q: np.ndarray, path: str) -> None:
    """Save QUBO matrix to file.
    
    Args:
        Q: QUBO matrix to save
        path: Output file path (.npy or .csv)
    
    Example:
        >>> save_qubo(Q, "data/qubo_matrix.npy")
    """
    if path.endswith('.npy'):
        np.save(path, Q)
    elif path.endswith('.csv'):
        np.savetxt(path, Q, delimiter=',')
    else:
        raise ValueError(f"Unsupported file format: {path}")
    
    logger.info(f"Saved QUBO matrix to {path}")


def load_qubo(path: str) -> np.ndarray:
    """Load QUBO matrix from file.
    
    Args:
        path: Input file path (.npy or .csv)
    
    Returns:
        QUBO matrix
    
    Example:
        >>> Q = load_qubo("data/qubo_matrix.npy")
    """
    if path.endswith('.npy'):
        Q = np.load(path)
    elif path.endswith('.csv'):
        Q = np.loadtxt(path, delimiter=',')
    else:
        raise ValueError(f"Unsupported file format: {path}")
    
    logger.info(f"Loaded QUBO matrix from {path} with shape {Q.shape}")
    return Q


if __name__ == "__main__":
    """Run QUBO builder as standalone script."""
    import sys
    from pathlib import Path
    
    # Try to load preprocessed instance
    instance_path = "data/instance_small.csv"
    
    if not Path(instance_path).exists():
        print(f"Error: Instance file not found: {instance_path}")
        print("Please run preprocessing first: python src/preprocessing/preprocess.py")
        sys.exit(1)
    
    # Load cost matrix
    import pandas as pd
    df = pd.read_csv(instance_path, index_col=0)
    dist_matrix = df.values
    n = dist_matrix.shape[0]
    
    print("=" * 60)
    print("QUBO Builder for TSP")
    print("=" * 60)
    print(f"Loaded cost matrix: {n} cities")
    print(f"Matrix shape: {dist_matrix.shape}")
    
    # Build QUBO
    penalty_A = 500.0
    penalty_B = 500.0
    
    print(f"\nBuilding QUBO with penalties A={penalty_A}, B={penalty_B}...")
    Q = build_tsp_qubo(dist_matrix, penalty_A, penalty_B)
    
    print(f"✓ QUBO matrix built: {Q.shape}")
    
    # Validate
    print("\nValidating QUBO matrix...")
    is_valid = validate_qubo(Q)
    
    if is_valid:
        print("✓ QUBO matrix is valid (symmetric and finite)")
    else:
        print("✗ QUBO matrix validation failed")
        sys.exit(1)
    
    # Save QUBO
    output_path = "data/qubo_matrix.npy"
    save_qubo(Q, output_path)
    print(f"\n✓ QUBO matrix saved to: {output_path}")
    
    # Statistics
    print(f"\nQUBO Statistics:")
    print(f"  - Matrix size: {Q.shape[0]} x {Q.shape[1]}")
    print(f"  - Number of variables: {Q.shape[0]}")
    print(f"  - Min coefficient: {Q.min():.2f}")
    print(f"  - Max coefficient: {Q.max():.2f}")
    print(f"  - Non-zero elements: {np.count_nonzero(Q)}")
    print(f"  - Sparsity: {100 * (1 - np.count_nonzero(Q) / Q.size):.1f}%")
