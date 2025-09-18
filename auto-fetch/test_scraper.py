#!/usr/bin/env python3
"""
Test script to verify web scraper functionality
Run this to test if your scraper can fetch real-time data
"""

import sys
import time
import requests
from pymongo import MongoClient
from dotenv import load_dotenv
import os

load_dotenv()

# Configuration
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "troubleshooter")
COLLECTION = os.getenv("COLLECTION", "articles")

def test_database_connection():
    """Test MongoDB connection"""
    print("1. Testing Database Connection...")
    try:
        client = MongoClient(MONGO_URI)
        db = client[DB_NAME]
        collection = db[COLLECTION]
        
        # Test connection
        client.admin.command('ping')
        print("   ✅ Database connection successful")
        
        # Check existing documents
        count = collection.count_documents({})
        print(f"   📊 Found {count} existing documents")
        
        return True
    except Exception as e:
        print(f"   ❌ Database connection failed: {e}")
        return False

def test_web_scraping():
    """Test web scraping functionality"""
    print("\n2. Testing Web Scraping...")
    
    try:
        from robust_web_scraper import scrape_realtime_solutions
        
        # Test with a simple query
        test_query = "laptop overheating"
        print(f"   🔍 Testing scraping for: '{test_query}'")
        
        solutions = scrape_realtime_solutions(test_query)
        
        if solutions:
            print(f"   ✅ Scraping successful! Found {len(solutions)} solutions")
            for i, sol in enumerate(solutions[:2]):
                print(f"      Solution {i+1}: {sol['solution'][:50]}...")
                print(f"      Steps: {len(sol.get('steps', []))}")
                print(f"      Confidence: {sol.get('confidence', 0):.2f}")
            return True
        else:
            print("   ⚠️  Scraping returned no results")
            return False
            
    except ImportError as e:
        print(f"   ❌ Cannot import scraper: {e}")
        print("   💡 Make sure robust_web_scraper.py is in the same directory")
        return False
    except Exception as e:
        print(f"   ❌ Scraping failed: {e}")
        return False

def test_api_endpoints():
    """Test API endpoints"""
    print("\n3. Testing API Endpoints...")
    
    # Test if server is running
    try:
        response = requests.get("http://localhost:8000/", timeout=5)
        if response.status_code == 200:
            print("   ✅ API server is running")
        else:
            print(f"   ⚠️  API server responded with status {response.status_code}")
    except requests.exceptions.ConnectionError:
        print("   ❌ API server is not running")
        print("   💡 Start the server with: python main.py")
        return False
    except Exception as e:
        print(f"   ❌ API test failed: {e}")
        return False
    
    # Test search endpoint
    try:
        response = requests.get("http://localhost:8000/search?q=car+battery+dead", timeout=10)
        data = response.json()
        print(f"   📊 Search endpoint: {len(data.get('results', []))} results found")
    except Exception as e:
        print(f"   ⚠️  Search endpoint test failed: {e}")
    
    # Test real-time search endpoint
    try:
        print("   🔍 Testing real-time search endpoint...")
        response = requests.get("http://localhost:8000/search-realtime?q=phone+battery+drain", timeout=30)
        data = response.json()
        print(f"   📊 Real-time search: {len(data.get('results', []))} results")
        if data.get('scraped'):
            print("   ✅ Real-time scraping was triggered")
        else:
            print("   📚 Used existing database results")
    except Exception as e:
        print(f"   ⚠️  Real-time search test failed: {e}")
    
    return True

def test_individual_url():
    """Test scraping a specific URL"""
    print("\n4. Testing Individual URL Scraping...")
    
    try:
        from robust_web_scraper import RobustWebScraper
        
        scraper = RobustWebScraper()
        test_url = "https://www.wikihow.com/Fix-a-Computer-That-Turns-On-but-Displays-Nothing"
        
        print(f"   🌐 Testing URL: {test_url}")
        
        # Fetch content
        html = scraper.get_page_content(test_url)
        if html:
            print("   ✅ Successfully fetched page content")
            
            # Extract content
            extracted = scraper.extract_structured_content(html, test_url)
            if extracted.get("content"):
                print(f"   📝 Extracted {len(extracted['content'])} characters of content")
                print(f"   📋 Found {len(extracted.get('steps', []))} steps")
                
                # Test relevance checking
                is_relevant = scraper.is_content_relevant(extracted["content"], "computer not displaying")
                print(f"   🎯 Content relevance: {'Yes' if is_relevant else 'No'}")
                
                return True
            else:
                print("   ⚠️  No content extracted")
                return False
        else:
            print("   ❌ Failed to fetch page content")
            return False
            
    except Exception as e:
        print(f"   ❌ URL scraping test failed: {e}")
        return False

def run_comprehensive_test():
    """Run all tests"""
    print("🧪 COMPREHENSIVE WEB SCRAPER TEST")
    print("=" * 50)
    
    results = []
    
    # Test 1: Database
    results.append(test_database_connection())
    
    # Test 2: Web Scraping
    results.append(test_web_scraping())
    
    # Test 3: API
    results.append(test_api_endpoints())
    
    # Test 4: Individual URL
    results.append(test_individual_url())
    
    # Summary
    print("\n" + "=" * 50)
    print("📊 TEST SUMMARY")
    print("=" * 50)
    
    passed = sum(results)
    total = len(results)
    
    print(f"Tests passed: {passed}/{total}")
    
    if passed == total:
        print("🎉 All tests passed! Your scraper is working correctly.")
    elif passed >= 2:
        print("⚠️  Most tests passed. Check the failing components.")
    else:
        print("❌ Multiple tests failed. Check your setup.")
    
    print("\n💡 TROUBLESHOOTING TIPS:")
    print("- Make sure MongoDB is running")
    print("- Check your .env file has correct MONGO_URI")
    print("- Ensure all dependencies are installed: pip install -r requirements.txt")
    print("- For API tests, start the server: python main.py")
    print("- Check internet connection for web scraping tests")

if __name__ == "__main__":
    run_comprehensive_test()