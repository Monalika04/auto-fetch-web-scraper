import os
import pickle
import logging
from pymongo import MongoClient
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
import numpy as np
from dotenv import load_dotenv

load_dotenv()

# Configuration
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "troubleshooter")
COLLECTION_NAME = os.getenv("COLLECTION", "articles")
MODEL_DIR = "models"

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def ensure_model_directory():
    """Create models directory if it doesn't exist"""
    if not os.path.exists(MODEL_DIR):
        os.makedirs(MODEL_DIR)
        logger.info(f"Created {MODEL_DIR} directory")

def fetch_documents_from_db():
    """Fetch all documents from MongoDB"""
    try:
        client = MongoClient(MONGO_URI)
        db = client[DB_NAME]
        collection = db[COLLECTION_NAME]

        logger.info("Connecting to MongoDB...")
        
        # Test connection
        client.admin.command('ping')
        logger.info("MongoDB connection successful")

        # Fetch documents with content
        logger.info("Fetching documents from MongoDB...")
        cursor = collection.find(
            {"content": {"$exists": True, "$ne": ""}}, 
            {"_id": 1, "content": 1, "title": 1, "problem": 1, "solution": 1}
        )
        
        documents = list(cursor)
        client.close()
        
        if not documents:
            logger.warning("No documents found in MongoDB collection!")
            return [], [], []

        logger.info(f"Found {len(documents)} documents to index")
        
        # Extract data for indexing
        ids = [str(doc["_id"]) for doc in documents]
        
        # Combine multiple fields for better search
        texts = []
        for doc in documents:
            combined_text = ""
            
            # Add title if available
            if doc.get("title"):
                combined_text += doc["title"] + " "
            
            # Add problem if available
            if doc.get("problem"):
                combined_text += doc["problem"] + " "
            
            # Add solution if available
            if doc.get("solution"):
                combined_text += doc["solution"] + " "
            
            # Add main content
            combined_text += doc.get("content", "")
            
            texts.append(combined_text.strip())

        return ids, texts, documents

    except Exception as e:
        logger.error(f"Error fetching documents from MongoDB: {e}")
        return [], [], []

def build_tfidf_index(texts):
    """Build TF-IDF index from texts"""
    logger.info("Building TF-IDF index...")
    
    try:
        # Configure TF-IDF vectorizer for better troubleshooting search
        vectorizer = TfidfVectorizer(
            stop_words='english',
            max_features=10000,
            ngram_range=(1, 3),  # Include phrases up to 3 words
            min_df=1,            # Include terms that appear at least once
            max_df=0.9,          # Ignore terms that appear in >90% of documents
            lowercase=True,
            token_pattern=r'\b[a-zA-Z][a-zA-Z0-9]*\b',  # Include alphanumeric tokens
            sublinear_tf=True    # Use log scaling for term frequency
        )
        
        # Fit and transform the texts
        tfidf_matrix = vectorizer.fit_transform(texts)
        
        logger.info(f"TF-IDF matrix shape: {tfidf_matrix.shape}")
        logger.info(f"Vocabulary size: {len(vectorizer.vocabulary_)}")
        
        return vectorizer, tfidf_matrix
        
    except Exception as e:
        logger.error(f"Error building TF-IDF index: {e}")
        return None, None

def save_models(vectorizer, tfidf_matrix, doc_ids):
    """Save trained models and document IDs to disk"""
    try:
        ensure_model_directory()
        
        # Save TF-IDF vectorizer
        vectorizer_path = os.path.join(MODEL_DIR, "tfidf_vectorizer.pkl")
        with open(vectorizer_path, "wb") as f:
            pickle.dump(vectorizer, f)
        logger.info(f"Saved TF-IDF vectorizer to {vectorizer_path}")
        
        # Save TF-IDF matrix
        matrix_path = os.path.join(MODEL_DIR, "tfidf_matrix.pkl")
        with open(matrix_path, "wb") as f:
            pickle.dump(tfidf_matrix, f)
        logger.info(f"Saved TF-IDF matrix to {matrix_path}")
        
        # Save document IDs
        ids_path = os.path.join(MODEL_DIR, "doc_ids.pkl")
        with open(ids_path, "wb") as f:
            pickle.dump(doc_ids, f)
        logger.info(f"Saved document IDs to {ids_path}")
        
        return True
        
    except Exception as e:
        logger.error(f"Error saving models: {e}")
        return False

def load_models():
    """Load saved models for testing"""
    try:
        vectorizer_path = os.path.join(MODEL_DIR, "tfidf_vectorizer.pkl")
        matrix_path = os.path.join(MODEL_DIR, "tfidf_matrix.pkl")
        ids_path = os.path.join(MODEL_DIR, "doc_ids.pkl")
        
        with open(vectorizer_path, "rb") as f:
            vectorizer = pickle.load(f)
        
        with open(matrix_path, "rb") as f:
            tfidf_matrix = pickle.load(f)
        
        with open(ids_path, "rb") as f:
            doc_ids = pickle.load(f)
        
        return vectorizer, tfidf_matrix, doc_ids
        
    except Exception as e:
        logger.error(f"Error loading models: {e}")
        return None, None, None

def test_search(vectorizer, tfidf_matrix, doc_ids, query="laptop overheating", top_k=3):
    """Test the search functionality"""
    try:
        logger.info(f"Testing search with query: '{query}'")
        
        # Transform query
        query_vec = vectorizer.transform([query])
        
        # Calculate similarities
        similarities = linear_kernel(query_vec, tfidf_matrix).flatten()
        
        # Get top results
        top_indices = similarities.argsort()[::-1][:top_k]
        
        logger.info("Top search results:")
        for i, idx in enumerate(top_indices):
            score = similarities[idx]
            doc_id = doc_ids[idx]
            logger.info(f"  {i+1}. Document ID: {doc_id}, Score: {score:.4f}")
            
        return True
        
    except Exception as e:
        logger.error(f"Error testing search: {e}")
        return False

def build_index():
    """Main function to build search index"""
    logger.info("Starting index building process...")
    
    try:
        # Step 1: Fetch documents
        doc_ids, texts, documents = fetch_documents_from_db()
        
        if not texts:
            logger.error("No documents to index!")
            return False
        
        # Step 2: Build TF-IDF index
        vectorizer, tfidf_matrix = build_tfidf_index(texts)
        
        if vectorizer is None or tfidf_matrix is None:
            logger.error("Failed to build TF-IDF index!")
            return False
        
        # Step 3: Save models
        success = save_models(vectorizer, tfidf_matrix, doc_ids)
        
        if not success:
            logger.error("Failed to save models!")
            return False
        
        # Step 4: Test the index
        logger.info("Testing the built index...")
        test_success = test_search(vectorizer, tfidf_matrix, doc_ids)
        
        if test_success:
            logger.info("Index building completed successfully!")
            logger.info(f"Indexed {len(documents)} documents")
            logger.info(f"TF-IDF matrix dimensions: {tfidf_matrix.shape}")
            return True
        else:
            logger.error("Index test failed!")
            return False
            
    except Exception as e:
        logger.error(f"Error in build_index: {e}")
        return False

def rebuild_index():
    """Rebuild index - alias for build_index for compatibility"""
    return build_index()

def get_index_stats():
    """Get statistics about the current index"""
    try:
        vectorizer, tfidf_matrix, doc_ids = load_models()
        
        if vectorizer is None:
            return {"error": "No index found"}
        
        return {
            "total_documents": len(doc_ids),
            "vocabulary_size": len(vectorizer.vocabulary_),
            "matrix_shape": tfidf_matrix.shape,
            "matrix_density": tfidf_matrix.nnz / (tfidf_matrix.shape[0] * tfidf_matrix.shape[1]),
            "model_files": [
                os.path.join(MODEL_DIR, "tfidf_vectorizer.pkl"),
                os.path.join(MODEL_DIR, "tfidf_matrix.pkl"),
                os.path.join(MODEL_DIR, "doc_ids.pkl")
            ]
        }
        
    except Exception as e:
        return {"error": str(e)}

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        if sys.argv[1] == "test":
            # Test mode
            logger.info("Running in test mode...")
            vectorizer, tfidf_matrix, doc_ids = load_models()
            if vectorizer:
                test_queries = [
                    "laptop overheating",
                    "car battery dead", 
                    "phone charging slowly",
                    "wifi connection drops"
                ]
                
                for query in test_queries:
                    test_search(vectorizer, tfidf_matrix, doc_ids, query)
                    print()
            else:
                logger.error("No models found! Run without 'test' argument first.")
                
        elif sys.argv[1] == "stats":
            # Show statistics
            stats = get_index_stats()
            print("Index Statistics:")
            print("================")
            for key, value in stats.items():
                print(f"{key}: {value}")
    else:
        # Build index
        success = build_index()
        if success:
            print("\n" + "="*50)
            print("INDEX BUILD SUCCESSFUL!")
            print("="*50)
            print("Your search index is ready to use.")
            print("You can now start the API server with: python main.py")
        else:
            print("\n" + "="*50)
            print("INDEX BUILD FAILED!")
            print("="*50)
            print("Check the logs above for error details.")
            sys.exit(1)