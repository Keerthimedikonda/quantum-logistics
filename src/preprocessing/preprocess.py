"""Data preprocessing module for supply chain datasets.

This module handles loading, cleaning, and transforming supply chain data
into optimization-ready formats (cost matrices).
"""

import pandas as pd
import numpy as np
from pathlib import Path
from typing import Tuple, Dict, List, Optional
import logging
from math import radians, cos, sin, asin, sqrt

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate distance between two GPS points in km."""
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a))
    return 6371 * c


def load_and_clean(
    path: str = "data/supply_chain_data.csv",
    required_columns: Optional[List[str]] = None
) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """Load supply chain dataset and create location-to-index mapping.
    
    Args:
        path: Path to the CSV file containing supply chain data
        required_columns: List of required column names. Defaults to 
                         ['source', 'destination', 'transport_cost']
    
    Returns:
        Tuple of (cleaned_dataframe, location_mapping)
        - cleaned_dataframe: DataFrame with NA rows removed
        - location_mapping: Dict mapping location names to numeric indices
    
    Raises:
        FileNotFoundError: If the specified file doesn't exist
        ValueError: If required columns are missing or no valid records remain
    
    Example:
        >>> df, mapping = load_and_clean("data/supply_chain_data.csv")
        >>> print(f"Loaded {len(df)} records with {len(mapping)} unique locations")
    """
    if required_columns is None:
        required_columns = ['source', 'destination', 'transport_cost']
    
    # Check if file exists
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")
    
    # Load CSV
    logger.info(f"Loading dataset from {path}")
    df = pd.read_csv(path)
    
    # Check if this is a GPS-based dataset
    if 'vehicle_gps_latitude' in df.columns and 'vehicle_gps_longitude' in df.columns:
        logger.info("Detected GPS-based dataset, using GPS preprocessing")
        # Use embedded GPS preprocessing
        df = df.dropna(subset=['vehicle_gps_latitude', 'vehicle_gps_longitude'])
        df['location_id'] = (
            df['vehicle_gps_latitude'].round(4).astype(str) + '_' +
            df['vehicle_gps_longitude'].round(4).astype(str)
        )
        unique_locs = df.groupby('location_id').agg({
            'vehicle_gps_latitude': 'mean',
            'vehicle_gps_longitude': 'mean'
        }).reset_index()
        mapping = {loc: idx for idx, loc in enumerate(unique_locs['location_id'])}
        return df, mapping
    
    # Check for required columns
    missing_cols = set(required_columns) - set(df.columns)
    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")
    
    # Store original count
    original_count = len(df)
    
    # Drop rows with missing values in critical columns
    df = df.dropna(subset=required_columns)
    dropped_count = original_count - len(df)
    
    if dropped_count > 0:
        logger.warning(f"Dropped {dropped_count} records with missing values")
    
    if len(df) == 0:
        raise ValueError("No valid records remaining after cleaning")
    
    # Convert negative costs to absolute values
    if (df['transport_cost'] < 0).any():
        logger.warning("Found negative costs, converting to absolute values")
        df['transport_cost'] = df['transport_cost'].abs()
    
    # Get unique locations from both source and destination
    all_locations = pd.concat([df['source'], df['destination']]).unique()
    all_locations = sorted(all_locations)
    
    # Create mapping from location name to index
    mapping = {location: idx for idx, location in enumerate(all_locations)}
    
    logger.info(f"Successfully loaded {len(df)} records with {len(mapping)} unique locations")
    
    return df, mapping


def build_cost_matrix(
    df: pd.DataFrame,
    mapping: Dict[str, int],
    cost_column: str = 'transport_cost'
) -> Tuple[np.ndarray, List[str]]:
    """Generate NxN cost matrix from edge list representation.
    
    Args:
        df: DataFrame containing source, destination, and cost columns
        mapping: Dictionary mapping location names to indices
        cost_column: Name of the column containing cost values
    
    Returns:
        Tuple of (cost_matrix, location_names)
        - cost_matrix: NxN numpy array where element (i,j) is cost from i to j
        - location_names: List of location names in index order
    
    Example:
        >>> df, mapping = load_and_clean("data/supply_chain_data.csv")
        >>> matrix, names = build_cost_matrix(df, mapping)
        >>> print(f"Cost matrix shape: {matrix.shape}")
    """
    n = len(mapping)
    
    # Initialize matrix with infinity (unreachable routes)
    M = np.full((n, n), np.inf, dtype=float)
    
    # Set diagonal to zero (cost to travel from location to itself)
    np.fill_diagonal(M, 0)
    
    # Fill in known costs from dataframe
    for _, row in df.iterrows():
        i = mapping[row['source']]
        j = mapping[row['destination']]
        cost = float(row[cost_column])
        
        # If multiple edges exist between same nodes, keep minimum cost
        M[i, j] = min(M[i, j], cost)
    
    # Replace infinite costs with penalty (10x max finite cost)
    finite_costs = M[np.isfinite(M)]
    if len(finite_costs) > 0:
        max_finite_cost = finite_costs.max()
        penalty_cost = max_finite_cost * 10
        M[np.isinf(M)] = penalty_cost
        
        inf_count = np.isinf(M).sum()
        if inf_count > 0:
            logger.info(f"Replaced {inf_count} unreachable routes with penalty cost {penalty_cost:.2f}")
    
    # Get location names in index order
    location_names = [name for name, _ in sorted(mapping.items(), key=lambda x: x[1])]
    
    logger.info(f"Built cost matrix with shape {M.shape}")
    
    return M, location_names


def save_instance(
    matrix: np.ndarray,
    names: List[str],
    output_path: str = "data/instance_small.csv",
    save_npy: bool = True
) -> None:
    """Persist processed instance for reproducibility.
    
    Args:
        matrix: Cost matrix to save
        names: Location names corresponding to matrix indices
        output_path: Path for CSV output
        save_npy: If True, also save as .npy file for faster loading
    
    Example:
        >>> matrix, names = build_cost_matrix(df, mapping)
        >>> save_instance(matrix, names, "data/instance_small.csv")
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Save as CSV with location names
    df = pd.DataFrame(matrix, index=names, columns=names)
    df.to_csv(output_path)
    logger.info(f"Saved cost matrix to {output_path}")
    
    # Save as numpy array for faster loading
    if save_npy:
        npy_path = output_path.with_suffix('.npy')
        np.save(npy_path, matrix)
        logger.info(f"Saved cost matrix to {npy_path}")
    
    # Save location names
    names_path = output_path.parent / f"{output_path.stem}_names.txt"
    with open(names_path, 'w') as f:
        f.write('\n'.join(names))
    logger.info(f"Saved location names to {names_path}")


def load_instance(
    path: str = "data/instance_small.csv",
    use_npy: bool = True
) -> Tuple[np.ndarray, List[str]]:
    """Load a previously saved instance.
    
    Args:
        path: Path to the saved instance
        use_npy: If True, try to load .npy file first (faster)
    
    Returns:
        Tuple of (cost_matrix, location_names)
    
    Example:
        >>> matrix, names = load_instance("data/instance_small.csv")
    """
    path = Path(path)
    
    # Try to load from .npy first if requested
    if use_npy:
        npy_path = path.with_suffix('.npy')
        if npy_path.exists():
            matrix = np.load(npy_path)
            logger.info(f"Loaded cost matrix from {npy_path}")
        else:
            df = pd.read_csv(path, index_col=0)
            matrix = df.values
            logger.info(f"Loaded cost matrix from {path}")
    else:
        df = pd.read_csv(path, index_col=0)
        matrix = df.values
        logger.info(f"Loaded cost matrix from {path}")
    
    # Load location names
    names_path = path.parent / f"{path.stem}_names.txt"
    if names_path.exists():
        with open(names_path, 'r') as f:
            names = [line.strip() for line in f]
    else:
        # Fallback: use indices from CSV
        df = pd.read_csv(path, index_col=0)
        names = df.index.tolist()
    
    logger.info(f"Loaded {len(names)} location names")
    
    return matrix, names


def preprocess_pipeline(
    input_path: str = "data/supply_chain_data.csv",
    output_path: str = "data/instance_small.csv",
    max_nodes: Optional[int] = None
) -> Tuple[np.ndarray, List[str], Dict[str, int]]:
    """Complete preprocessing pipeline from raw data to cost matrix.
    
    Args:
        input_path: Path to raw supply chain CSV
        output_path: Path to save processed instance
        max_nodes: If specified, limit to this many nodes (for testing)
    
    Returns:
        Tuple of (cost_matrix, location_names, mapping)
    
    Example:
        >>> matrix, names, mapping = preprocess_pipeline(
        ...     "data/supply_chain_data.csv",
        ...     "data/instance_small.csv",
        ...     max_nodes=8
        ... )
    """
    # Check if this is a GPS dataset first
    test_df = pd.read_csv(input_path)
    if 'vehicle_gps_latitude' in test_df.columns and 'vehicle_gps_longitude' in test_df.columns:
        logger.info("Using GPS-based preprocessing pipeline")
        
        # Load and clean GPS data
        df, mapping = load_and_clean(input_path)
        
        # Get unique locations
        unique_locs = df.groupby('location_id').agg({
            'vehicle_gps_latitude': 'mean',
            'vehicle_gps_longitude': 'mean'
        }).reset_index()
        
        # Limit nodes if specified
        if max_nodes and len(unique_locs) > max_nodes:
            counts = df['location_id'].value_counts()
            top_locs = counts.head(max_nodes).index.tolist()
            unique_locs = unique_locs[unique_locs['location_id'].isin(top_locs)]
            df = df[df['location_id'].isin(top_locs)]
            mapping = {loc: idx for idx, loc in enumerate(unique_locs['location_id'])}
        
        # Build cost matrix from GPS
        n = len(mapping)
        M = np.zeros((n, n))
        locs_list = unique_locs.to_dict('records')
        
        for i in range(n):
            for j in range(n):
                if i == j:
                    continue
                loc_i, loc_j = locs_list[i], locs_list[j]
                distance = haversine_distance(
                    loc_i['vehicle_gps_latitude'], loc_i['vehicle_gps_longitude'],
                    loc_j['vehicle_gps_latitude'], loc_j['vehicle_gps_longitude']
                )
                M[i, j] = distance
        
        # Create location names
        names = [f"Loc_{i}({loc['vehicle_gps_latitude']:.2f},{loc['vehicle_gps_longitude']:.2f})" 
                for i, loc in enumerate(locs_list)]
        
        # Save instance
        save_instance(M, names, output_path)
        return M, names, mapping
    
    # Load and clean data (standard preprocessing)
    df, mapping = load_and_clean(input_path)
    
    # Optionally limit to max_nodes for smaller problem instances
    if max_nodes is not None and len(mapping) > max_nodes:
        logger.info(f"Limiting to {max_nodes} nodes (from {len(mapping)})")
        # Select top N most connected nodes
        node_counts = pd.concat([
            df['source'].value_counts(),
            df['destination'].value_counts()
        ], axis=1).fillna(0).sum(axis=1).sort_values(ascending=False)
        
        top_nodes = node_counts.head(max_nodes).index.tolist()
        
        # Filter dataframe to only include edges between top nodes
        df = df[df['source'].isin(top_nodes) & df['destination'].isin(top_nodes)]
        
        # Rebuild mapping
        mapping = {node: idx for idx, node in enumerate(sorted(top_nodes))}
    
    # Build cost matrix
    matrix, names = build_cost_matrix(df, mapping)
    
    # Save instance
    save_instance(matrix, names, output_path)
    
    return matrix, names, mapping


if __name__ == "__main__":
    """Run preprocessing as standalone script."""
    import sys
    
    # Default paths
    input_file = "data/supply_chain_data.csv"
    output_file = "data/instance_small.csv"
    max_nodes = 8  # Small instance for Phase 1
    
    # Allow command line arguments
    if len(sys.argv) > 1:
        input_file = sys.argv[1]
    if len(sys.argv) > 2:
        output_file = sys.argv[2]
    if len(sys.argv) > 3:
        max_nodes = int(sys.argv[3])
    
    print("=" * 60)
    print("Supply Chain Data Preprocessing")
    print("=" * 60)
    
    try:
        matrix, names, mapping = preprocess_pipeline(
            input_file,
            output_file,
            max_nodes=max_nodes
        )
        
        print(f"\n✓ Preprocessing complete!")
        print(f"  - Locations: {len(names)}")
        print(f"  - Cost matrix shape: {matrix.shape}")
        print(f"  - Output saved to: {output_file}")
        print(f"\nLocation names: {', '.join(names)}")
        print(f"\nCost matrix statistics:")
        print(f"  - Min cost: {matrix[matrix > 0].min():.2f}")
        print(f"  - Max cost: {matrix.max():.2f}")
        print(f"  - Mean cost: {matrix[matrix > 0].mean():.2f}")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        sys.exit(1)
