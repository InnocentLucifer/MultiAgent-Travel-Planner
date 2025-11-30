# api_server.py
"""
FastAPI backend server for Travel Planner System
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional
from pipeline import run_pipeline
from formatter_agent import format_trip, generate_attraction_descriptions
import uvicorn

app = FastAPI(title="Travel Planner API", version="1.0.0")

# Configure CORS - Allow frontend to make requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],  # Vite default port
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TripConfig(BaseModel):
    """Trip configuration model matching the backend requirements"""
    origin_city: str = Field(..., description="Origin city name")
    destination_city: str = Field(..., description="Destination city name")
    check_in_date: str = Field(..., description="Check-in date in YYYY-MM-DD format")
    check_out_date: str = Field(..., description="Check-out date in YYYY-MM-DD format")
    num_people: int = Field(..., gt=0, description="Number of travelers")
    total_budget: float = Field(..., gt=0, description="Total budget in USD")


class PlanRequest(BaseModel):
    """Request model from frontend (may have different field names)"""
    origin_city: str
    destination_city: str
    departure_date: str  # Frontend sends this as departure_date
    return_date: str  # Frontend sends this as return_date
    num_people: int
    budget: float  # Frontend sends this as budget


@app.get("/")
async def root():
    """Health check endpoint"""
    return {"message": "Travel Planner API is running"}


@app.post("/api/plan", response_model=dict)
async def create_travel_plan(request: PlanRequest):
    """
    Create a travel plan based on user input
    
    Frontend sends:
    - departure_date, return_date, budget
    
    Backend needs:
    - check_in_date, check_out_date, total_budget
    
    This endpoint handles the field name mapping.
    """
    try:
        # Map frontend field names to backend field names
        trip_config = {
            "origin_city": request.origin_city,
            "destination_city": request.destination_city,
            "check_in_date": request.departure_date,  # Map departure_date -> check_in_date
            "check_out_date": request.return_date,  # Map return_date -> check_out_date
            "num_people": request.num_people,
            "total_budget": request.budget,  # Map budget -> total_budget
        }
        
        # Run the pipeline
        result = run_pipeline(trip_config, verbose=False)

        # Generate LLM descriptions for attractions and inject into itinerary
        try:
            descriptions = generate_attraction_descriptions(result, verbose=False)
            # Attach descriptions into itinerary items
            itinerary = result.get("itinerary", {}) or {}
            for day in itinerary.get("days", []):
                for block in ["morning", "afternoon", "evening"]:
                    items = day.get(block, []) or []
                    for it in items:
                        if isinstance(it, dict) and it.get("name"):
                            it["description"] = descriptions.get(it.get("name"), it.get("description"))
        except Exception:
            # If description generation fails, continue without descriptions
            pass

        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating plan: {str(e)}")


@app.post("/api/plan/verbose", response_model=dict)
async def create_travel_plan_verbose(request: PlanRequest):
    """
    Create a travel plan with detailed execution logs
    """
    try:
        # Map frontend field names to backend field names
        trip_config = {
            "origin_city": request.origin_city,
            "destination_city": request.destination_city,
            "check_in_date": request.departure_date,
            "check_out_date": request.return_date,
            "num_people": request.num_people,
            "total_budget": request.budget,
        }
        
        # Run the pipeline with verbose output
        result = run_pipeline(trip_config, verbose=True)

        # Generate LLM descriptions for attractions and inject into itinerary
        try:
            descriptions_verbose = generate_attraction_descriptions(result, verbose=True)
            descriptions = descriptions_verbose.get("descriptions") if isinstance(descriptions_verbose, dict) else descriptions_verbose
            itinerary = result.get("itinerary", {}) or {}
            for day in itinerary.get("days", []):
                for block in ["morning", "afternoon", "evening"]:
                    items = day.get(block, []) or []
                    for it in items:
                        if isinstance(it, dict) and it.get("name"):
                            it["description"] = descriptions.get(it.get("name"), it.get("description"))
            # Optionally attach the verbose formatter trace into result for debugging
            if isinstance(descriptions_verbose, dict):
                result.setdefault("formatter_descriptions", {})
                result["formatter_descriptions"] = descriptions_verbose
        except Exception:
            pass

        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating plan: {str(e)}")


@app.post("/api/plan/text", response_model=dict)
async def create_travel_plan_text(request: PlanRequest):
    try:
        trip_config = {
            "origin_city": request.origin_city,
            "destination_city": request.destination_city,
            "check_in_date": request.departure_date,
            "check_out_date": request.return_date,
            "num_people": request.num_people,
            "total_budget": request.budget,
        }
        # Run pipeline (non-verbose by default)
        result = run_pipeline(trip_config, verbose=False)
        # Generate descriptions and inject (so formatter has full context)
        try:
            descriptions = generate_attraction_descriptions(result, verbose=False)
            itinerary = result.get("itinerary", {}) or {}
            for day in itinerary.get("days", []):
                for block in ["morning", "afternoon", "evening"]:
                    items = day.get(block, []) or []
                    for it in items:
                        if isinstance(it, dict) and it.get("name"):
                            it["description"] = descriptions.get(it.get("name"), it.get("description"))
        except Exception:
            pass

        # Format to natural language (full-text summary)
        text = format_trip(result)
        return {"text": text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating formatted plan: {str(e)}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)

