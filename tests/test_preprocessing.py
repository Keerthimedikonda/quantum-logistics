"""Unit tests for data preprocessing module."""

import pytest
import pandas as pd
import numpy as np
from pathlib import Path
import tempfile

from src.preprocessing.preprocess import (
    load_and_clean,
    build_cost_matrix,
    save_instance,
    load_instance,
    preprocess_pipeline
)


class TestLoadAndClean:
    """Tests for load_and_clean function."""
    
    def test_load_valid_dataset(self):
        """Test loading a valid supply chain dataset."""
        df, mapping = load_and_clean("data/supply_chain_data.csv")
        
        assert len(df) > 0, "Should load at least one record"
        assert len(mapping) > 0, "Should create location mapping"
        assert 'source' in df.columns
        assert 'destination' in df.columns
        assert 'transport_cost' in df.columns
    
    def test_file_not_found(self):
        """Test error handling when file doesn't exist."""
        with pytest.raises(FileNotFoundError):
            load_and_clean("nonexistent_file.csv")
    
    def test_missing_required_columns(self):
        """Test error when required columns are missing."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("col1,col2\n")
            f.write("val1,val2\n")
            temp_path = f.name
        
        try:
            with pytest.raises(ValueError, match="Missing required columns"):
                load_and_clean(temp_path)
        finally:
            Path(temp_path).unlink()
    
    def test_drop_na_rows(self):
        """Test that rows with missing values are dropped."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("source,destination,transport_cost\n")
            f.write("A,B,10.0\n")
            f.write("C,,20.0\n")  # Missing destination
            f.write("D,E,\n")     # Missing cost
            f.write("F,G,30.0\n")
            temp_path = f.name
        
        try:
            df, mapping = load_and_clean(temp_path)
            assert len(df) == 2, "Should keep only 2 valid rows"
        finally:
            Path(temp_path).unlink()
    
    def test_empty_dataset_after_cleaning(self):
        """Test error when no valid records remain."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("source,destination,transport_cost\n")
            f.write(",,\n")
            temp_path = f.name
        
        try:
            with pytest.raises(ValueError, match="No valid records"):
                load_and_clean(temp_path)
        finally:
            Path(temp_path).unlink()
    
    def test_negative_costs_converted(self):
        """Test that negative costs are converted to absolute values."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("source,destination,transport_cost\n")
            f.write("A,B,-10.0\n")
            f.write("C,D,20.0\n")
            temp_path = f.name
        
        try:
            df, _ = load_and_clean(temp_path)
            assert all(df['transport_cost'] >= 0), "All costs should be non-negative"
        finally:
            Path(temp_path).unlink()
    
    def test_mapping_creation(self):
        """Test that location mapping is created correctly."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("source,destination,transport_cost\n")
            f.write("A,B,10.0\n")
            f.write("B,C,20.0\n")
            f.write("C,A,30.0\n")
            temp_path = f.name
        
        try:
            df, mapping = load_and_clean(temp_path)
            
            # Should have 3 unique locations
            assert len(mapping) == 3
            
            # All locations should be mapped
            assert 'A' in mapping
            assert 'B' in mapping
            assert 'C' in mapping
            
            # Indices should be 0, 1, 2
            assert set(mapping.values()) == {0, 1, 2}
        finally:
            Path(temp_path).unlink()


class TestBuildCostMatrix:
    """Tests for build_cost_matrix function."""
    
    def test_single_location(self):
        """Test cost matrix with single location."""
        df = pd.DataFrame({
            'source': ['A'],
            'destination': ['A'],
            'transport_cost': [0.0]
        })
        mapping = {'A': 0}
        
        matrix, names = build_cost_matrix(df, mapping)
        
        assert matrix.shape == (1, 1)
        assert matrix[0, 0] == 0.0
        assert names == ['A']
    
    def test_diagonal_is_zero(self):
        """Test that diagonal elements are zero."""
        df = pd.DataFrame({
            'source': ['A', 'B'],
            'destination': ['B', 'A'],
            'transport_cost': [10.0, 20.0]
        })
        mapping = {'A': 0, 'B': 1}
        
        matrix, _ = build_cost_matrix(df, mapping)
        
        assert matrix[0, 0] == 0.0
        assert matrix[1, 1] == 0.0
    
    def test_minimum_cost_selection(self):
        """Test that minimum cost is selected for duplicate edges."""
        df = pd.DataFrame({
            'source': ['A', 'A', 'A'],
            'destination': ['B', 'B', 'B'],
            'transport_cost': [30.0, 10.0, 20.0]
        })
        mapping = {'A': 0, 'B': 1}
        
        matrix, _ = build_cost_matrix(df, mapping)
        
        # Should keep minimum cost of 10.0
        assert matrix[0, 1] == 10.0
    
    def test_unreachable_routes_penalty(self):
        """Test that unreachable routes get penalty cost."""
        df = pd.DataFrame({
            'source': ['A'],
            'destination': ['B'],
            'transport_cost': [10.0]
        })
        mapping = {'A': 0, 'B': 1, 'C': 2}
        
        matrix, _ = build_cost_matrix(df, mapping)
        
        # A->B should have cost 10
        assert matrix[0, 1] == 10.0
        
        # Unreachable routes should have penalty (10 * 10 = 100)
        assert matrix[1, 0] == 100.0  # B->A
        assert matrix[0, 2] == 100.0  # A->C
        assert matrix[2, 0] == 100.0  # C->A
    
    def test_location_names_order(self):
        """Test that location names are in correct index order."""
        df = pd.DataFrame({
            'source': ['C', 'A'],
            'destination': ['A', 'B'],
            'transport_cost': [10.0, 20.0]
        })
        mapping = {'A': 0, 'B': 1, 'C': 2}
        
        matrix, names = build_cost_matrix(df, mapping)
        
        assert names == ['A', 'B', 'C']


class TestSaveLoadInstance:
    """Tests for save_instance and load_instance functions."""
    
    def test_save_and_load_roundtrip(self):
        """Test that saving and loading preserves the matrix."""
        matrix = np.array([
            [0, 10, 20],
            [15, 0, 25],
            [30, 35, 0]
        ], dtype=float)
        names = ['A', 'B', 'C']
        
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test_instance.csv"
            
            # Save
            save_instance(matrix, names, str(output_path))
            
            # Load
            loaded_matrix, loaded_names = load_instance(str(output_path))
            
            # Verify
            np.testing.assert_array_almost_equal(loaded_matrix, matrix)
            assert loaded_names == names
    
    def test_save_creates_files(self):
        """Test that save creates expected files."""
        matrix = np.array([[0, 10], [20, 0]], dtype=float)
        names = ['A', 'B']
        
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test_instance.csv"
            
            save_instance(matrix, names, str(output_path))
            
            # Check files exist
            assert output_path.exists()
            assert output_path.with_suffix('.npy').exists()
            assert (output_path.parent / "test_instance_names.txt").exists()


class TestPreprocessPipeline:
    """Tests for complete preprocessing pipeline."""
    
    def test_pipeline_with_max_nodes(self):
        """Test pipeline with node limit."""
        matrix, names, mapping = preprocess_pipeline(
            "data/supply_chain_data.csv",
            max_nodes=5
        )
        
        # Should limit to 5 nodes
        assert len(names) <= 5
        assert matrix.shape[0] <= 5
        assert len(mapping) <= 5
    
    def test_pipeline_creates_output(self):
        """Test that pipeline creates output files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "test_output.csv"
            
            matrix, names, mapping = preprocess_pipeline(
                "data/supply_chain_data.csv",
                str(output_path),
                max_nodes=5
            )
            
            # Check output file exists
            assert output_path.exists()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
