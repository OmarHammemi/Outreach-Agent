from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict
import openai
import json
import requests
from urllib.parse import urlencode
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()
app = FastAPI(title="ICP Prompt Generator API")

# Azure OpenAI client
client = openai.AzureOpenAI(
    azure_endpoint="https://opneaiscinter.openai.azure.com/",
    api_key=os.environ.get("AZURE_OPENAI_KEY"),
    api_version="2023-05-15"
)

# Request model
class UserParams(BaseModel):
    industry: Optional[str] = None
    company_size: Optional[str] = None
    job_titles: Optional[List[str]] = None
    locations: Optional[List[str]] = None
    email_verified: Optional[bool] = True
    specific_needs: Optional[str] = None
    max_results: Optional[int] = 100

# Response model
class ICPResponse(BaseModel):
    icp_prompt: str
    api_url: str
    api_params: Dict
    explanation: str
    confidence_score: float

class ICPGenerator:
    def __init__(self):
        self.deployment_name = "gpt-4o"
    
    def generate_icp_prompt(self, user_params: UserParams) -> Dict:
        """
        Generate optimal ICP prompt from user parameters
        """
        # Build user description from parameters
        user_description = self._build_user_description(user_params)
        
        system_prompt = """
        You are an expert at creating optimal search prompts for Apollo.io API. 
        Based on the user's parameters, create a concise, effective search prompt.
        
        The prompt should be in natural language format like: "find SF CEO that 1 to 10 employee"
        
        Guidelines:
        - Be specific and concise
        - Include key filters: titles, locations, company size
        - Use natural business language
        - Focus on the most important criteria
        - Keep it under 15 words when possible
        
        Return JSON format:
        {
            "icp_prompt": "natural language search prompt",
            "api_params": {
                "person_titles": [],
                "person_locations": [],
                "contact_email_status": [],
                "organization_num_employees_ranges": [],
                "page": 1,
                "per_page": 100
            },
            "explanation": "why this prompt was chosen",
            "confidence_score": 0.95
        }
        """
        
        try:
            response = client.chat.completions.create(
                model=self.deployment_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_description}
                ],
                temperature=0.2,
                max_tokens=500
            )
            
            return json.loads(response.choices[0].message.content)
            
        except Exception as e:
            # Fallback prompt generation
            return self._generate_fallback_prompt(user_params)
    
    def _build_user_description(self, user_params: UserParams) -> str:
        """Build a natural language description from user parameters"""
        description_parts = []
        
        if user_params.job_titles:
            description_parts.append(f"Job titles: {', '.join(user_params.job_titles)}")
        
        if user_params.locations:
            description_parts.append(f"Locations: {', '.join(user_params.locations)}")
        
        if user_params.company_size:
            description_parts.append(f"Company size: {user_params.company_size} employees")
        
        if user_params.industry:
            description_parts.append(f"Industry: {user_params.industry}")
        
        if user_params.email_verified is not None:
            status = "verified" if user_params.email_verified else "any"
            description_parts.append(f"Email status: {status}")
        
        if user_params.specific_needs:
            description_parts.append(f"Additional requirements: {user_params.specific_needs}")
        
        return ". ".join(description_parts)
    
    def _generate_fallback_prompt(self, user_params: UserParams) -> Dict:
        """Generate fallback prompt when AI fails"""
        prompt_parts = ["find"]
        
        # Add locations
        if user_params.locations:
            # Take first location and abbreviate if needed
            location = user_params.locations[0]
            if "San Francisco" in location:
                prompt_parts.append("SF")
            else:
                prompt_parts.append(location.split(",")[0])  # Take city only
        
        # Add job titles
        if user_params.job_titles:
            primary_title = user_params.job_titles[0]
            prompt_parts.append(primary_title)
        
        # Add company size
        if user_params.company_size:
            prompt_parts.append(f"that {user_params.company_size} employee")
        
        icp_prompt = " ".join(prompt_parts)
        
        # Build API params
        api_params = {
            "person_titles": user_params.job_titles or ["CEO"],
            "person_locations": user_params.locations or [],
            "contact_email_status": ["verified"] if user_params.email_verified else [],
            "organization_num_employees_ranges": self._parse_company_size(user_params.company_size),
            "page": 1,
            "per_page": min(user_params.max_results, 100)
        }
        
        return {
            "icp_prompt": icp_prompt,
            "api_params": api_params,
            "explanation": "Fallback prompt generated from direct parameters",
            "confidence_score": 0.7
        }
    
    def _parse_company_size(self, company_size: Optional[str]) -> List[str]:
        """Parse company size string to Apollo format"""
        if not company_size:
            return ["1,10"]  # Default
        
        # Handle various formats
        if "-" in company_size:
            return [company_size.replace("-", ",")]
        elif "to" in company_size.lower():
            return [company_size.lower().replace("to", ",").replace(" ", "")]
        else:
            return ["1,10"]  # Default fallback
    
    def build_apollo_url(self, api_params: Dict) -> str:
        """Build the complete Apollo API URL"""
        base_url = "http://20.107.168.51:8003/search"
        
        # Filter out empty arrays and prepare parameters
        params = {}
        for key, value in api_params.items():
            if isinstance(value, list) and value:
                params[f"{key}[]"] = value
            elif not isinstance(value, list) and value is not None:
                params[key] = value
        
        # Build query string
        query_string = urlencode(params, doseq=True)
        return f"{base_url}?{query_string}"

# Initialize generator
icp_generator = ICPGenerator()

@app.post("/generate-icp-prompt", response_model=ICPResponse)
async def generate_icp_prompt(user_params: UserParams):
    """
    Generate optimal ICP prompt from user parameters
    """
    try:
        # Generate ICP prompt and parameters
        result = icp_generator.generate_icp_prompt(user_params)
        
        # Build Apollo API URL
        api_url = icp_generator.build_apollo_url(result["api_params"])
        
        return ICPResponse(
            icp_prompt=result["icp_prompt"],
            api_url=api_url,
            api_params=result["api_params"],
            explanation=result["explanation"],
            confidence_score=result["confidence_score"]
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate ICP prompt: {str(e)}")

@app.get("/")
async def root():
    return {"message": "ICP Prompt Generator API - Send POST requests to /generate-icp-prompt"}

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "ICP Prompt Generator"}