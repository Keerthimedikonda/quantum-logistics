"""FastAPI backend service for Efficient Logistics Scheduling.

This module provides REST API endpoints for data preprocessing, classical
and quantum optimization, and result visualization.
"""

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
import numpy as np
import pandas as pd
from pathlib import Path
import tempfile
import logging

# Import our modules
from src.preprocessing.preprocess import preprocess_pipeline, load_instance
from src.qubo.qubo_builder import build_tsp_qubo, save_qubo
from src.classical.ortools_solver import solve_tsp, calculate_route_cost
from src.quantum.qiskit_qaoa import run_qaoa, decode_qaoa_solution
from src.viz.plots import (
    plot_cost_heatmap,
    plot_route_graph,
    plot_comparison_bar,
    create_interactive_plot
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Efficient Logistics Scheduling API",
    description="REST API for supply chain optimization using classical and quantum methods",
    version="1.0.0"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models for request/response
class PreprocessRequest(BaseModel):
    max_nodes: Optional[int] = Field(8, description="Maximum number of nodes to include")

class PreprocessResponse(BaseModel):
    n_locations: int
    cost_matrix_shape: List[int]
    location_names: List[str]
    message: str

class SolveClassicalRequest(BaseModel):
    instance_id: str = Field("instance_small", description="Instance identifier")
    time_limit: int = Field(30, description="Time limit in seconds")

class SolveQuantumRequest(BaseModel):
    instance_id: str = Field("instance_small", description="Instance identifier")
    reps: int = Field(1, description="QAOA circuit depth")
    shots: int = Field(1024, description="Number of measurement shots")

class SolverResponse(BaseModel):
    route: List[int]
    cost: float
    solve_time: float
    status: str
    location_names: List[str]

class CompareRequest(BaseModel):
    instance_id: str = Field("instance_small", description="Instance identifier")
    classical_time_limit: int = Field(30, description="Classical solver time limit")
    quantum_reps: int = Field(1, description="QAOA circuit depth")
    quantum_shots: int = Field(1024, description="QAOA shots")

class CompareResponse(BaseModel):
    classical: Dict[str, Any]
    quantum: Dict[str, Any]
    comparison: Dict[str, Any]


# Global state (in production, use proper state management)
current_instance = {
    'matrix': None,
    'names': None,
    'instance_id': None
}


@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Efficient Logistics Scheduling API",
        "version": "1.0.0",
        "status": "running",
        "endpoints": {
            "status": "/status",
            "preprocess": "/api/preprocess",
            "solve_classical": "/api/solve/classical",
            "solve_quantum": "/api/solve/quantum",
            "compare": "/api/compare",
            "visualizations": "/api/visualizations/{viz_type}"
        }
    }


@app.get("/status")
async def status():
    """Check API health status."""
    return {
        "status": "ok",
        "version": "1.0.0",
        "current_instance": current_instance.get('instance_id', 'none')
    }



@app.post("/api/preprocess", response_model=PreprocessResponse)
async def preprocess_data(request: PreprocessRequest):
    """Preprocess supply chain dataset."""
    try:
        logger.info(f"Preprocessing with max_nodes={request.max_nodes}")
        
        # Try GPS-based preprocessing first
        try:
            exec(open('src/preprocessing/preprocess_gps.py').read(), globals())
            matrix, names, mapping = preprocess_gps_pipeline(
                input_path="data/supply_chain_data.csv",
                output_path="data/instance_small.csv",
                max_nodes=request.max_nodes
            )
            logger.info("Used GPS-based preprocessing")
        except Exception as e:
            logger.info(f"GPS preprocessing failed, using standard: {e}")
            matrix, names, mapping = preprocess_pipeline(
                input_path="data/supply_chain_data.csv",
                output_path="data/instance_small.csv",
                max_nodes=request.max_nodes
            )
        
        # Update global state
        current_instance['matrix'] = matrix
        current_instance['names'] = names
        current_instance['instance_id'] = 'instance_small'
        
        return PreprocessResponse(
            n_locations=len(names),
            cost_matrix_shape=list(matrix.shape),
            location_names=names,
            message=f"Successfully preprocessed {len(names)} locations"
        )
        
    except Exception as e:
        logger.error(f"Preprocessing failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/solve/classical", response_model=SolverResponse)
async def solve_classical(request: SolveClassicalRequest):
    """Solve TSP using classical OR-Tools solver."""
    try:
        logger.info(f"Solving classically: instance={request.instance_id}")
        
        # Load instance
        instance_path = f"data/{request.instance_id}.csv"
        if not Path(instance_path).exists():
            raise HTTPException(status_code=404, detail=f"Instance not found: {request.instance_id}")
        
        matrix, names = load_instance(instance_path)
        
        # Solve
        result = solve_tsp(matrix, time_limit_seconds=request.time_limit)
        
        if result['status'] not in ['OPTIMAL', 'FEASIBLE']:
            raise HTTPException(status_code=500, detail=f"Solver failed: {result['status']}")
        
        return SolverResponse(
            route=result['route'],
            cost=result['cost'],
            solve_time=result['solve_time'],
            status=result['status'],
            location_names=names
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Classical solving failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/solve/quantum", response_model=SolverResponse)
async def solve_quantum(request: SolveQuantumRequest):
    """Solve TSP using quantum QAOA solver."""
    try:
        logger.info(f"Solving with QAOA: instance={request.instance_id}, reps={request.reps}")
        
        # Load instance
        instance_path = f"data/{request.instance_id}.csv"
        if not Path(instance_path).exists():
            raise HTTPException(status_code=404, detail=f"Instance not found: {request.instance_id}")
        
        matrix, names = load_instance(instance_path)
        n = len(names)
        
        # Build QUBO
        Q = build_tsp_qubo(matrix, penalty_A=500, penalty_B=500)
        
        # Run QAOA
        result = run_qaoa(Q, reps=request.reps, shots=request.shots)
        
        if not result['success']:
            raise HTTPException(status_code=500, detail="QAOA optimization failed")
        
        # Decode solution
        decoded = decode_qaoa_solution(result['solution'], n)
        
        return SolverResponse(
            route=decoded['route'],
            cost=result['cost'],
            solve_time=result['execution_time'],
            status='FEASIBLE' if decoded['is_valid'] else 'INFEASIBLE',
            location_names=names
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Quantum solving failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))



@app.post("/api/compare", response_model=CompareResponse)
async def compare_solvers(request: CompareRequest):
    """Compare classical and quantum solvers."""
    try:
        logger.info(f"Comparing solvers for instance={request.instance_id}")
        
        # Load instance
        instance_path = f"data/{request.instance_id}.csv"
        if not Path(instance_path).exists():
            raise HTTPException(status_code=404, detail=f"Instance not found: {request.instance_id}")
        
        matrix, names = load_instance(instance_path)
        n = len(names)
        
        # Solve classically
        classical_result = solve_tsp(matrix, time_limit_seconds=request.classical_time_limit)
        
        # Build QUBO and solve with QAOA
        Q = build_tsp_qubo(matrix, penalty_A=500, penalty_B=500)
        quantum_result = run_qaoa(Q, reps=request.quantum_reps, shots=request.quantum_shots)
        quantum_decoded = decode_qaoa_solution(quantum_result['solution'], n)
        
        # Generate comparison visualization
        plot_comparison_bar(
            classical_result['cost'],
            quantum_result['cost'],
            output_path="results/comparison.png",
            classical_time=classical_result['solve_time'],
            quantum_time=quantum_result['execution_time']
        )
        
        # Calculate metrics
        cost_ratio = quantum_result['cost'] / classical_result['cost'] if classical_result['cost'] > 0 else float('inf')
        time_ratio = quantum_result['execution_time'] / classical_result['solve_time'] if classical_result['solve_time'] > 0 else float('inf')
        
        return CompareResponse(
            classical={
                'route': classical_result['route'],
                'cost': classical_result['cost'],
                'time': classical_result['solve_time'],
                'status': classical_result['status']
            },
            quantum={
                'route': quantum_decoded['route'],
                'cost': quantum_result['cost'],
                'time': quantum_result['execution_time'],
                'status': 'FEASIBLE' if quantum_decoded['is_valid'] else 'INFEASIBLE',
                'circuit_depth': request.quantum_reps
            },
            comparison={
                'cost_ratio': cost_ratio,
                'time_ratio': time_ratio,
                'quantum_advantage': quantum_result['cost'] < classical_result['cost'],
                'visualization_path': 'results/comparison.png'
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Comparison failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/visualizations/{viz_type}")
async def get_visualization(viz_type: str):
    """Retrieve generated visualization."""
    try:
        viz_map = {
            'heatmap': 'results/cost_heatmap.png',
            'route': 'results/route_graph.png',
            'comparison': 'results/comparison.png'
        }
        
        if viz_type not in viz_map:
            raise HTTPException(status_code=404, detail=f"Unknown visualization type: {viz_type}")
        
        file_path = viz_map[viz_type]
        
        if not Path(file_path).exists():
            raise HTTPException(status_code=404, detail=f"Visualization not found: {viz_type}")
        
        return FileResponse(file_path, media_type="image/png")
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Visualization retrieval failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/upload")
async def upload_dataset(file: UploadFile = File(...)):
    """Upload custom supply chain dataset."""
    try:
        # Validate file type
        if not file.filename.endswith('.csv'):
            raise HTTPException(status_code=400, detail="Only CSV files are supported")
        
        # Save uploaded file
        content = await file.read()
        with open("data/supply_chain_data.csv", "wb") as f:
            f.write(content)
        
        logger.info(f"Uploaded dataset: {file.filename}")
        
        return {"message": "Dataset uploaded successfully", "filename": file.filename}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
