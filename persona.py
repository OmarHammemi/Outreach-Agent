import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "api:app",  # Pass as import string instead of object
        host="0.0.0.0", 
        port=8003,
        reload=True,
        log_level="info"
    )