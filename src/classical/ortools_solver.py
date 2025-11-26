"""Classical optimization solver using OR-Tools.

This module provides TSP solving using Google's OR-Tools routing library,
serving as a classical baseline for comparison with quantum approaches.
"""

import numpy as np
from typing import Dict, List, Any, Optional
import time
import logging

try:
    from ortools.constraint_solver import routing_enums_pb2, pywrapcp
except ImportError:
    raise ImportError(
        "OR-Tools not installed. Install with: pip install ortools"
    )

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def solve_tsp(
    dist_matrix: np.ndarray,
    time_limit_seconds: int = 30,
    depot: int = 0
) -> Dict[str, Any]:
    """Solve TSP using OR-Tools routing library.
    
    Uses the PATH_CHEAPEST_ARC first solution strategy followed by
    local search optimization.
    
    Args:
        dist_matrix: Distance/cost matrix (n x n) where element (i,j) is
                    the cost of traveling from location i to location j
        time_limit_seconds: Maximum time allowed for solving (default: 30s)
        depot: Starting location index (default: 0)
    
    Returns:
        Dictionary containing:
        - 'route': List of location indices in visit order
        - 'cost': Total cost of the route
        - 'solve_time': Time taken to solve (seconds)
        - 'status': Solution status ('OPTIMAL', 'FEASIBLE', 'INFEASIBLE', etc.)
        - 'num_nodes': Number of nodes in the problem
    
    Raises:
        ValueError: If distance matrix is invalid
    
    Example:
        >>> dist = np.array([[0, 10, 15], [10, 0, 20], [15, 20, 0]])
        >>> result = solve_tsp(dist)
        >>> print(f"Route: {result['route']}, Cost: {result['cost']}")
    """
    # Validate input
    if dist_matrix.shape[0] != dist_matrix.shape[1]:
        raise ValueError(f"Distance matrix must be square, got {dist_matrix.shape}")
    
    if dist_matrix.shape[0] == 0:
        raise ValueError("Distance matrix cannot be empty")
    
    if depot < 0 or depot >= dist_matrix.shape[0]:
        raise ValueError(f"Depot {depot} out of range [0, {dist_matrix.shape[0]})")
    
    n = dist_matrix.shape[0]
    
    logger.info(f"Solving TSP with {n} nodes using OR-Tools")
    
    start_time = time.time()
    
    # Create routing index manager
    # Parameters: number of nodes, number of vehicles, depot location
    manager = pywrapcp.RoutingIndexManager(n, 1, depot)
    
    # Create routing model
    routing = pywrapcp.RoutingModel(manager)
    
    # Create distance callback
    def distance_callback(from_index: int, to_index: int) -> int:
        """Return distance between two nodes."""
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        return int(dist_matrix[from_node, to_node])
    
    transit_callback_index = routing.RegisterTransitCallback(distance_callback)
    
    # Set cost of travel
    routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)
    
    # Set search parameters
    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    search_parameters.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )
    search_parameters.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    search_parameters.time_limit.seconds = time_limit_seconds
    
    # Solve
    logger.info("Starting OR-Tools solver...")
    solution = routing.SolveWithParameters(search_parameters)
    
    solve_time = time.time() - start_time
    
    # Extract solution
    if solution:
        # Get route
        route = []
        index = routing.Start(0)
        
        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            route.append(node)
            index = solution.Value(routing.NextVar(index))
        
        # Calculate total cost
        cost = solution.ObjectiveValue()
        
        # Determine status
        status_code = routing.status()
        if status_code == 1:  # ROUTING_SUCCESS
            status = 'OPTIMAL'
        else:
            status = 'FEASIBLE'
        
        logger.info(f"Solution found: cost={cost:.2f}, time={solve_time:.2f}s, status={status}")
        
        return {
            'route': route,
            'cost': float(cost),
            'solve_time': solve_time,
            'status': status,
            'num_nodes': n
        }
    else:
        # No solution found
        status_code = routing.status()
        status_map = {
            0: 'NOT_SOLVED',
            1: 'SUCCESS', 
            2: 'FAIL',
            3: 'TIMEOUT',
            4: 'INVALID'
        }
        status = status_map.get(status_code, 'UNKNOWN')
        
        logger.warning(f"No solution found. Status: {status}")
        
        return {
            'route': [],
            'cost': float('inf'),
            'solve_time': solve_time,
            'status': status,
            'num_nodes': n
        }


def calculate_route_cost(route: List[int], dist_matrix: np.ndarray) -> float:
    """Compute total cost of a given route.
    
    Args:
        route: List of location indices in visit order
        dist_matrix: Distance/cost matrix
    
    Returns:
        Total cost of traveling the route (including return to start)
    
    Example:
        >>> route = [0, 2, 1]
        >>> dist = np.array([[0, 10, 15], [10, 0, 20], [15, 20, 0]])
        >>> cost = calculate_route_cost(route, dist)
    """
    if len(route) == 0:
        return 0.0
    
    total_cost = 0.0
    
    # Sum costs for each consecutive pair
    for i in range(len(route)):
        from_node = route[i]
        to_node = route[(i + 1) % len(route)]  # Wrap around to start
        total_cost += dist_matrix[from_node, to_node]
    
    return total_cost


def validate_route(route: List[int], n_nodes: int) -> bool:
    """Check if a route is valid for TSP.
    
    A valid route must:
    - Visit each node exactly once
    - Contain all nodes from 0 to n_nodes-1
    
    Args:
        route: List of node indices
        n_nodes: Total number of nodes in the problem
    
    Returns:
        True if route is valid, False otherwise
    
    Example:
        >>> validate_route([0, 2, 1], 3)
        True
        >>> validate_route([0, 1, 1], 3)
        False
    """
    if len(route) != n_nodes:
        return False
    
    if set(route) != set(range(n_nodes)):
        return False
    
    return True


def solve_multiple_starts(
    dist_matrix: np.ndarray,
    time_limit_per_start: int = 10
) -> Dict[str, Any]:
    """Solve TSP from multiple starting points and return best solution.
    
    This can sometimes find better solutions by trying different depots.
    
    Args:
        dist_matrix: Distance/cost matrix
        time_limit_per_start: Time limit for each starting point
    
    Returns:
        Best solution found across all starting points
    
    Example:
        >>> result = solve_multiple_starts(dist_matrix, time_limit_per_start=5)
    """
    n = dist_matrix.shape[0]
    best_solution = None
    best_cost = float('inf')
    
    logger.info(f"Trying {n} different starting points...")
    
    for depot in range(n):
        result = solve_tsp(dist_matrix, time_limit_seconds=time_limit_per_start, depot=depot)
        
        if result['cost'] < best_cost:
            best_cost = result['cost']
            best_solution = result
            logger.info(f"New best solution from depot {depot}: cost={best_cost:.2f}")
    
    return best_solution


if __name__ == "__main__":
    """Run classical solver as standalone script."""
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
    location_names = df.index.tolist()
    n = dist_matrix.shape[0]
    
    print("=" * 60)
    print("Classical TSP Solver (OR-Tools)")
    print("=" * 60)
    print(f"Loaded cost matrix: {n} locations")
    print(f"Locations: {', '.join(location_names)}")
    
    # Solve TSP
    print("\nSolving TSP...")
    result = solve_tsp(dist_matrix, time_limit_seconds=30)
    
    if result['status'] in ['OPTIMAL', 'FEASIBLE']:
        print(f"\n✓ Solution found!")
        print(f"  Status: {result['status']}")
        print(f"  Total cost: {result['cost']:.2f}")
        print(f"  Solve time: {result['solve_time']:.2f}s")
        
        # Print route with location names
        route_names = [location_names[i] for i in result['route']]
        print(f"\n  Route:")
        for i, name in enumerate(route_names):
            print(f"    {i+1}. {name}")
        print(f"    {len(route_names)+1}. {route_names[0]} (return to start)")
        
        # Verify cost calculation
        calculated_cost = calculate_route_cost(result['route'], dist_matrix)
        print(f"\n  Verification:")
        print(f"    Reported cost: {result['cost']:.2f}")
        print(f"    Calculated cost: {calculated_cost:.2f}")
        print(f"    Match: {np.isclose(result['cost'], calculated_cost)}")
        
        # Validate route
        is_valid = validate_route(result['route'], n)
        print(f"    Route valid: {is_valid}")
        
    else:
        print(f"\n✗ No solution found")
        print(f"  Status: {result['status']}")
        print(f"  Time: {result['solve_time']:.2f}s")
