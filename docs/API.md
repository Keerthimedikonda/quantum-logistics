# API Documentation

Complete REST API reference for Efficient Logistics Scheduling backend.

## Base URL

```
http://localhost:8000
```

## Authentication

Currently, no authentication is required. In production, implement proper authentication.

## Endpoints

### Health Check

#### GET `/status`

Check API health and current state.

**Response:**
```json
{
  "status": "ok",
  "version": "1.0.0",
  "current_instance": "instance_small"
}
```

---

### Data Preprocessing

#### POST `/api/preprocess`

Preprocess supply chain dataset and generate cost matrix.

**Request Body:**
```json
{
  "max_nodes": 8
}
```

**Parameters:**
- `max_nodes` (optional, integer): Maximum number of locations to include. Default: 8

**Response:**
```json
{
  "n_locations": 8,
  "cost_matrix_shape": [8, 8],
  "location_names": ["Warehouse_A", "Distribution_Center_1", ...],
  "message": "Successfully preprocessed 8 locations"
}
```

**Status Codes:**
- `200`: Success
- `500`: Preprocessing failed

---

### Classical Solver

#### POST `/api/solve/classical`

Solve TSP using OR-Tools classical optimizer.

**Request Body:**
```json
{
  "instance_id": "instance_small",
  "time_limit": 30
}
```

**Parameters:**
- `instance_id` (optional, string): Instance identifier. Default: "instance_small"
- `time_limit` (optional, integer): Time limit in seconds. Default: 30

**Response:**
```json
{
  "route": [0, 2, 4, 1, 3, 5, 6, 7],
  "cost": 245.8,
  "solve_time": 0.12,
  "status": "OPTIMAL",
  "location_names": ["Warehouse_A", "Distribution_Center_1", ...]
}
```

**Status Codes:**
- `200`: Success
- `404`: Instance not found
- `500`: Solver failed

---

### Quantum Solver

#### POST `/api/solve/quantum`

Solve TSP using Qiskit QAOA quantum optimizer.

**Request Body:**
```json
{
  "instance_id": "instance_small",
  "reps": 1,
  "shots": 1024
}
```

**Parameters:**
- `instance_id` (optional, string): Instance identifier. Default: "instance_small"
- `reps` (optional, integer): QAOA circuit depth. Default: 1
- `shots` (optional, integer): Number of measurement shots. Default: 1024

**Response:**
```json
{
  "route": [0, 2, 4, 1, 3, 5, 6, 7],
  "cost": 250.3,
  "solve_time": 2.34,
  "status": "FEASIBLE",
  "location_names": ["Warehouse_A", "Distribution_Center_1", ...]
}
```

**Status Codes:**
- `200`: Success
- `404`: Instance not found
- `500`: QAOA failed

---

### Compare Solvers

#### POST `/api/compare`

Run both classical and quantum solvers and compare results.

**Request Body:**
```json
{
  "instance_id": "instance_small",
  "classical_time_limit": 30,
  "quantum_reps": 1,
  "quantum_shots": 1024
}
```

**Parameters:**
- `instance_id` (optional, string): Instance identifier
- `classical_time_limit` (optional, integer): Classical solver time limit
- `quantum_reps` (optional, integer): QAOA circuit depth
- `quantum_shots` (optional, integer): QAOA shots

**Response:**
```json
{
  "classical": {
    "route": [0, 2, 4, 1, 3, 5, 6, 7],
    "cost": 245.8,
    "time": 0.12,
    "status": "OPTIMAL"
  },
  "quantum": {
    "route": [0, 2, 4, 1, 3, 5, 6, 7],
    "cost": 250.3,
    "time": 2.34,
    "status": "FEASIBLE",
    "circuit_depth": 1
  },
  "comparison": {
    "cost_ratio": 1.018,
    "time_ratio": 19.5,
    "quantum_advantage": false,
    "visualization_path": "results/comparison.png"
  }
}
```

**Status Codes:**
- `200`: Success
- `404`: Instance not found
- `500`: Comparison failed

---

### Visualizations

#### GET `/api/visualizations/{viz_type}`

Retrieve generated visualization images.

**Path Parameters:**
- `viz_type` (required, string): Type of visualization
  - `heatmap`: Cost matrix heatmap
  - `route`: Route graph visualization
  - `comparison`: Classical vs quantum comparison chart

**Response:**
- Content-Type: `image/png`
- Binary image data

**Status Codes:**
- `200`: Success
- `404`: Visualization not found or invalid type

---

### Upload Dataset

#### POST `/api/upload`

Upload custom supply chain dataset.

**Request:**
- Content-Type: `multipart/form-data`
- File field: `file`
- Accepted formats: CSV

**CSV Format:**
```csv
source,destination,transport_cost
Warehouse_A,Distribution_Center_1,45.5
Warehouse_A,Distribution_Center_2,67.8
...
```

**Response:**
```json
{
  "message": "Dataset uploaded successfully",
  "filename": "my_supply_chain.csv"
}
```

**Status Codes:**
- `200`: Success
- `400`: Invalid file format
- `500`: Upload failed

---

## Error Responses

All endpoints return errors in this format:

```json
{
  "detail": "Error message describing what went wrong"
}
```

Common error status codes:
- `400`: Bad Request - Invalid parameters
- `404`: Not Found - Resource doesn't exist
- `500`: Internal Server Error - Server-side failure

---

## Usage Examples

### Python (requests)

```python
import requests

# Preprocess data
response = requests.post(
    "http://localhost:8000/api/preprocess",
    json={"max_nodes": 8}
)
print(response.json())

# Solve classically
response = requests.post(
    "http://localhost:8000/api/solve/classical",
    json={"instance_id": "instance_small", "time_limit": 30}
)
result = response.json()
print(f"Cost: {result['cost']}, Time: {result['solve_time']}s")

# Compare solvers
response = requests.post(
    "http://localhost:8000/api/compare",
    json={
        "instance_id": "instance_small",
        "quantum_reps": 2
    }
)
comparison = response.json()
print(f"Classical: {comparison['classical']['cost']}")
print(f"Quantum: {comparison['quantum']['cost']}")
```

### JavaScript (fetch)

```javascript
// Solve with QAOA
fetch('http://localhost:8000/api/solve/quantum', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    instance_id: 'instance_small',
    reps: 1,
    shots: 1024
  })
})
.then(response => response.json())
.then(data => {
  console.log('Cost:', data.cost);
  console.log('Route:', data.route);
});
```

### cURL

```bash
# Check status
curl http://localhost:8000/status

# Preprocess data
curl -X POST http://localhost:8000/api/preprocess \
  -H "Content-Type: application/json" \
  -d '{"max_nodes": 8}'

# Solve classically
curl -X POST http://localhost:8000/api/solve/classical \
  -H "Content-Type: application/json" \
  -d '{"instance_id": "instance_small", "time_limit": 30}'

# Get visualization
curl http://localhost:8000/api/visualizations/heatmap \
  --output heatmap.png
```

---

## Interactive Documentation

FastAPI provides interactive API documentation:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

These interfaces allow you to:
- View all endpoints
- See request/response schemas
- Test API calls directly in the browser
- Download OpenAPI specification

---

## Rate Limiting

Currently, no rate limiting is implemented. In production:
- Implement per-IP rate limiting
- Add authentication tokens
- Monitor API usage
- Set appropriate timeouts

---

## CORS Configuration

The API allows all origins by default. In production:
- Specify exact allowed origins
- Configure appropriate CORS headers
- Implement proper security measures

---

## Performance Considerations

- **Classical Solver**: Fast for small instances (< 20 nodes), may take longer for larger problems
- **Quantum Solver**: Simulation time increases exponentially with problem size
- **Recommended**: Use max_nodes ≤ 10 for reasonable performance
- **Caching**: Results are not cached; consider implementing caching for production

---

## Support

For issues or questions:
- Check the main README.md
- Review the QUICKSTART.md guide
- Open an issue on GitHub
