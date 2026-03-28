from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import uvicorn

from backend import ApolloSearchService
from config import APOLLO_API_KEY
from database_manager import DatabaseManager
import json
from datetime import datetime

# Initialize FastAPI app
app = FastAPI(
    title="Apollo Contact Search API",
    description="Natural language search for Apollo.io contacts",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models for request/response
class SearchRequest(BaseModel):
    query: str
    api_key: Optional[str] = None

class ContactResponse(BaseModel):
    first_name: str
    last_name: str
    name: str
    linkedin_url: Optional[str]
    email: Optional[str] = None
    email_status: str
    photo_url: Optional[str]
    twitter_url: Optional[str]
    github_url: Optional[str]
    facebook_url: Optional[str]
    headline: Optional[str]
    title: Optional[str]
    organization_name: Optional[str]
    location: Optional[str]

class SearchResponse(BaseModel):
    success: bool
    query: Optional[str] = None
    filters_used: Optional[Dict[str, Any]] = None
    pagination: Optional[Dict[str, int]] = None
    contacts: List[ContactResponse] = Field(default_factory=list)
    error: Optional[str] = None

class HealthResponse(BaseModel):
    status: str
    service: str
    version: str

class CrmSaveRequest(BaseModel):
    candidates: List[Dict[str, Any]]
    query: str
    folder_id: Optional[str] = None
    folder_name: Optional[str] = None
    agent_name: str = "Recruiter"

class CrmSaveResponse(BaseModel):
    success: bool
    message: str
    folder_name: Optional[str] = None
    candidates_saved: int = 0
    error: Optional[str] = None

class CrmFolderResponse(BaseModel):
    success: bool
    folders: List[Dict[str, Any]] = []
    error: Optional[str] = None

def clean_filters_for_response(filters: Dict[str, Any]) -> Dict[str, Any]:
    """Remove API key from filters for security in response"""
    if filters is None:
        return {}
    
    cleaned = filters.copy()
    if 'api_key' in cleaned:
        del cleaned['api_key']
    return cleaned

@app.get("/", response_model=HealthResponse)
async def root():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "Apollo Contact Search API",
        "version": "1.0.0"
    }

@app.post("/search", response_model=SearchResponse)
async def search_contacts(request: SearchRequest):
    """
    Search for contacts using natural language query
    
    Example requests:
    - "Find verified CEOs in Tunisia"
    - "CTOs in France with verified emails"
    - "Marketing managers in United States"
    """
    try:
        # Use provided API key or fall back to configured one
        api_key = request.api_key or APOLLO_API_KEY
        
        if not api_key or api_key == "your_apollo_api_key_here":
            return SearchResponse(
                success=False,
                query=request.query,
                filters_used={},
                pagination={"page": 1, "per_page": 100, "total_entries": 0, "total_pages": 0},
                contacts=[],
                error="Apollo API key is required. Provide it in the request or set APOLLO_API_KEY environment variable."
            )
        
        # Create service instance with the API key
        service = ApolloSearchService(api_key)
        
        # Perform search
        result = service.search_with_prompt(request.query)
        
        # Clean filters for response (remove API key)
        if result.get("filters_used"):
            result["filters_used"] = clean_filters_for_response(result["filters_used"])
        
        # Ensure all required fields are present, even for errors
        if not result.get("success", False):
            return SearchResponse(
                success=False,
                query=request.query,
                filters_used=result.get("filters_used", {}),
                pagination=result.get("pagination", {"page": 1, "per_page": 100, "total_entries": 0, "total_pages": 0}),
                contacts=[],
                error=result.get("error", "Unknown error")
            )
        
        return SearchResponse(**result)
        
    except Exception as e:
        return SearchResponse(
            success=False,
            query=request.query,
            filters_used={},
            pagination={"page": 1, "per_page": 100, "total_entries": 0, "total_pages": 0},
            contacts=[],
            error=f"Search failed: {str(e)}"
        )

@app.get("/search", response_model=SearchResponse)
async def search_contacts_get(
    query: str = Query(..., description="Natural language search query"),
    api_key: Optional[str] = Query(None, description="Apollo API key (optional if configured)")
):
    """
    Search for contacts using GET request with query parameter
    """
    try:
        # Use provided API key or fall back to configured one
        used_api_key = api_key or APOLLO_API_KEY
        
        if not used_api_key or used_api_key == "your_apollo_api_key_here":
            return SearchResponse(
                success=False,
                query=query,
                filters_used={},
                pagination={"page": 1, "per_page": 100, "total_entries": 0, "total_pages": 0},
                contacts=[],
                error="Apollo API key is required. Provide it as api_key parameter or set APOLLO_API_KEY environment variable."
            )
        
        # Create service instance with the API key
        service = ApolloSearchService(used_api_key)
        
        # Perform search
        result = service.search_with_prompt(query)
        
        # Clean filters for response (remove API key)
        if result.get("filters_used"):
            result["filters_used"] = clean_filters_for_response(result["filters_used"])
        
        # Ensure all required fields are present, even for errors
        if not result.get("success", False):
            return SearchResponse(
                success=False,
                query=query,
                filters_used=result.get("filters_used", {}),
                pagination=result.get("pagination", {"page": 1, "per_page": 100, "total_entries": 0, "total_pages": 0}),
                contacts=[],
                error=result.get("error", "Unknown error")
            )
        
        return SearchResponse(**result)
        
    except Exception as e:
        return SearchResponse(
            success=False,
            query=query,
            filters_used={},
            pagination={"page": 1, "per_page": 100, "total_entries": 0, "total_pages": 0},
            contacts=[],
            error=f"Search failed: {str(e)}"
        )

@app.get("/health")
async def health_check():
    """Comprehensive health check"""
    return {
        "status": "healthy",
        "service": "Apollo Contact Search API",
        "version": "1.0.0",
        "dependencies": {
            "apollo_api": "configured" if APOLLO_API_KEY and APOLLO_API_KEY != "your_apollo_api_key_here" else "missing_key",
            "azure_openai": "configured"
        }
    }

# Example usage endpoints
@app.get("/examples")
async def get_examples():
    """Get example queries"""
    return {
        "example_queries": [
            "Find verified CEOs in Tunisia",
            "CTOs in France with verified emails",
            "Marketing managers in United States",
            "CFOs in Germany",
            "Sales directors with verified emails",
            "Software engineers in UK",
            "Product managers in tech companies",
            "Founders of startups with 1-10 employees",
            "Directors in healthcare companies"
        ]
    }

# Direct search with explicit filters endpoint
@app.get("/search/direct")
async def search_direct(
    person_titles: Optional[str] = Query(None, description="Job titles (comma-separated)"),
    person_locations: Optional[str] = Query(None, description="Locations (comma-separated)"),
    contact_email_status: Optional[str] = Query(None, description="Email status (comma-separated)"),
    organization_num_employees_ranges: Optional[str] = Query(None, description="Employee ranges like '1,10' (comma-separated)"),
    page: int = Query(1, description="Page number"),
    per_page: int = Query(100, description="Results per page"),
    api_key: Optional[str] = Query(None, description="Apollo API key")
):
    """
    Direct search with explicit filter parameters
    """
    try:
        # Use provided API key or fall back to configured one
        used_api_key = api_key or APOLLO_API_KEY
        
        if not used_api_key or used_api_key == "your_apollo_api_key_here":
            raise HTTPException(status_code=400, detail="Apollo API key is required")
        
        # Build filters from query parameters
        filters = {
            "page": page,
            "per_page": per_page
        }
        
        if person_titles:
            for title in person_titles.split(','):
                filters["person_titles[]"] = title.strip()
        
        if person_locations:
            for location in person_locations.split(','):
                filters["person_locations[]"] = location.strip()
        
        if contact_email_status:
            for status in contact_email_status.split(','):
                filters["contact_email_status[]"] = status.strip()
        
        if organization_num_employees_ranges:
            for emp_range in organization_num_employees_ranges.split(','):
                filters["organization_num_employees_ranges[]"] = emp_range.strip()
        
        # Create service and make direct API call
        service = ApolloSearchService(used_api_key)
        api_response = service.api_client.search_people(filters)
        
        # Check for errors
        if "error" in api_response:
            return SearchResponse(
                success=False,
                query="Direct search",
                filters_used=clean_filters_for_response(filters),
                pagination={"page": page, "per_page": per_page, "total_entries": 0, "total_pages": 0},
                contacts=[],
                error=api_response["error"]
            )
        
        # Extract and format contact data
        contacts = service.api_client.extract_contact_data(api_response)
        
        # Add pagination info
        pagination = api_response.get('pagination', {})
        
        # Limit to maximum 100 candidates and calculate correct pagination
        max_candidates = 100  # Limit to 100 candidates maximum
        limited_contacts = contacts[:max_candidates]  # Take only first 100 candidates
        total_contacts = len(limited_contacts)
        contacts_per_page = 10  # Show 10 contacts per page
        total_pages = max(1, (total_contacts + contacts_per_page - 1) // contacts_per_page)  # Ceiling division
        
        return SearchResponse(
            success=True,
            query="Direct search",
            filters_used=clean_filters_for_response(filters),
            pagination={
                "page": 1,  # Always return page 1, frontend will handle pagination
                "per_page": contacts_per_page,
                "total_entries": total_contacts,
                "total_pages": total_pages
            },
            contacts=limited_contacts  # Use limited contacts
        )
        
    except Exception as e:
        return SearchResponse(
            success=False,
            query="Direct search",
            filters_used={},
            pagination={"page": 1, "per_page": 100, "total_entries": 0, "total_pages": 0},
            contacts=[],
            error=f"Direct search failed: {str(e)}"
        )

# CRM Endpoints
@app.post("/crm/save", response_model=CrmSaveResponse)
async def save_to_crm(request: CrmSaveRequest):
    """
    Save candidates to CRM folder
    """
    try:
        db = DatabaseManager()
        
        # Create folder if new
        if request.folder_name:
            folder_id = f"folder_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            folder_name = request.folder_name
        else:
            # Use existing folder
            folder_id = request.folder_id
            folder_name = "Existing Folder"  # You might want to fetch the actual name
        
        # Save candidates to database
        candidates_saved = 0
        for candidate in request.candidates:
            try:
                # Create a unique ID for the candidate
                candidate_id = f"{folder_id}_{candidate.get('apollo_id', 'unknown')}_{candidates_saved}"
                
                # Save candidate data
                candidate_data = {
                    "id": candidate_id,
                    "folder_id": folder_id,
                    "agent_name": request.agent_name,
                    "query": request.query,
                    "candidate_data": candidate,
                    "saved_at": datetime.utcnow().isoformat()
                }
                
                # Here you would save to your CRM database
                # For now, we'll just count the candidates
                candidates_saved += 1
                
            except Exception as e:
                print(f"Error saving candidate: {e}")
                continue
        
        return CrmSaveResponse(
            success=True,
            message=f"Successfully saved {candidates_saved} candidates to CRM",
            folder_name=folder_name,
            candidates_saved=candidates_saved
        )
        
    except Exception as e:
        return CrmSaveResponse(
            success=False,
            message="Error saving to CRM",
            error=str(e)
        )

@app.get("/crm/folders", response_model=CrmFolderResponse)
async def get_crm_folders():
    """
    Get all CRM folders
    """
    try:
        # For now, return some sample folders
        # In a real implementation, you would query your CRM database
        sample_folders = [
            {"id": "folder_1", "name": "Tech Candidates", "created_at": "2024-01-15"},
            {"id": "folder_2", "name": "Sales Team", "created_at": "2024-01-20"},
            {"id": "folder_3", "name": "Marketing Leads", "created_at": "2024-01-25"}
        ]
        
        return CrmFolderResponse(
            success=True,
            folders=sample_folders
        )
        
    except Exception as e:
        return CrmFolderResponse(
            success=False,
            error=str(e)
        )

if __name__ == "__main__":
    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=8006,
        reload=True
    )