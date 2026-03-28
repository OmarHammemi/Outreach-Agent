# models.py
from sqlalchemy import create_engine, Column, String, Integer, JSON, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import hashlib
import json

Base = declarative_base()

class SearchQuery(Base):
    __tablename__ = "search_queries"
    
    id = Column(Integer, primary_key=True, index=True)
    query_hash = Column(String(64), unique=True, index=True)
    query_params = Column(JSON)
    apollo_response = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __init__(self, query_params, apollo_response):
        self.query_params = query_params
        self.apollo_response = apollo_response
        self.query_hash = self.generate_query_hash(query_params)
    
    @staticmethod
    def generate_query_hash(query_params):
        """Generate unique hash for query parameters"""
        # Sort and stringify the query params
        sorted_params = {}
        for key in sorted(query_params.keys()):
            value = query_params[key]
            if isinstance(value, list):
                sorted_params[key] = sorted(value)
            else:
                sorted_params[key] = value
        
        query_string = json.dumps(sorted_params, sort_keys=True)
        return hashlib.sha256(query_string.encode()).hexdigest()

class ApolloRequest(Base):
    __tablename__ = "apollo_requests"
    
    id = Column(Integer, primary_key=True, index=True)
    query_hash = Column(String(64), unique=True, index=True)
    query_params = Column(JSON)
    natural_language_query = Column(String)
    apollo_url = Column(String)
    response_data = Column(JSON)
    contact_count = Column(Integer, default=0)
    api_called = Column(Integer, default=0)  # 0 = False, 1 = True
    created_at = Column(DateTime, default=datetime.utcnow)
    last_accessed = Column(DateTime, default=datetime.utcnow)
    
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)

class ContactProfile(Base):
    __tablename__ = "contact_profiles"
    
    id = Column(Integer, primary_key=True, index=True)
    apollo_id = Column(String, unique=True, index=True)
    first_name = Column(String)
    last_name = Column(String)
    name = Column(String)
    linkedin_url = Column(String)
    email_status = Column(String)
    photo_url = Column(String)
    twitter_url = Column(String)
    github_url = Column(String)
    facebook_url = Column(String)
    headline = Column(Text)
    title = Column(String)
    organization_name = Column(String)
    location = Column(String)
    raw_data = Column(JSON)
    search_queries = Column(JSON)  # List of query hashes
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)

# Database setup - using relative path
SQLALCHEMY_DATABASE_URL = "sqlite:///./apollo_cache.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
Base.metadata.create_all(bind=engine)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)