import os
import requests
import json
from typing import Dict, List, Optional, Any
from config import AZURE_OPENAI_KEY, AZURE_ENDPOINT, AZURE_DEPLOYMENT, AZURE_API_VERSION, APOLLO_API_KEY
from database_manager import DatabaseManager
import hashlib

class ApolloAPIClient:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or APOLLO_API_KEY
        self.base_url = "https://api.apollo.io/api/v1/mixed_people/search"
        self.people_match_url = "https://api.apollo.io/api/v1/people/match"
        self.headers = {
            "Content-Type": "application/json",
            "Cache-Control": "no-cache",
            "X-Api-Key": self.api_key
        }
        self.db = DatabaseManager()
    
    def find_similar_existing_query(self, current_params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Find similar existing queries in database that can satisfy the current request
        Returns the existing response data if found
        """
        current_filters = self._extract_key_filters(current_params)
        
        # Get all previous searches
        all_searches = self.db.get_search_history(limit=1000)  # Get last 1000 searches
        
        for search in all_searches:
            if not search.query_params:
                continue
                
            existing_filters = self._extract_key_filters(search.query_params)
            
            # Check if existing search can satisfy current request
            if self._can_satisfy_request(existing_filters, current_filters):
                print(f"DEBUG: Found similar existing query that can satisfy current request")
                print(f"DEBUG: Existing query: {search.natural_language_query}")
                print(f"DEBUG: Existing had {search.contact_count} contacts")
                return search.response_data
        
        return None
    
    def _extract_key_filters(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Extract key filters from parameters for comparison"""
        filters = {}
        
        # Person titles
        if 'person_titles[]' in params:
            filters['person_titles'] = params['person_titles[]']
        
        # Locations
        if 'person_locations[]' in params:
            filters['person_locations'] = params['person_locations[]']
        
        # Email status
        if 'contact_email_status[]' in params:
            filters['contact_email_status'] = params['contact_email_status[]']
        
        # Employee ranges
        if 'organization_num_employees_ranges[]' in params:
            filters['organization_num_employees_ranges'] = params['organization_num_employees_ranges[]']
        
        # Seniority
        if 'person_seniorities[]' in params:
            filters['person_seniorities'] = params['person_seniorities[]']
        
        return filters
    
    def _can_satisfy_request(self, existing_filters: Dict[str, Any], current_filters: Dict[str, Any]) -> bool:
        """
        Check if existing search results can satisfy the current request
        Logic: Existing search should be broader or equal to current request
        """
        # If existing search has no specific filters, it's too broad
        if not existing_filters:
            return False
        
        # Check each current filter against existing filters
        for filter_key, current_value in current_filters.items():
            if filter_key not in existing_filters:
                # Current request has a filter that existing search doesn't have
                return False
            
            existing_value = existing_filters[filter_key]
            
            # For employee ranges, check if existing range includes current range
            if filter_key == 'organization_num_employees_ranges':
                if not self._employee_range_includes(existing_value, current_value):
                    return False
            
            # For other filters, check exact match or broader coverage
            elif filter_key in ['person_titles', 'person_locations', 'person_seniorities']:
                if existing_value != current_value:
                    # For now, require exact match for simplicity
                    # Could be enhanced with fuzzy matching
                    return False
        
        return True
    
    def _employee_range_includes(self, existing_range: str, current_range: str) -> bool:
        """Check if existing employee range includes current range"""
        try:
            existing_min, existing_max = map(int, existing_range.split(','))
            current_min, current_max = map(int, current_range.split(','))
            
            # Existing range includes current range if:
            # existing_min <= current_min AND existing_max >= current_max
            return existing_min <= current_min and existing_max >= current_max
        except:
            return False
    
    def search_people(self, params: Dict[str, Any], query_text: str) -> Dict[str, Any]:
        """
        Search for people using Apollo API with intelligent database lookup
        """
        try:
            # Step 1: Check for exact match in database
            exact_match = self.db.get_existing_request(params)
            if exact_match:
                print(f"DEBUG: Exact match found in database for: {query_text}")
                print(f"DEBUG: Originally searched on: {exact_match.created_at}")
                self.db.save_apollo_request(params, query_text, exact_match.response_data, False)
                return exact_match.response_data
            
            # Step 2: Check for similar queries that can satisfy this request
            similar_data = self.find_similar_existing_query(params)
            if similar_data:
                print(f"DEBUG: Using data from similar existing query for: {query_text}")
                
                # Save this as a new request (but mark as not calling API)
                query_hash = self.db.save_apollo_request(params, query_text, similar_data, False)
                
                # Extract and save contacts from the similar data
                if 'people' in similar_data:
                    self.db.save_contact_profiles(similar_data['people'], query_hash)
                
                return similar_data
            
            # Step 3: If no suitable existing data, call Apollo API
            print(f"DEBUG: No suitable data found, calling Apollo API for: {query_text}")
            
            # Remove api_key from params since we're using header
            clean_params = params.copy()
            if 'api_key' in clean_params:
                del clean_params['api_key']
            
            response = requests.get(self.base_url, headers=self.headers, params=clean_params)
            print(f"DEBUG: Response status: {response.status_code}")
            
            response.raise_for_status()
            response_data = response.json()
            
            # Save to database
            query_hash = self.db.save_apollo_request(params, query_text, response_data, True)
            
            # Save contact profiles
            if 'people' in response_data:
                self.db.save_contact_profiles(response_data['people'], query_hash)
            
            return response_data
            
        except requests.exceptions.RequestException as e:
            print(f"DEBUG: Request exception: {str(e)}")
            return {"error": f"API request failed: {str(e)}"}
        except json.JSONDecodeError as e:
            print(f"DEBUG: JSON decode error: {str(e)}")
            return {"error": f"Failed to parse JSON response: {str(e)}"}
        except Exception as e:
            print(f"DEBUG: Unexpected error: {str(e)}")
            return {"error": f"Unexpected error: {str(e)}"}
    
    def extract_contact_data(self, api_response: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Extract and format contact data from Apollo API response
        """
        contacts = []
        
        if 'people' not in api_response:
            print(f"DEBUG: No 'people' key in response")
            return contacts
        
        for person in api_response['people']:
            contact = {
                'first_name': person.get('first_name') or '',
                'last_name': person.get('last_name') or '',
                'name': person.get('name') or '',
                'linkedin_url': person.get('linkedin_url'),
                'email_status': person.get('email_status') or 'unknown',
                'photo_url': person.get('photo_url'),
                'twitter_url': person.get('twitter_url'),
                'github_url': person.get('github_url'),
                'facebook_url': person.get('facebook_url'),
                'headline': person.get('headline') or '',
                'title': person.get('title') or '',
                'organization_name': person.get('organization', {}).get('name', '') if person.get('organization') else '',
                'location': person.get('formatted_address', ''),
                'apollo_id': person.get('id', '')
            }
            
            if not contact['name'] and (contact['first_name'] or contact['last_name']):
                contact['name'] = f"{contact['first_name']} {contact['last_name']}".strip()
            
            contacts.append(contact)
        
        print(f"DEBUG: Extracted {len(contacts)} contacts")
        return contacts

    def _contact_from_search_person(self, person: Dict[str, Any]) -> Dict[str, Any]:
        """Map a single mixed_people/search person token into our ContactResponse shape."""
        return {
            "first_name": person.get("first_name") or "",
            "last_name": person.get("last_name") or "",
            "name": person.get("name") or "",
            "linkedin_url": person.get("linkedin_url"),
            "email": person.get("email"),
            "email_status": person.get("email_status") or "unknown",
            "photo_url": person.get("photo_url"),
            "twitter_url": person.get("twitter_url"),
            "github_url": person.get("github_url"),
            "facebook_url": person.get("facebook_url"),
            "headline": person.get("headline") or "",
            "title": person.get("title") or "",
            "organization_name": person.get("organization", {}).get("name", "")
            if person.get("organization")
            else "",
            "location": person.get("formatted_address", "") or "",
        }

    def _contact_from_enrichment_person(self, person: Dict[str, Any]) -> Dict[str, Any]:
        """Map a single people/match `person` object into our ContactResponse shape."""
        organization = person.get("organization") or {}
        return {
            "first_name": person.get("first_name") or "",
            "last_name": person.get("last_name") or "",
            "name": person.get("name") or "",
            "linkedin_url": person.get("linkedin_url"),
            "email": person.get("email"),
            "email_status": person.get("email_status") or "unknown",
            "photo_url": person.get("photo_url"),
            "twitter_url": person.get("twitter_url"),
            "github_url": person.get("github_url"),
            "facebook_url": person.get("facebook_url"),
            "headline": person.get("headline") or "",
            "title": person.get("title") or "",
            "organization_name": organization.get("name", "") or "",
            "location": person.get("formatted_address", "") or "",
        }

    def enrich_person_by_id(
        self,
        person_id: str,
        run_waterfall_email: bool = False,
        run_waterfall_phone: bool = False,
        reveal_personal_emails: bool = False,
        reveal_phone_number: bool = False,
        webhook_url: Optional[str] = None,
        store: bool = True,
    ) -> Dict[str, Any]:
        """
        Call Apollo `POST /api/v1/people/match` for a single person id.
        Returns the raw enrichment payload (includes top-level `person`).
        """
        params: Dict[str, Any] = {
            "id": person_id,
            "run_waterfall_email": str(bool(run_waterfall_email)).lower(),
            "run_waterfall_phone": str(bool(run_waterfall_phone)).lower(),
            "reveal_personal_emails": str(bool(reveal_personal_emails)).lower(),
            "reveal_phone_number": str(bool(reveal_phone_number)).lower(),
        }
        if reveal_phone_number:
            if not webhook_url:
                return {"error": "webhook_url is required when reveal_phone_number=true"}
            params["webhook_url"] = webhook_url

        try:
            enrich_response = requests.post(
                self.people_match_url,
                headers=self.headers,
                params=params,
                json=None,
            )
            print(f"DEBUG: people/match {person_id} status: {enrich_response.status_code}")
            enrich_response.raise_for_status()
            raw = enrich_response.json()

            if store and isinstance(raw, dict):
                query_text = f"people/match enrichment for id={person_id}"
                query_hash = self.db.save_apollo_request(
                    params,
                    query_text,
                    raw,
                    True,
                    endpoint_path="/api/v1/people/match",
                )
                person_obj = raw.get("person")
                if isinstance(person_obj, dict) and person_obj.get("id"):
                    self.db.save_contact_profiles([person_obj], query_hash)

            return raw
        except requests.exceptions.RequestException as e:
            return {"error": f"Enrichment API request failed: {str(e)}"}
        except json.JSONDecodeError as e:
            return {"error": f"Failed to parse enrichment JSON: {str(e)}"}

    def _build_enrichment_kpis(self, enrichment_response: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert Apollo people/match response into a smaller KPI-friendly payload.
        We keep it best-effort because some fields/dates may be missing.
        """
        person = enrichment_response.get("person") or {}
        employment_history = person.get("employment_history") or []

        current_roles = [h for h in employment_history if h.get("current") is True]
        latest_role = None
        if current_roles:
            latest_role = current_roles[0]
        else:
            # Fallback: choose role with the latest start_date.
            def parse_ym(d):
                if not d or not isinstance(d, str):
                    return None
                # Apollo typically uses YYYY-MM-DD
                try:
                    return d.split("T")[0]
                except Exception:
                    return d

            latest_role = None
            latest_start = None
            for h in employment_history:
                sd = parse_ym(h.get("start_date"))
                if not sd:
                    continue
                # Lexicographic compare works for YYYY-MM-DD.
                if latest_start is None or sd > latest_start:
                    latest_start = sd
                    latest_role = h

        experience_summary = []
        # Keep it short for UI/JSON, but still useful.
        # Sort: current first, then by start_date desc (lexicographic for YYYY-MM-DD).
        def sort_key(h):
            sd = h.get("start_date") or ""
            return (1 if h.get("current") is True else 0, sd)

        sorted_history = sorted(employment_history, key=sort_key, reverse=True)
        for h in sorted_history[:5]:
            experience_summary.append(
                {
                    "title": h.get("title") or "",
                    "organization_name": h.get("organization_name") or "",
                    "start_date": h.get("start_date") or "",
                    "end_date": h.get("end_date") or "",
                    "current": bool(h.get("current")),
                }
            )

        # Very rough duration estimate using earliest start and latest end/current.
        start_dates = [h.get("start_date") for h in employment_history if h.get("start_date")]
        end_dates = [h.get("end_date") for h in employment_history if h.get("end_date")]
        # If there is a current role, treat it as ongoing up to now (best-effort).
        has_current = any(h.get("current") is True for h in employment_history)

        experience_years_estimate = None
        if start_dates:
            earliest_start = min(start_dates)
            latest_end_or_current = None
            if end_dates:
                latest_end_or_current = max(end_dates)
            elif has_current:
                latest_end_or_current = None  # ongoing; we won't compute years precisely

            try:
                # If both are YYYY-MM-DD, lexicographic max/min works, then take years.
                earliest_year = int(str(earliest_start)[:4])
                if latest_end_or_current:
                    latest_year = int(str(latest_end_or_current)[:4])
                    experience_years_estimate = max(0, latest_year - earliest_year)
                elif has_current:
                    # ongoing: estimate to current year
                    import datetime as _dt

                    current_year = _dt.datetime.utcnow().year
                    experience_years_estimate = max(0, current_year - earliest_year)
            except Exception:
                experience_years_estimate = None

        return {
            "name": person.get("name") or "",
            "linkedin_url": person.get("linkedin_url") or "",
            "headline": person.get("headline") or "",
            "title": person.get("title") or "",
            "experience_count": len(employment_history),
            "most_recent_organization": (latest_role or {}).get("organization_name") if latest_role else "",
            "most_recent_title": (latest_role or {}).get("title") if latest_role else "",
            "experience_years_estimate": experience_years_estimate,
            "experience_summary": experience_summary,
        }

    def enrich_first_person(
        self,
        api_response: Dict[str, Any],
        run_waterfall_email: bool = False,
        run_waterfall_phone: bool = False,
        reveal_personal_emails: bool = False,
        reveal_phone_number: bool = False,
        webhook_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Run a second Apollo API call (people/match) for the first person in mixed_people/search.
        Returns a dict with:
          - raw_response: full Apollo response (for terminal printing / debugging)
          - kpis: extracted name/linkedin/experience KPIs (for app usage)
        """
        people = api_response.get("people", [])
        if not people:
            return {"error": "No people found to enrich", "raw_response": None, "kpis": {}}

        first_person = people[0]

        # Prefer Apollo person id for best matching quality.
        identifier_params: Dict[str, Any] = {}
        if first_person.get("id"):
            identifier_params["id"] = first_person["id"]
        elif first_person.get("linkedin_url"):
            identifier_params["linkedin_url"] = first_person["linkedin_url"]
        elif first_person.get("name"):
            identifier_params["name"] = first_person["name"]
        else:
            return {"error": "First person has no usable identifier for people/match", "raw_response": None, "kpis": {}}

        # Apollo people/match uses query params (like your curl example).
        enrichment_query_params: Dict[str, Any] = {
            **identifier_params,
            "run_waterfall_email": str(bool(run_waterfall_email)).lower(),
            "run_waterfall_phone": str(bool(run_waterfall_phone)).lower(),
            "reveal_personal_emails": str(bool(reveal_personal_emails)).lower(),
            "reveal_phone_number": str(bool(reveal_phone_number)).lower(),
        }
        if reveal_phone_number:
            if not webhook_url:
                # Apollo requires webhook_url if reveal_phone_number=true
                return {
                    "error": "webhook_url is required when reveal_phone_number=true",
                    "raw_response": None,
                    "kpis": {},
                }
            enrichment_query_params["webhook_url"] = webhook_url

        try:
            enrich_response = requests.post(
                self.people_match_url,
                headers=self.headers,
                params=enrichment_query_params,
                json=None,
            )
            print(f"DEBUG: Enrichment response status: {enrich_response.status_code}")
            enrich_response.raise_for_status()
            raw = enrich_response.json()

            # Optional: store enrichment response and a simplified contact profile in DB.
            # This uses endpoint_path so the URL reflects /people/match.
            query_text = "people/match enrichment (first person from mixed_people/search)"
            query_hash = self.db.save_apollo_request(
                enrichment_query_params,
                query_text,
                raw,
                True,
                endpoint_path="/api/v1/people/match",
            )

            person_obj = raw.get("person")
            if isinstance(person_obj, dict) and person_obj.get("id"):
                # save_contact_profiles expects a list of person dicts
                self.db.save_contact_profiles([person_obj], query_hash)

            return {"raw_response": raw, "kpis": self._build_enrichment_kpis(raw)}
        except requests.exceptions.RequestException as e:
            return {"error": f"Enrichment API request failed: {str(e)}", "raw_response": None, "kpis": {}}
        except json.JSONDecodeError as e:
            return {"error": f"Failed to parse enrichment JSON: {str(e)}", "raw_response": None, "kpis": {}}

class PromptToFilterConverter:
    def __init__(self):
        self.azure_openai_key = AZURE_OPENAI_KEY
        self.azure_endpoint = AZURE_ENDPOINT
        self.azure_deployment = AZURE_DEPLOYMENT
        self.azure_api_version = AZURE_API_VERSION
    
    def convert_prompt_to_filters(self, prompt: str) -> Dict[str, Any]:
        """
        Convert natural language prompt to Apollo API filters using Azure OpenAI
        """
        try:
            from openai import AzureOpenAI
            
            client = AzureOpenAI(
                api_key=self.azure_openai_key,
                api_version=self.azure_api_version,
                azure_endpoint=self.azure_endpoint
            )
            
            system_message = """
            You are an expert at converting natural language search queries into Apollo.io API filters.
            Convert the user's prompt into appropriate Apollo API parameters.
            
            Available filters from Apollo API documentation:
            - person_titles[]: Job titles (CEO, CTO, Manager, etc.)
            - person_locations[]: Geographic locations
            - contact_email_status[]: Email verification status (verified, unverified, etc.)
            - organization_num_employees_ranges[]: Employee ranges in format "min,max" (e.g., "1,10", "250,500")
            - person_seniorities[]: Seniority levels (owner, founder, c_suite, vp, director, manager, senior, entry, intern)
            - page: Page number (default: 1)
            - per_page: Results per page (default: 100, max: 100)
            
            For organization_num_employees_ranges, use the exact format "min,max" without spaces.
            
            Return ONLY a JSON object with the filter parameters. No explanations.
            
            Example output for "Find verified CEOs in Tunisia at companies with 1-10 employees":
            {
                "person_titles": ["CEO"],
                "person_locations": ["Tunisia"],
                "contact_email_status": ["verified"],
                "organization_num_employees_ranges": ["1,10"],
                "page": 1,
                "per_page": 100
            }
            """
            
            response = client.chat.completions.create(
                model=self.azure_deployment,
                messages=[
                    {"role": "system", "content": system_message},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1
            )
            
            # Parse the JSON response
            filters_json = response.choices[0].message.content.strip()
            print(f"DEBUG: Azure OpenAI raw response: {filters_json}")
            filters = json.loads(filters_json)
            
            # Convert to Apollo API format with array parameters
            apollo_params = {}
            for key, value in filters.items():
                if isinstance(value, list):
                    for i, item in enumerate(value):
                        apollo_params[f"{key}[]"] = item
                else:
                    apollo_params[key] = value
            
            return apollo_params
            
        except ImportError:
            print("DEBUG: Azure OpenAI not available, using fallback")
            return self.fallback_converter(prompt)
        except Exception as e:
            print(f"DEBUG: Error converting prompt: {e}")
            return self.fallback_converter(prompt)
    
    def fallback_converter(self, prompt: str) -> Dict[str, Any]:
        """
        Fallback method for prompt conversion without Azure OpenAI
        """
        # Simple keyword-based conversion
        filters = {
            "page": 1,
            "per_page": 100
        }
        
        prompt_lower = prompt.lower()
        
        # Title detection
        if any(title in prompt_lower for title in ['ceo', 'chief executive officer']):
            filters["person_titles[]"] = "CEO"
        elif any(title in prompt_lower for title in ['cto', 'chief technology officer']):
            filters["person_titles[]"] = "CTO"
        elif any(title in prompt_lower for title in ['cfo', 'chief financial officer']):
            filters["person_titles[]"] = "CFO"
        elif 'manager' in prompt_lower:
            filters["person_titles[]"] = "Manager"
        elif 'director' in prompt_lower:
            filters["person_titles[]"] = "Director"
        elif 'vp' in prompt_lower or 'vice president' in prompt_lower:
            filters["person_titles[]"] = "VP"
        
        # Location detection
        if 'tunisia' in prompt_lower or 'tunisian' in prompt_lower:
            filters["person_locations[]"] = "Tunisia"
        elif 'france' in prompt_lower or 'french' in prompt_lower:
            filters["person_locations[]"] = "France"
        elif 'usa' in prompt_lower or 'united states' in prompt_lower or 'us' in prompt_lower:
            filters["person_locations[]"] = "United States"
        elif 'germany' in prompt_lower or 'german' in prompt_lower:
            filters["person_locations[]"] = "Germany"
        elif 'uk' in prompt_lower or 'united kingdom' in prompt_lower or 'britain' in prompt_lower:
            filters["person_locations[]"] = "United Kingdom"
        
        # Email status
        if 'verified' in prompt_lower:
            filters["contact_email_status[]"] = "verified"
        
        # Employee range detection
        if any(emp in prompt_lower for emp in ['1-10', '1 to 10', 'small company', 'startup']):
            filters["organization_num_employees_ranges[]"] = "1,10"
        elif any(emp in prompt_lower for emp in ['11-50', '11 to 50']):
            filters["organization_num_employees_ranges[]"] = "11,50"
        elif any(emp in prompt_lower for emp in ['51-200', '51 to 200', 'medium company']):
            filters["organization_num_employees_ranges[]"] = "51,200"
        elif any(emp in prompt_lower for emp in ['201-500', '201 to 500']):
            filters["organization_num_employees_ranges[]"] = "201,500"
        elif any(emp in prompt_lower for emp in ['501-1000', '501 to 1000']):
            filters["organization_num_employees_ranges[]"] = "501,1000"
        elif any(emp in prompt_lower for emp in ['1000+', '1001+', 'large company', 'enterprise']):
            filters["organization_num_employees_ranges[]"] = "1001,5000"
        
        # Seniority detection
        if any(seniority in prompt_lower for seniority in ['c-suite', 'c suite', 'executive', 'senior executive']):
            filters["person_seniorities[]"] = "c_suite"
        elif 'founder' in prompt_lower:
            filters["person_seniorities[]"] = "founder"
        elif 'owner' in prompt_lower:
            filters["person_seniorities[]"] = "owner"
        elif 'vp' in prompt_lower or 'vice president' in prompt_lower:
            filters["person_seniorities[]"] = "vp"
        elif 'director' in prompt_lower:
            filters["person_seniorities[]"] = "director"
        elif 'manager' in prompt_lower:
            filters["person_seniorities[]"] = "manager"
        elif 'senior' in prompt_lower:
            filters["person_seniorities[]"] = "senior"
        
        return filters

class ApolloSearchService:
    def __init__(self, api_key: str = None):
        self.api_client = ApolloAPIClient(api_key)
        self.filter_converter = PromptToFilterConverter()
    
    def search_with_prompt(self, prompt: str) -> Dict[str, Any]:
        """
        Main method: Take a prompt, convert to filters, search Apollo, return formatted contacts
        """
        print(f"DEBUG: Starting search for prompt: '{prompt}'")

        # Convert prompt to Apollo filters
        filters = self.filter_converter.convert_prompt_to_filters(prompt)
        print(f"DEBUG: Converted filters: {filters}")

        # Search Apollo API (with intelligent database lookup)
        api_response = self.api_client.search_people(filters, prompt)

        # Check for errors
        if "error" in api_response:
            return {
                "success": False,
                "query": prompt,
                "filters_used": filters,
                "pagination": {
                    "page": 1,
                    "per_page": 100,
                    "total_entries": 0,
                    "total_pages": 0,
                },
                "contacts": [],
                "error": api_response["error"],
            }

        people = api_response.get("people", []) or []
        max_candidates = 100  # keep your existing behavior cap
        limited_people = people[:max_candidates]

        contacts_per_page = 100
        page_people = limited_people[:contacts_per_page]

        total_entries = len(limited_people)
        total_pages = max(1, (total_entries + contacts_per_page - 1) // contacts_per_page)

        # Enrich each contact on the current page using people/match + the Apollo person id.
        contacts: List[Dict[str, Any]] = []
        for p in page_people:
            pid = p.get("id")
            if not pid:
                contacts.append(self.api_client._contact_from_search_person(p))
                continue

            enrich_raw = self.api_client.enrich_person_by_id(
                pid,
                run_waterfall_email=False,
                run_waterfall_phone=False,
                reveal_personal_emails=True,
                reveal_phone_number=False,
                store=True,
            )

            if isinstance(enrich_raw, dict) and enrich_raw.get("person"):
                contacts.append(self.api_client._contact_from_enrichment_person(enrich_raw["person"]))
            else:
                # Fallback: use search token values if enrichment failed.
                contacts.append(self.api_client._contact_from_search_person(p))

        return {
            "success": True,
            "query": prompt,
            "filters_used": filters,
            "pagination": {
                "page": 1,
                "per_page": contacts_per_page,
                "total_entries": total_entries,
                "total_pages": total_pages,
            },
            "contacts": contacts,
            "error": None,
        }

def search_apollo_contacts(prompt: str, api_key: str = None) -> Dict[str, Any]:
    """
    One-line function to search Apollo contacts using natural language
    """
    service = ApolloSearchService(api_key)
    return service.search_with_prompt(prompt)