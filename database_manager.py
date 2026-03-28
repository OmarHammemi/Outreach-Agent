import hashlib
import json
from urllib.parse import urlencode
from sqlalchemy import create_engine, and_
from sqlalchemy.orm import sessionmaker
from models import Base, ApolloRequest, ContactProfile
from datetime import datetime
from typing import Dict, List, Any, Optional

class DatabaseManager:
    def __init__(self, db_path="sqlite:///apollo_database.db"):
        self.engine = create_engine(db_path)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
    
    def generate_query_hash(self, params: Dict[str, Any]) -> str:
        """Generate SHA256 hash of query parameters"""
        clean_params = params.copy()
        if 'api_key' in clean_params:
            del clean_params['api_key']
        
        sorted_params = json.dumps(clean_params, sort_keys=True)
        return hashlib.sha256(sorted_params.encode()).hexdigest()
    
    def get_existing_request(self, params: Dict[str, Any]) -> Optional[ApolloRequest]:
        """Check if we already have data for these exact parameters"""
        query_hash = self.generate_query_hash(params)
        
        session = self.Session()
        try:
            existing_request = session.query(ApolloRequest).filter_by(
                query_hash=query_hash
            ).first()
            return existing_request
        finally:
            session.close()
    
    def save_apollo_request(
        self,
        params: Dict[str, Any],
        query_text: str,
        response_data: Dict[str, Any],
        api_called: bool = True,
        endpoint_path: str = "/api/v1/mixed_people/search"
    ) -> str:
        """Save Apollo API request and response to database"""
        query_hash = self.generate_query_hash(params)
        
        session = self.Session()
        try:
            # Check if already exists
            existing_request = session.query(ApolloRequest).filter_by(
                query_hash=query_hash
            ).first()
            
            if existing_request:
                # Update existing record
                existing_request.response_data = response_data
                existing_request.contact_count = len(response_data.get('people', []))
                existing_request.last_accessed = datetime.utcnow()
                existing_request.api_called = api_called
            else:
                # Create new record
                endpoint_path = endpoint_path if endpoint_path.startswith("/") else f"/{endpoint_path}"
                apollo_request = ApolloRequest(
                    query_hash=query_hash,
                    query_params=params,
                    natural_language_query=query_text,
                    apollo_url=f"https://api.apollo.io{endpoint_path}?{urlencode(params, doseq=True)}",
                    response_data=response_data,
                    contact_count=len(response_data.get('people', [])),
                    api_called=api_called,
                    created_at=datetime.utcnow(),
                    last_accessed=datetime.utcnow()
                )
                session.add(apollo_request)
            
            session.commit()
            return query_hash
            
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def save_contact_profiles(self, people_data: List[Dict[str, Any]], query_hash: str):
        """Save contact profiles to database and link to search query"""
        session = self.Session()
        try:
            for person in people_data:
                apollo_id = person.get('id')
                if not apollo_id:
                    continue
                
                # Check if contact already exists
                existing_contact = session.query(ContactProfile).filter_by(
                    apollo_id=apollo_id
                ).first()
                
                if existing_contact:
                    # Update existing contact
                    existing_contact.first_name = person.get('first_name') or ''
                    existing_contact.last_name = person.get('last_name') or ''
                    existing_contact.name = person.get('name') or ''
                    existing_contact.linkedin_url = person.get('linkedin_url')
                    existing_contact.email_status = person.get('email_status') or 'unknown'
                    existing_contact.photo_url = person.get('photo_url')
                    existing_contact.twitter_url = person.get('twitter_url')
                    existing_contact.github_url = person.get('github_url')
                    existing_contact.facebook_url = person.get('facebook_url')
                    existing_contact.headline = person.get('headline') or ''
                    existing_contact.title = person.get('title') or ''
                    existing_contact.organization_name = person.get('organization', {}).get('name', '') if person.get('organization') else ''
                    existing_contact.location = person.get('formatted_address', '')
                    existing_contact.raw_data = person
                    existing_contact.updated_at = datetime.utcnow()
                    
                    # Add query_hash to search_queries if not already there
                    search_queries = existing_contact.search_queries or []
                    if query_hash not in search_queries:
                        search_queries.append(query_hash)
                        existing_contact.search_queries = search_queries
                else:
                    # Create new contact
                    contact = ContactProfile(
                        apollo_id=apollo_id,
                        first_name=person.get('first_name') or '',
                        last_name=person.get('last_name') or '',
                        name=person.get('name') or '',
                        linkedin_url=person.get('linkedin_url'),
                        email_status=person.get('email_status') or 'unknown',
                        photo_url=person.get('photo_url'),
                        twitter_url=person.get('twitter_url'),
                        github_url=person.get('github_url'),
                        facebook_url=person.get('facebook_url'),
                        headline=person.get('headline') or '',
                        title=person.get('title') or '',
                        organization_name=person.get('organization', {}).get('name', '') if person.get('organization') else '',
                        location=person.get('formatted_address', ''),
                        raw_data=person,
                        search_queries=[query_hash],
                        created_at=datetime.utcnow(),
                        updated_at=datetime.utcnow()
                    )
                    session.add(contact)
            
            session.commit()
            
        except Exception as e:
            session.rollback()
            raise e
        finally:
            session.close()
    
    def get_search_history(self, limit: int = 50) -> List[ApolloRequest]:
        """Get search history"""
        session = self.Session()
        try:
            return session.query(ApolloRequest).order_by(
                ApolloRequest.last_accessed.desc()
            ).limit(limit).all()
        finally:
            session.close()
    
    def get_contacts_by_query(self, query_hash: str) -> List[ContactProfile]:
        """Get all contacts found by a specific search query"""
        session = self.Session()
        try:
            return session.query(ContactProfile).filter(
                ContactProfile.search_queries.contains([query_hash])
            ).all()
        finally:
            session.close()
    
    def get_all_contacts(self, limit: int = 1000) -> List[ContactProfile]:
        """Get all contacts in database"""
        session = self.Session()
        try:
            return session.query(ContactProfile).order_by(
                ContactProfile.updated_at.desc()
            ).limit(limit).all()
        finally:
            session.close()