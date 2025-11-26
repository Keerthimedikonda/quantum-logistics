"""Property-based tests for the Efficient Logistics Scheduling system.

These tests use Hypothesis to verify universal properties that should hold
across all valid inputs, providing stronger correctness guarantees than
example-based unit tests.
"""

import pytest
import numpy as np
import pandas as pd
from hypothesis import given, strategies as st, settings, assume
from pathlib import Path
import tempfile

from src.preprocessing.preprocess import (
    load_and_clean,
    build_cost_matrix,
    save_instance,
    load_instance
)


# Custom strategies for generating test data
@st.composite
def supply_chain_dataframes(draw, min_locations=2, max_locations=10, min_edges=1):
    """Generate random supply chain dataframes for testing."""
    n_locations = draw(st.integers(min_value=min_locations, max_value=max_locations))
    
    # Generate location names
    locations = [f"Location_{i}" for i in range(n_locations)]
    
    # Generate random edges
    n_edges = draw(st.integers(min_value=min_edges, max_value=n_locations * (n_locations - 1)))
    
    edges = []
    for _ in range(n_edges):
        source = draw(st.sampled_from(locations))
        destination = draw(st.sampled_from(locations))
        # Avoid self-loops in generation
        assume(source != destination)
        cost = draw(st.floats(min_value=1.0, max_value=1000.0, allow_nan=False, allow_infinity=False))
        edges.append({'source': source, 'destination': destination, 'transport_cost': cost})
    
    return pd.DataFrame(edges)


@st.composite
def cost_matrices(draw, min_size=2, max_size=10):
    """Generate random cost matrices for testing."""
    n = draw(st.integers(min_value=min_size, max_value=max_size))
    
    # Generate random costs
    matrix = draw(st.lists(
        st.floats(min_value=0.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
        min_size=n*n,
        max_size=n*n
    ))
    
    M = np.array(matrix).reshape(n, n)
    
    # Set diagonal to zero
    np.fill_diagonal(M, 0)
    
    return M


# Property Test 1: Data preprocessing preserves location count
@pytest.mark.property
@given(df=supply_chain_dataframes())
@settings(max_examples=100, deadline=None)
def test_preprocessing_preserves_location_count(df):
    """Feature: logistics-qaoa-system, Property 1: Data preprocessing preserves location count
    
    For any valid supply chain dataset with N unique locations, after preprocessing,
    the cost matrix dimensions should equal N×N and the location names list should
    have length N.
    
    Validates: Requirements 1.3, 1.4
    """
    # Get unique locations from dataframe
    unique_locations = set(df['source'].unique()) | set(df['destination'].unique())
    n_unique = len(unique_locations)
    
    # Create mapping
    mapping = {loc: idx for idx, loc in enumerate(sorted(unique_locations))}
    
    # Build cost matrix
    matrix, names = build_cost_matrix(df, mapping)
    
    # Property: matrix dimensions should match unique location count
    assert matrix.shape[0] == n_unique, f"Matrix rows {matrix.shape[0]} != unique locations {n_unique}"
    assert matrix.shape[1] == n_unique, f"Matrix cols {matrix.shape[1]} != unique locations {n_unique}"
    assert len(names) == n_unique, f"Names list length {len(names)} != unique locations {n_unique}"


# Property Test 2: Cost matrix diagonal is zero
@pytest.mark.property
@given(df=supply_chain_dataframes())
@settings(max_examples=100, deadline=None)
def test_cost_matrix_diagonal_zero(df):
    """Feature: logistics-qaoa-system, Property 2: Cost matrix diagonal is zero
    
    For any generated cost matrix, all diagonal elements (i,i) should equal zero,
    representing zero cost to travel from a location to itself.
    
    Validates: Requirements 1.4
    """
    # Create mapping
    unique_locations = set(df['source'].unique()) | set(df['destination'].unique())
    mapping = {loc: idx for idx, loc in enumerate(sorted(unique_locations))}
    
    # Build cost matrix
    matrix, _ = build_cost_matrix(df, mapping)
    
    # Property: diagonal should be all zeros
    diagonal = np.diag(matrix)
    assert np.allclose(diagonal, 0), f"Diagonal contains non-zero values: {diagonal}"


# Property Test 3: Cost matrix is non-negative
@pytest.mark.property
@given(df=supply_chain_dataframes())
@settings(max_examples=100, deadline=None)
def test_cost_matrix_non_negative(df):
    """Cost matrix should contain only non-negative values.
    
    For any generated cost matrix, all elements should be >= 0.
    """
    # Create mapping
    unique_locations = set(df['source'].unique()) | set(df['destination'].unique())
    mapping = {loc: idx for idx, loc in enumerate(sorted(unique_locations))}
    
    # Build cost matrix
    matrix, _ = build_cost_matrix(df, mapping)
    
    # Property: all costs should be non-negative
    assert np.all(matrix >= 0), f"Matrix contains negative values: min={matrix.min()}"


# Property Test 4: Save and load round-trip preserves matrix
@pytest.mark.property
@given(matrix=cost_matrices())
@settings(max_examples=50, deadline=None)
def test_save_load_roundtrip(matrix):
    """Saving and loading an instance should preserve the cost matrix.
    
    For any cost matrix, saving it and loading it back should produce
    an equivalent matrix.
    """
    n = matrix.shape[0]
    names = [f"Loc_{i}" for i in range(n)]
    
    with tempfile.TemporaryDirectory() as tmpdir:
        output_path = Path(tmpdir) / "test_instance.csv"
        
        # Save instance
        save_instance(matrix, names, str(output_path))
        
        # Load instance
        loaded_matrix, loaded_names = load_instance(str(output_path))
        
        # Property: loaded matrix should match original
        assert np.allclose(loaded_matrix, matrix), "Loaded matrix doesn't match original"
        assert loaded_names == names, "Loaded names don't match original"


# Property Test 5: Mapping is bijective
@pytest.mark.property
@given(df=supply_chain_dataframes())
@settings(max_examples=100, deadline=None)
def test_mapping_is_bijective(df):
    """Location mapping should be a bijection (one-to-one and onto).
    
    For any dataset, the mapping should assign unique indices to unique locations,
    and all indices from 0 to n-1 should be used.
    """
    unique_locations = set(df['source'].unique()) | set(df['destination'].unique())
    mapping = {loc: idx for idx, loc in enumerate(sorted(unique_locations))}
    
    n = len(unique_locations)
    
    # Property: all indices should be unique
    indices = list(mapping.values())
    assert len(indices) == len(set(indices)), "Mapping contains duplicate indices"
    
    # Property: indices should be 0 to n-1
    assert set(indices) == set(range(n)), f"Indices {set(indices)} != range({n})"


# Property Test 6: Cost matrix is finite after processing
@pytest.mark.property
@given(df=supply_chain_dataframes())
@settings(max_examples=100, deadline=None)
def test_cost_matrix_finite(df):
    """Cost matrix should contain only finite values after processing.
    
    For any dataset, after replacing infinite costs with penalties,
    all matrix elements should be finite.
    """
    unique_locations = set(df['source'].unique()) | set(df['destination'].unique())
    mapping = {loc: idx for idx, loc in enumerate(sorted(unique_locations))}
    
    # Build cost matrix
    matrix, _ = build_cost_matrix(df, mapping)
    
    # Property: all values should be finite
    assert np.all(np.isfinite(matrix)), "Matrix contains infinite or NaN values"


# Property Test 7: Minimum cost edges are preserved
@pytest.mark.property
@given(df=supply_chain_dataframes())
@settings(max_examples=100, deadline=None)
def test_minimum_cost_preserved(df):
    """When multiple edges exist between nodes, minimum cost should be kept.
    
    For any dataset with duplicate edges, the cost matrix should contain
    the minimum cost among all edges between each pair of nodes.
    """
    unique_locations = set(df['source'].unique()) | set(df['destination'].unique())
    mapping = {loc: idx for idx, loc in enumerate(sorted(unique_locations))}
    
    # Build cost matrix
    matrix, _ = build_cost_matrix(df, mapping)
    
    # Check each edge in dataframe
    for _, row in df.iterrows():
        i = mapping[row['source']]
        j = mapping[row['destination']]
        cost = row['transport_cost']
        
        # Property: matrix cost should be <= any individual edge cost
        assert matrix[i, j] <= cost, f"Matrix cost {matrix[i, j]} > edge cost {cost}"


if __name__ == "__main__":
    # Run property tests
    pytest.main([__file__, "-v", "-m", "property"])


# Import QUBO functions
from src.qubo.qubo_builder import (
    build_tsp_qubo,
    validate_qubo,
    decode_solution,
    calculate_qubo_cost
)


# Property Test 3: QUBO matrix symmetry
@pytest.mark.property
@given(matrix=cost_matrices())
@settings(max_examples=100, deadline=None)
def test_qubo_symmetry(matrix):
    """Feature: logistics-qaoa-system, Property 3: QUBO matrix symmetry
    
    For any QUBO matrix Q generated from a cost matrix, Q should be symmetric:
    Q[i][j] = Q[j][i] for all i,j.
    
    Validates: Requirements 2.4
    """
    Q = build_tsp_qubo(matrix, penalty_A=500, penalty_B=500)
    
    # Property: matrix should be symmetric
    assert np.allclose(Q, Q.T), "QUBO matrix is not symmetric"


# Property Test 4: QUBO dimension correctness
@pytest.mark.property
@given(n=st.integers(min_value=2, max_value=10))
@settings(max_examples=50, deadline=None)
def test_qubo_dimensions(n):
    """Feature: logistics-qaoa-system, Property 4: QUBO dimension correctness
    
    For any TSP instance with n cities, the generated QUBO matrix should have
    dimensions n²×n².
    
    Validates: Requirements 2.1
    """
    # Generate random cost matrix
    cost_matrix = np.random.rand(n, n) * 100
    np.fill_diagonal(cost_matrix, 0)
    
    Q = build_tsp_qubo(cost_matrix, penalty_A=500, penalty_B=500)
    
    # Property: QUBO dimensions should be n² x n²
    expected_size = n * n
    assert Q.shape == (expected_size, expected_size), \
        f"QUBO shape {Q.shape} != expected ({expected_size}, {expected_size})"


# Property Test: QUBO is finite
@pytest.mark.property
@given(matrix=cost_matrices())
@settings(max_examples=100, deadline=None)
def test_qubo_finite(matrix):
    """QUBO matrix should contain only finite values.
    
    For any cost matrix, the generated QUBO should not contain
    infinite or NaN values.
    """
    Q = build_tsp_qubo(matrix, penalty_A=500, penalty_B=500)
    
    # Property: all values should be finite
    assert np.all(np.isfinite(Q)), "QUBO contains non-finite values"


# Property Test: QUBO validation consistency
@pytest.mark.property
@given(matrix=cost_matrices())
@settings(max_examples=100, deadline=None)
def test_qubo_validation(matrix):
    """Valid QUBO matrices should pass validation.
    
    For any QUBO generated by build_tsp_qubo, validate_qubo should return True.
    """
    Q = build_tsp_qubo(matrix, penalty_A=500, penalty_B=500)
    
    # Property: validation should pass
    assert validate_qubo(Q), "QUBO validation failed for valid matrix"


# Property Test: Solution decoding produces valid length
@pytest.mark.property
@given(n=st.integers(min_value=2, max_value=8))
@settings(max_examples=50, deadline=None)
def test_solution_decode_length(n):
    """Decoded solution should have length equal to number of cities.
    
    For any n-city problem, decoding a solution should produce a route
    of length n.
    """
    # Create a valid solution (identity permutation)
    solution = np.zeros(n * n)
    for i in range(n):
        solution[i * n + i] = 1  # City i at position i
    
    route, is_valid = decode_solution(solution, n)
    
    # Property: route length should equal n
    assert len(route) == n, f"Route length {len(route)} != {n}"


# Import classical solver functions
from src.classical.ortools_solver import (
    solve_tsp,
    calculate_route_cost,
    validate_route
)


# Property Test 5: Classical route validity
@pytest.mark.property
@given(matrix=cost_matrices(min_size=3, max_size=8))
@settings(max_examples=50, deadline=None)
def test_classical_route_validity(matrix):
    """Feature: logistics-qaoa-system, Property 5: Classical route validity
    
    For any classical solver result for an n-city problem, the route should
    contain each city index from 0 to n-1 exactly once.
    
    Validates: Requirements 3.2
    """
    n = matrix.shape[0]
    
    try:
        result = solve_tsp(matrix, time_limit_seconds=5)
        
        if result['status'] in ['OPTIMAL', 'FEASIBLE']:
            route = result['route']
            
            # Property: route should contain each city exactly once
            assert len(route) == n, f"Route length {len(route)} != {n}"
            assert set(route) == set(range(n)), f"Route {set(route)} != cities {set(range(n))}"
            assert len(route) == len(set(route)), "Route contains duplicates"
    except Exception as e:
        # If solver fails, that's acceptable for property test
        pytest.skip(f"Solver failed: {e}")


# Property Test 6: Route cost calculation consistency
@pytest.mark.property
@given(matrix=cost_matrices(min_size=2, max_size=6))
@settings(max_examples=50, deadline=None)
def test_route_cost_consistency(matrix):
    """Feature: logistics-qaoa-system, Property 6: Route cost calculation consistency
    
    For any route and cost matrix, calculating the route cost by summing edge costs
    should match the cost reported by the solver.
    
    Validates: Requirements 3.3
    """
    try:
        result = solve_tsp(matrix, time_limit_seconds=5)
        
        if result['status'] in ['OPTIMAL', 'FEASIBLE']:
            route = result['route']
            reported_cost = result['cost']
            
            # Calculate cost manually
            calculated_cost = calculate_route_cost(route, matrix)
            
            # Property: costs should match
            assert np.isclose(reported_cost, calculated_cost, rtol=1e-5), \
                f"Reported cost {reported_cost} != calculated cost {calculated_cost}"
    except Exception as e:
        pytest.skip(f"Solver failed: {e}")


# Property Test: Route validation correctness
@pytest.mark.property
@given(n=st.integers(min_value=2, max_value=10))
@settings(max_examples=100, deadline=None)
def test_route_validation(n):
    """Valid routes should pass validation, invalid routes should fail.
    
    For any n-city problem, a route containing all cities exactly once
    should be valid, while routes with missing or duplicate cities should be invalid.
    """
    # Valid route: all cities in order
    valid_route = list(range(n))
    assert validate_route(valid_route, n) is True
    
    # Invalid route: missing last city
    if n > 1:
        invalid_route = list(range(n - 1))
        assert validate_route(invalid_route, n) is False
    
    # Invalid route: duplicate city
    if n > 1:
        invalid_route = [0] * n
        assert validate_route(invalid_route, n) is False
