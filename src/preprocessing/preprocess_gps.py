"""GPS-based preprocessing for logistics datasets."""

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
    return 6371 * c  # Earth radius in km


def load_and_clean_gps(path, max_nodes=None):
    """Load GPS dataset and create location mapping."""
    if not Path(path).exists():
        raise FileNotFoundError(f"Dataset not found: {path}")
    
    df = pd.read_csv(path)
    
    # Check for GPS columns
    if 'vehicle_gps_latitude' not in df.columns or 'vehicle_gps_longitude' not in df.columns:
        raise ValueError("Missing GPS columns")
    
    # Drop rows with missing GPS
    df = df.dropna(subset=['vehicle_gps_latitude', 'vehicle_gps_longitude'])
    
    if len(df) == 0:
        raise ValueError("No valid GPS records")
    
    # Create location IDs from rounded GPS coordinates
    df['location_id'] = (
        df['vehicle_gps_latitude'].round(4).astype(str) + '_' +
        df['vehicle_gps_longitude'].round(4).astype(str)
    )
    
    # Get unique locations
    unique_locs = df.groupby('location_id').agg({
        'vehicle_gps_latitude': 'mean',
        'vehicle_gps_longitude': 'mean'
    }).reset_index()
    
    # Limit locations if needed
    if max_nodes and len(unique_locs) > max_nodes:
        counts = df['location_id'].value_counts()
        top_locs = counts.head(max_nodes).index.tolist()
        unique_locs = unique_locs[unique_locs['location_id'].isin(top_locs)]
        df = df[df['location_id'].isin(top_locs)]
    
    mapping = {loc: idx for idx, loc in enumerate(unique_locs['location_id'])}
    
    return df, mapping, unique_locs



def build_cost_matrix_from_gps(df, unique_locs, mapping, cost_factors=None):
    """Build cost matrix from GPS coordinates."""
    n = len(mapping)
    
    if cost_factors is None:
        cost_factors = {
            'distance_weight': 1.0,
            'traffic_weight': 0.5,
            'risk_weight': 0.3,
            'fuel_weight': 0.2
        }
    
    M = np.zeros((n, n))
    locs_list = unique_locs.to_dict('records')
    
    for i in range(n):
        for j in range(n):
            if i == j:
                M[i, j] = 0
                continue
            
            loc_i = locs_list[i]
            loc_j = locs_list[j]
            
            # Calculate distance
            distance = haversine_distance(
                loc_i['vehicle_gps_latitude'],
                loc_i['vehicle_gps_longitude'],
                loc_j['vehicle_gps_latitude'],
                loc_j['vehicle_gps_longitude']
            )
            
            cost = distance * cost_factors['distance_weight']
            
            # Add traffic factor
            if 'traffic_congestion_level' in df.columns:
                avg_traffic = df[df['location_id'] == loc_j['location_id']]['traffic_congestion_level'].mean()
                if not np.isnan(avg_traffic):
                    cost += avg_traffic * cost_factors['traffic_weight']
            
            # Add risk factor
            if 'route_risk_level' in df.columns:
                avg_risk = df[df['location_id'] == loc_j['location_id']]['route_risk_level'].mean()
                if not np.isnan(avg_risk):
                    cost += avg_risk * cost_factors['risk_weight']
            
            # Add fuel factor
            if 'fuel_consumption_rate' in df.columns:
                avg_fuel = df[df['location_id'] == loc_j['location_id']]['fuel_consumption_rate'].mean()
                if not np.isnan(avg_fuel):
                    cost += avg_fuel * cost_factors['fuel_weight']
            
            M[i, j] = cost
    
    # Create location names
    names = [
        f"Loc_{i}({loc['vehicle_gps_latitude']:.2f},{loc['vehicle_gps_longitude']:.2f})"
        for i, loc in enumerate(locs_list)
    ]
    
    return M, names


def save_instance(matrix, names, output_path="data/instance_small.csv", save_npy=True):
    """Save processed instance."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    df = pd.DataFrame(matrix, index=names, columns=names)
    df.to_csv(output_path)
    
    if save_npy:
        np.save(output_path.with_suffix('.npy'), matrix)
    
    names_path = output_path.parent / f"{output_path.stem}_names.txt"
    with open(names_path, 'w') as f:
        f.write('\n'.join(names))


def preprocess_gps_pipeline(input_path="data/supply_chain_data.csv",
                            output_path="data/instance_small.csv",
                            max_nodes=8,
                            cost_factors=None):
    """Complete GPS preprocessing pipeline."""
    df, mapping, unique_locs = load_and_clean_gps(input_path, max_nodes)
    matrix, names = build_cost_matrix_from_gps(df, unique_locs, mapping, cost_factors)
    save_instance(matrix, names, output_path)
    return matrix, names, mapping
