"""Unit tests for classical solver module."""

import pytest
import numpy as np
import time

from src.classical.ortools_solver import (
    solve_tsp,
    calculate_route_cost,
    validate_route,
    solve_multiple_starts
)


class TestSolveTSP:
    """Tests for solve_tsp function."""
    
    def test_small_instance_n3(self):
        """Test solving a small 3-city TSP instance."""
        dist = np.array([
            [0, 10, 15],
            [10, 0, 20],
            [15, 20, 0]
        ], dtype=float)
        
        result = solve_tsp(dist, time_limit_seconds=10)
        
        assert result['status'] in ['OPTIMAL', 'FEASIBLE']
        assert len(result['route']) == 3
        assert result['cost'] > 0
        assert result['solve_time'] >= 0
        assert result['num_nodes'] == 3
    
    def test_small_instance_n4(self):
        """Test solving a 4-city TSP instance."""
        dist = np.array([
            [0, 10, 15, 20],
            [10, 0, 35, 25],
            [15, 35, 0, 30],
            [20, 25, 30, 0]
        ], dtype=float)
        
        result = solve_tsp(dist, time_limit_seconds=10)
        
        assert result['status'] in ['OPTIMAL', 'FEASIBLE']
        assert len(result['route']) == 4
        assert set(result['route']) == {0, 1, 2, 3}
    
    def test_non_square_matrix_error(self):
        """Test error handling for non-square matrix."""
        dist = np.array([[0, 10], [15, 20], [25, 30]])
        
        with pytest.raises(ValueError, match="must be square"):
            solve_tsp(dist)
    
    def test_empty_matrix_error(self):
        """Test error handling for empty matrix."""
        dist = np.array([]).reshape(0, 0)
        
        with pytest.raises(ValueError, match="cannot be empty"):
            solve_tsp(dist)
    
    def test_invalid_depot_error(self):
        """Test error handling for invalid depot."""
        dist = np.array([[0, 10], [15, 0]])
        
        with pytest.raises(ValueError, match="out of range"):
            solve_tsp(dist, depot=5)
    
    def test_different_depot(self):
        """Test solving with different starting depot."""
        dist = np.array([
            [0, 10, 15],
            [10, 0, 20],
            [15, 20, 0]
        ])
        
        result1 = solve_tsp(dist, depot=0)
        result2 = solve_tsp(dist, depot=1)
        
        # Both should find solutions
        assert result1['status'] in ['OPTIMAL', 'FEASIBLE']
        assert result2['status'] in ['OPTIMAL', 'FEASIBLE']
        
        # Routes should start from different depots
        assert result1['route'][0] == 0
        assert result2['route'][0] == 1
    
    def test_timeout_handling(self):
        """Test that solver respects time limit."""
        # Create a larger instance
        n = 15
        dist = np.random.rand(n, n) * 100
        np.fill_diagonal(dist, 0)
        
        start_time = time.time()
        result = solve_tsp(dist, time_limit_seconds=2)
        elapsed = time.time() - start_time
        
        # Should complete within reasonable time of limit
        assert elapsed < 5  # Allow some overhead
    
    def test_symmetric_instance(self):
        """Test with symmetric distance matrix."""
        dist = np.array([
            [0, 10, 15],
            [10, 0, 20],
            [15, 20, 0]
        ])
        
        result = solve_tsp(dist)
        
        assert result['status'] in ['OPTIMAL', 'FEASIBLE']
        assert len(result['route']) == 3
    
    def test_asymmetric_instance(self):
        """Test with asymmetric distance matrix."""
        dist = np.array([
            [0, 10, 15],
            [20, 0, 25],
            [30, 35, 0]
        ])
        
        result = solve_tsp(dist)
        
        assert result['status'] in ['OPTIMAL', 'FEASIBLE']
        assert len(result['route']) == 3


class TestCalculateRouteCost:
    """Tests for calculate_route_cost function."""
    
    def test_simple_route(self):
        """Test cost calculation for simple route."""
        dist = np.array([
            [0, 10, 15],
            [10, 0, 20],
            [15, 20, 0]
        ])
        route = [0, 1, 2]
        
        # Cost: 0->1 (10) + 1->2 (20) + 2->0 (15) = 45
        cost = calculate_route_cost(route, dist)
        
        assert cost == 45.0
    
    def test_different_route_order(self):
        """Test cost calculation with different route order."""
        dist = np.array([
            [0, 10, 15],
            [10, 0, 20],
            [15, 20, 0]
        ])
        route = [0, 2, 1]
        
        # Cost: 0->2 (15) + 2->1 (20) + 1->0 (10) = 45
        cost = calculate_route_cost(route, dist)
        
        assert cost == 45.0
    
    def test_empty_route(self):
        """Test cost calculation for empty route."""
        dist = np.array([[0, 10], [15, 0]])
        route = []
        
        cost = calculate_route_cost(route, dist)
        
        assert cost == 0.0
    
    def test_single_node_route(self):
        """Test cost calculation for single node."""
        dist = np.array([[0, 10], [15, 0]])
        route = [0]
        
        # Cost: 0->0 (wraps around to itself) = 0
        cost = calculate_route_cost(route, dist)
        
        assert cost == 0.0
    
    def test_asymmetric_costs(self):
        """Test cost calculation with asymmetric distances."""
        dist = np.array([
            [0, 10, 15],
            [20, 0, 25],
            [30, 35, 0]
        ])
        route = [0, 1, 2]
        
        # Cost: 0->1 (10) + 1->2 (25) + 2->0 (30) = 65
        cost = calculate_route_cost(route, dist)
        
        assert cost == 65.0


class TestValidateRoute:
    """Tests for validate_route function."""
    
    def test_valid_route_n3(self):
        """Test validation of valid 3-city route."""
        route = [0, 1, 2]
        assert validate_route(route, 3) is True
    
    def test_valid_route_permuted(self):
        """Test validation of permuted valid route."""
        route = [2, 0, 1]
        assert validate_route(route, 3) is True
    
    def test_invalid_route_missing_city(self):
        """Test validation fails for route with missing city."""
        route = [0, 1]  # Missing city 2
        assert validate_route(route, 3) is False
    
    def test_invalid_route_duplicate_city(self):
        """Test validation fails for route with duplicate city."""
        route = [0, 1, 1]  # City 1 appears twice
        assert validate_route(route, 3) is False
    
    def test_invalid_route_wrong_length(self):
        """Test validation fails for route with wrong length."""
        route = [0, 1, 2, 3]  # Too many cities
        assert validate_route(route, 3) is False
    
    def test_invalid_route_out_of_range(self):
        """Test validation fails for route with invalid city index."""
        route = [0, 1, 5]  # City 5 doesn't exist
        assert validate_route(route, 3) is False
    
    def test_empty_route(self):
        """Test validation of empty route."""
        route = []
        assert validate_route(route, 0) is True
        assert validate_route(route, 3) is False
    
    def test_single_city_route(self):
        """Test validation of single city route."""
        route = [0]
        assert validate_route(route, 1) is True


class TestSolveMultipleStarts:
    """Tests for solve_multiple_starts function."""
    
    def test_multiple_starts_finds_solution(self):
        """Test that multiple starts finds a solution."""
        dist = np.array([
            [0, 10, 15],
            [10, 0, 20],
            [15, 20, 0]
        ])
        
        result = solve_multiple_starts(dist, time_limit_per_start=3)
        
        assert result is not None
        assert result['status'] in ['OPTIMAL', 'FEASIBLE']
        assert len(result['route']) == 3
    
    def test_multiple_starts_returns_best(self):
        """Test that multiple starts returns best solution found."""
        dist = np.array([
            [0, 10, 15, 20],
            [10, 0, 35, 25],
            [15, 35, 0, 30],
            [20, 25, 30, 0]
        ])
        
        result = solve_multiple_starts(dist, time_limit_per_start=2)
        
        # Should find a valid solution
        assert result['status'] in ['OPTIMAL', 'FEASIBLE']
        assert result['cost'] < float('inf')


class TestIntegration:
    """Integration tests for classical solver."""
    
    def test_solve_and_verify_cost(self):
        """Test solving and verifying the cost calculation."""
        dist = np.array([
            [0, 10, 15, 20],
            [10, 0, 35, 25],
            [15, 35, 0, 30],
            [20, 25, 30, 0]
        ])
        
        result = solve_tsp(dist, time_limit_seconds=10)
        
        if result['status'] in ['OPTIMAL', 'FEASIBLE']:
            # Verify cost
            calculated_cost = calculate_route_cost(result['route'], dist)
            assert np.isclose(result['cost'], calculated_cost, rtol=1e-5)
            
            # Verify route validity
            assert validate_route(result['route'], 4)
    
    def test_known_optimal_solution(self):
        """Test with a known optimal solution."""
        # Simple 3-city instance with obvious optimal tour
        dist = np.array([
            [0, 1, 100],
            [1, 0, 1],
            [100, 1, 0]
        ])
        
        result = solve_tsp(dist, time_limit_seconds=10)
        
        # Optimal tour should be 0->1->2->0 with cost 102
        # or 0->2->1->0 with cost 102
        assert result['status'] == 'OPTIMAL'
        assert result['cost'] == 102.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
