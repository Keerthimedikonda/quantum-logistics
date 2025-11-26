"""Unit tests for QUBO builder module."""

import pytest
import numpy as np
from pathlib import Path
import tempfile

from src.qubo.qubo_builder import (
    build_tsp_qubo,
    validate_qubo,
    decode_solution,
    calculate_qubo_cost,
    save_qubo,
    load_qubo
)


class TestBuildTSPQubo:
    """Tests for build_tsp_qubo function."""
    
    def test_n2_smallest_tsp(self):
        """Test QUBO construction for n=2 (smallest TSP)."""
        dist = np.array([
            [0, 10],
            [15, 0]
        ], dtype=float)
        
        Q = build_tsp_qubo(dist, penalty_A=100, penalty_B=100)
        
        # Should have 4 variables (2 cities x 2 positions)
        assert Q.shape == (4, 4)
        
        # Should be symmetric
        assert np.allclose(Q, Q.T)
    
    def test_n3_tsp(self):
        """Test QUBO construction for n=3."""
        dist = np.array([
            [0, 10, 15],
            [10, 0, 20],
            [15, 20, 0]
        ], dtype=float)
        
        Q = build_tsp_qubo(dist, penalty_A=500, penalty_B=500)
        
        # Should have 9 variables (3 cities x 3 positions)
        assert Q.shape == (9, 9)
        
        # Should be symmetric
        assert np.allclose(Q, Q.T)
    
    def test_non_square_matrix_error(self):
        """Test error handling for non-square distance matrix."""
        dist = np.array([[0, 10], [15, 20], [25, 30]])
        
        with pytest.raises(ValueError, match="must be square"):
            build_tsp_qubo(dist)
    
    def test_negative_penalty_error(self):
        """Test error handling for negative penalties."""
        dist = np.array([[0, 10], [15, 0]])
        
        with pytest.raises(ValueError, match="must be positive"):
            build_tsp_qubo(dist, penalty_A=-100, penalty_B=100)
        
        with pytest.raises(ValueError, match="must be positive"):
            build_tsp_qubo(dist, penalty_A=100, penalty_B=-100)
    
    def test_zero_penalty_error(self):
        """Test error handling for zero penalties."""
        dist = np.array([[0, 10], [15, 0]])
        
        with pytest.raises(ValueError, match="must be positive"):
            build_tsp_qubo(dist, penalty_A=0, penalty_B=100)
    
    def test_penalty_weights_affect_matrix(self):
        """Test that different penalty weights produce different matrices."""
        dist = np.array([[0, 10], [15, 0]])
        
        Q1 = build_tsp_qubo(dist, penalty_A=100, penalty_B=100)
        Q2 = build_tsp_qubo(dist, penalty_A=500, penalty_B=500)
        
        # Matrices should be different
        assert not np.allclose(Q1, Q2)
    
    def test_symmetric_distance_matrix(self):
        """Test QUBO with symmetric distance matrix."""
        dist = np.array([
            [0, 10, 15],
            [10, 0, 20],
            [15, 20, 0]
        ])
        
        Q = build_tsp_qubo(dist)
        
        # QUBO should still be symmetric
        assert np.allclose(Q, Q.T)
    
    def test_asymmetric_distance_matrix(self):
        """Test QUBO with asymmetric distance matrix."""
        dist = np.array([
            [0, 10, 15],
            [20, 0, 25],
            [30, 35, 0]
        ])
        
        Q = build_tsp_qubo(dist)
        
        # QUBO should be symmetric even with asymmetric distances
        assert np.allclose(Q, Q.T)


class TestValidateQubo:
    """Tests for validate_qubo function."""
    
    def test_valid_qubo(self):
        """Test validation of a valid QUBO matrix."""
        dist = np.array([[0, 10], [15, 0]])
        Q = build_tsp_qubo(dist)
        
        assert validate_qubo(Q) is True
    
    def test_non_square_matrix(self):
        """Test validation fails for non-square matrix."""
        Q = np.array([[1, 2, 3], [4, 5, 6]])
        
        assert validate_qubo(Q) is False
    
    def test_asymmetric_matrix(self):
        """Test validation fails for asymmetric matrix."""
        Q = np.array([
            [1, 2, 3],
            [4, 5, 6],
            [7, 8, 9]
        ])
        
        assert validate_qubo(Q) is False
    
    def test_matrix_with_inf(self):
        """Test validation fails for matrix with infinite values."""
        Q = np.array([
            [1, 2],
            [2, np.inf]
        ])
        
        assert validate_qubo(Q) is False
    
    def test_matrix_with_nan(self):
        """Test validation fails for matrix with NaN values."""
        Q = np.array([
            [1, 2],
            [2, np.nan]
        ])
        
        assert validate_qubo(Q) is False


class TestDecodeSolution:
    """Tests for decode_solution function."""
    
    def test_valid_solution_n2(self):
        """Test decoding a valid solution for n=2."""
        # Solution: city 0 at position 0, city 1 at position 1
        solution = np.array([1, 0, 0, 1])
        
        route, is_valid = decode_solution(solution, n_cities=2)
        
        assert is_valid is True
        assert len(route) == 2
        assert set(route) == {0, 1}
    
    def test_valid_solution_n3(self):
        """Test decoding a valid solution for n=3."""
        # Solution: city 0 at pos 0, city 1 at pos 1, city 2 at pos 2
        solution = np.array([
            1, 0, 0,
            0, 1, 0,
            0, 0, 1
        ])
        
        route, is_valid = decode_solution(solution, n_cities=3)
        
        assert is_valid is True
        assert len(route) == 3
        assert list(route) == [0, 1, 2]
    
    def test_permuted_solution(self):
        """Test decoding a permuted solution."""
        # Solution: city 2 at pos 0, city 0 at pos 1, city 1 at pos 2
        solution = np.array([
            0, 1, 0,
            0, 0, 1,
            1, 0, 0
        ])
        
        route, is_valid = decode_solution(solution, n_cities=3)
        
        assert is_valid is True
        assert list(route) == [2, 0, 1]
    
    def test_invalid_solution_missing_city(self):
        """Test decoding invalid solution with missing city."""
        # Solution: city 0 at pos 0 and pos 1, city 1 never appears
        solution = np.array([
            1, 1, 0,
            0, 0, 0,
            0, 0, 1
        ])
        
        route, is_valid = decode_solution(solution, n_cities=3)
        
        assert is_valid is False
    
    def test_invalid_solution_no_city_at_position(self):
        """Test decoding invalid solution with empty position."""
        # Solution: no city at position 1
        solution = np.array([
            1, 0, 0,
            0, 0, 1,
            0, 0, 0
        ])
        
        route, is_valid = decode_solution(solution, n_cities=3)
        
        assert is_valid is False


class TestCalculateQuboCost:
    """Tests for calculate_qubo_cost function."""
    
    def test_cost_calculation(self):
        """Test QUBO cost calculation."""
        Q = np.array([
            [1, 2],
            [2, 3]
        ])
        solution = np.array([1, 0])
        
        # Cost = [1, 0] @ [[1, 2], [2, 3]] @ [1, 0]^T
        #      = [1, 2] @ [1, 0]^T = 1
        cost = calculate_qubo_cost(solution, Q)
        
        assert cost == 1.0
    
    def test_cost_with_all_ones(self):
        """Test cost calculation with all-ones solution."""
        Q = np.array([
            [1, 2, 3],
            [2, 4, 5],
            [3, 5, 6]
        ])
        solution = np.array([1, 1, 1])
        
        # Cost = sum of all elements in Q
        expected_cost = Q.sum()
        cost = calculate_qubo_cost(solution, Q)
        
        assert np.isclose(cost, expected_cost)


class TestSaveLoadQubo:
    """Tests for save_qubo and load_qubo functions."""
    
    def test_save_load_npy(self):
        """Test saving and loading QUBO as .npy file."""
        Q = np.array([
            [1, 2, 3],
            [2, 4, 5],
            [3, 5, 6]
        ])
        
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "test_qubo.npy"
            
            save_qubo(Q, str(path))
            loaded_Q = load_qubo(str(path))
            
            np.testing.assert_array_almost_equal(loaded_Q, Q)
    
    def test_save_load_csv(self):
        """Test saving and loading QUBO as .csv file."""
        Q = np.array([
            [1, 2],
            [2, 3]
        ])
        
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "test_qubo.csv"
            
            save_qubo(Q, str(path))
            loaded_Q = load_qubo(str(path))
            
            np.testing.assert_array_almost_equal(loaded_Q, Q)
    
    def test_unsupported_format_save(self):
        """Test error for unsupported file format in save."""
        Q = np.array([[1, 2], [2, 3]])
        
        with pytest.raises(ValueError, match="Unsupported file format"):
            save_qubo(Q, "test.txt")
    
    def test_unsupported_format_load(self):
        """Test error for unsupported file format in load."""
        with pytest.raises(ValueError, match="Unsupported file format"):
            load_qubo("test.txt")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
