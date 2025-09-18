import os
import pickle
import numpy as np
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient
from sklearn.metrics.pairwise import linear_kernel
from dotenv import load_dotenv
from bson import ObjectId
import logging
from pydantic import BaseModel
import asyncio
from typing import List, Dict

# Import the robust scraper
from robust_web_scraper import scrape_realtime_solutions

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Troubleshooter NLP Service")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# MongoDB setup
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = "troubleshooter"
COLLECTION = "articles"

client = MongoClient(MONGO_URI)
db = client[DB_NAME]
articles = db[COLLECTION]

# Model paths
MODEL_DIR = os.path.join(os.path.dirname(__file__), "models")
VECTOR_PATH = os.path.join(MODEL_DIR, "tfidf_vectorizer.pkl")
TFIDF_PATH = os.path.join(MODEL_DIR, "tfidf_matrix.pkl")
IDS_PATH = os.path.join(MODEL_DIR, "doc_ids.pkl")

# Global variables for models
vectorizer, tfidf_matrix, doc_ids = None, None, None

def load_models():
    """Load TF-IDF models and document IDs"""
    global vectorizer, tfidf_matrix, doc_ids
    try:
        if vectorizer is None:
            with open(VECTOR_PATH, "rb") as f:
                vectorizer = pickle.load(f)
        if tfidf_matrix is None:
            with open(TFIDF_PATH, "rb") as f:
                tfidf_matrix = pickle.load(f)
        if doc_ids is None:
            with open(IDS_PATH, "rb") as f:
                doc_ids = pickle.load(f)
        logger.info("Models loaded successfully")
    except Exception as e:
        logger.error(f"Error loading models: {e}")
        raise

def rebuild_index():
    """Rebuild TF-IDF index after new data is added"""
    try:
        logger.info("Rebuilding search index...")
        from indexer import build_index
        build_index()
        
        # Clear cached models to force reload
        global vectorizer, tfidf_matrix, doc_ids
        vectorizer, tfidf_matrix, doc_ids = None, None, None
        
        logger.info("Index rebuilt successfully")
        return True
    except Exception as e:
        logger.error(f"Index rebuild failed: {e}")
        return False

class SearchQuery(BaseModel):
    q: str

@app.get("/")
def root():
    """Root endpoint"""
    return {"message": "Troubleshooter Backend API is running!", "status": "active"}

@app.get("/search")
def search(
    q: str = Query(..., min_length=1, description="Search query"),
    top_k: int = Query(8, description="Number of results to return"),
    min_score: float = Query(0.05, description="Minimum similarity score"),
):
    """Search for troubleshooting solutions in existing database"""
    try:
        load_models()

        # Transform query to TF-IDF vector
        q_vec = vectorizer.transform([q])

        # Calculate similarity scores
        sims = linear_kernel(q_vec, tfidf_matrix).flatten()

        if np.all(sims == 0):
            return {"results": [], "query": q, "message": "No matches found"}

        # Get top results
        top_idx = sims.argsort()[::-1][:top_k]
        results = []

        for idx in top_idx:
            score = float(sims[idx])
            if score < min_score:
                continue

            doc_id = doc_ids[idx]

            try:
                doc = articles.find_one({"_id": ObjectId(doc_id)})
                if not doc:
                    logger.warning(f"Document not found for ID: {doc_id}")
                    continue

                results.append({
                    "id": str(doc["_id"]),
                    "title": doc.get("title", "No title"),
                    "url": doc.get("url", ""),
                    "problem": doc.get("problem", ""),
                    "solution": doc.get("solution", ""),
                    "snippet": doc.get("solution", "")[:200] + "..." if doc.get("solution") else "",
                    "steps": doc.get("steps", []),
                    "score": round(score, 3),
                    "source": doc.get("source", "unknown"),
                })

            except Exception as e:
                logger.error(f"Error processing document {doc_id}: {e}")
                continue

        return {
            "results": results,
            "query": q,
            "total_results": len(results),
            "max_score": round(float(np.max(sims)), 3) if len(results) > 0 else 0,
        }

    except Exception as e:
        logger.error(f"Search error: {e}")
        return {"results": [], "error": str(e), "query": q}

@app.get("/search-realtime")
async def search_realtime(
    q: str = Query(..., min_length=1, description="Search query"),
    force_scrape: bool = Query(False, description="Force web scraping even if results exist")
):
    """Search with real-time web scraping capability"""
    try:
        # First, check existing database unless force_scrape is True
        if not force_scrape:
            logger.info(f"Checking existing database for: {q}")
            existing_results = search(q, top_k=5, min_score=0.1)
            
            if existing_results["results"] and len(existing_results["results"]) >= 2:
                logger.info(f"Found {len(existing_results['results'])} existing results")
                return {
                    **existing_results,
                    "source": "database",
                    "scraped": False
                }
        
        # No good existing results or force_scrape=True, perform real-time scraping
        logger.info(f"Performing real-time web scraping for: {q}")
        
        try:
            # Run scraping in background
            scraped_solutions = await asyncio.get_event_loop().run_in_executor(
                None, scrape_realtime_solutions, q
            )
            
            if scraped_solutions:
                logger.info(f"Scraped {len(scraped_solutions)} new solutions")
                
                # Rebuild index with new data
                if rebuild_index():
                    # Search again with updated index
                    load_models()
                    updated_results = search(q, top_k=8, min_score=0.05)
                    
                    return {
                        **updated_results,
                        "source": "realtime_scraping",
                        "scraped": True,
                        "new_solutions": len(scraped_solutions)
                    }
                else:
                    # Return scraped data directly if index rebuild fails
                    formatted_results = []
                    for sol in scraped_solutions[:8]:
                        formatted_results.append({
                            "id": f"scraped_{hash(sol['url'])}",
                            "title": sol.get("title", "Troubleshooting Solution"),
                            "url": sol["url"],
                            "problem": sol["problem"],
                            "solution": sol["solution"],
                            "snippet": sol["solution"][:200] + "...",
                            "steps": sol.get("steps", []),
                            "score": sol.get("confidence", 0.5),
                            "source": sol.get("source", "web")
                        })
                    
                    return {
                        "results": formatted_results,
                        "query": q,
                        "total_results": len(formatted_results),
                        "source": "realtime_scraping",
                        "scraped": True,
                        "message": "Index rebuild failed, showing direct scraping results"
                    }
            else:
                logger.warning(f"No solutions found through scraping for: {q}")
                # Return any existing results as fallback
                fallback_results = search(q, top_k=8, min_score=0.01)
                return {
                    **fallback_results,
                    "source": "database_fallback", 
                    "scraped": False,
                    "message": "No new solutions found, showing existing results"
                }
                
        except Exception as scrape_error:
            logger.error(f"Scraping failed: {scrape_error}")
            # Return existing results as fallback
            fallback_results = search(q, top_k=8, min_score=0.01)
            return {
                **fallback_results,
                "source": "database_fallback",
                "scraped": False,
                "error": f"Scraping failed: {str(scrape_error)}"
            }
            
    except Exception as e:
        logger.error(f"Real-time search error: {e}")
        return {
            "results": [],
            "error": str(e),
            "query": q,
            "source": "error"
        }

@app.get("/search-and-scrape")
async def search_and_scrape(q: str = Query(..., min_length=1)):
    """Legacy endpoint - redirects to search-realtime"""
    return await search_realtime(q, force_scrape=False)

@app.post("/scrape-manual")
async def scrape_manual(query: SearchQuery):
    """Manually trigger scraping for a specific query"""
    try:
        logger.info(f"Manual scraping triggered for: {query.q}")
        
        scraped_solutions = await asyncio.get_event_loop().run_in_executor(
            None, scrape_realtime_solutions, query.q
        )
        
        if scraped_solutions:
            rebuild_index()
            return {
                "message": f"Successfully scraped {len(scraped_solutions)} solutions",
                "query": query.q,
                "solutions_found": len(scraped_solutions),
                "status": "success"
            }
        else:
            return {
                "message": "No solutions found through scraping",
                "query": query.q,
                "solutions_found": 0,
                "status": "no_results"
            }
            
    except Exception as e:
        logger.error(f"Manual scraping error: {e}")
        return {
            "error": str(e),
            "query": query.q,
            "status": "error"
        }

@app.get("/stats")
def get_stats():
    """Get database statistics"""
    try:
        total_docs = articles.count_documents({})
        scraped_docs = articles.count_documents({"is_realtime": True})
        recent_docs = articles.count_documents({"fetched_at": {"$gte": time.time() - 86400}})  # Last 24 hours

        return {
            "total_documents": total_docs,
            "scraped_documents": scraped_docs, 
            "recent_documents": recent_docs,
            "database": DB_NAME,
            "collection": COLLECTION,
        }
    except Exception as e:
        return {"error": str(e)}

@app.get("/health")
def health_check():
    """Health check endpoint"""
    try:
        client.admin.command("ping")  # Test MongoDB connection
        load_models()  # Test model loading

        return {
            "status": "healthy",
            "database": "connected",
            "models": "loaded",
            "scraper": "available"
        }
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}

@app.get("/clear-cache")
def clear_cache():
    """Clear loaded models cache"""
    global vectorizer, tfidf_matrix, doc_ids
    vectorizer, tfidf_matrix, doc_ids = None, None, None
    return {"message": "Model cache cleared", "status": "success"}

# Error handlers
@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    logger.error(f"Unhandled exception: {exc}")
    return {"error": "Internal server error", "details": str(exc)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)