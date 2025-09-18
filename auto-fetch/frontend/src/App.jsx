import { useState } from 'react'

export default function App() {
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(false)
  const [searchInfo, setSearchInfo] = useState(null)

  async function doSearch(e) {
    e && e.preventDefault()
    if (!q) return
    
    setLoading(true)
    setSearchInfo(null)
    
    try {
      // Try real-time search endpoint
      const searchUrl = `http://localhost:8000/search-realtime?q=${encodeURIComponent(q)}`
      console.log("Real-time searching:", searchUrl)
      
      const res = await fetch(searchUrl)
      const data = await res.json()
      console.log("Search results:", data)
      
      setResults(data.results || [])
      setSearchInfo({
        source: data.source,
        scraped: data.scraped,
        newSolutions: data.new_solutions,
        message: data.message
      })
      
    } catch (err) {
      console.error("Search error:", err)
      setResults([])
      setSearchInfo({ 
        source: 'error', 
        message: 'Search failed. Please try again.' 
      })
    } finally {
      setLoading(false)
    }
  }

  const formatSolution = (text) => {
    if (!text) return 'No solution available';
    
    let cleaned = text
      .replace(/==.*?==/g, '')
      .replace(/\[.*?\]/g, '')
      .replace(/\{.*?\}/g, '')
      .replace(/\.\.\./g, '')
      .substring(0, 300);
    
    if (text.length > 300) cleaned += '...';
    return cleaned;
  };

  const getCardTitle = (result) => {
    if (result.problem && result.problem.length > 10) {
      return result.problem;
    }
    if (result.title && result.title.length > 5) {
      return result.title;
    }
    return 'Troubleshooting Solution';
  };

  const getSourceBadge = () => {
    if (!searchInfo) return null;
    
    const { source, scraped } = searchInfo;
    
    if (source === 'realtime_scraping' || scraped) {
      return (
        <div style={{
          background: 'linear-gradient(135deg, #10B981 0%, #059669 100%)',
          color: 'white',
          padding: '6px 12px',
          borderRadius: 20,
          fontSize: '0.8rem',
          fontWeight: '600',
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          marginBottom: 15
        }}>
          <span>🔍</span>
          Fresh from web
        </div>
      );
    } else if (source === 'database') {
      return (
        <div style={{
          background: 'linear-gradient(135deg, #3B82F6 0%, #1D4ED8 100%)',
          color: 'white',
          padding: '6px 12px',
          borderRadius: 20,
          fontSize: '0.8rem',
          fontWeight: '600',
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          marginBottom: 15
        }}>
          <span>📚</span>
          From database
        </div>
      );
    }
    return null;
  };

  return (
    <div style={{
      maxWidth: 1000,
      margin: '20px auto',
      padding: 20,
      minHeight: '100vh',
      background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)'
    }}>
      {/* Header */}
      <div style={{
        textAlign: 'center',
        marginBottom: 30,
        color: 'white'
      }}>
        <h1 style={{
          fontSize: '2.8rem',
          fontWeight: 'bold',
          marginBottom: 10,
          textShadow: '2px 2px 4px rgba(0,0,0,0.3)'
        }}>
          🔧 Smart Troubleshooter
        </h1>
        <p style={{ fontSize: '1.2rem', opacity: 0.9, marginBottom: 5 }}>
          Get real-time solutions to any technical problem
        </p>
        <p style={{ fontSize: '0.9rem', opacity: 0.7 }}>
          Searches existing knowledge + live web scraping
        </p>
      </div>

      {/* Search Form */}
      <div style={{
        display: 'flex',
        gap: 12,
        marginBottom: 20,
        background: 'white',
        padding: 25,
        borderRadius: 15,
        boxShadow: '0 8px 25px rgba(0,0,0,0.15)'
      }}>
        <input 
          value={q} 
          onChange={e => setQ(e.target.value)}
          onKeyPress={e => e.key === 'Enter' && doSearch()}
          style={{
            flex: 1,
            padding: 18,
            border: '2px solid #e1e5e9',
            borderRadius: 10,
            fontSize: 16,
            outline: 'none',
            transition: 'all 0.2s',
          }} 
          placeholder="Describe any problem: phone issues, car troubles, laptop problems..." 
        />
        <button 
          onClick={doSearch}
          disabled={loading}
          style={{
            padding: '18px 30px',
            background: loading 
              ? 'linear-gradient(135deg, #9CA3AF 0%, #6B7280 100%)'
              : 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
            color: 'white',
            border: 'none',
            borderRadius: 10,
            cursor: loading ? 'not-allowed' : 'pointer',
            fontSize: 16,
            fontWeight: '600',
            transition: 'all 0.2s',
            minWidth: 120
          }}
        >
          {loading ? '⏳ Searching...' : '🔍 Search'}
        </button>
      </div>

      {/* Search Info */}
      {searchInfo && (
        <div style={{
          background: 'white',
          padding: 15,
          borderRadius: 10,
          marginBottom: 20,
          display: 'flex',
          alignItems: 'center',
          gap: 10,
          boxShadow: '0 4px 15px rgba(0,0,0,0.1)'
        }}>
          {getSourceBadge()}
          {searchInfo.message && (
            <span style={{ 
              color: '#6B7280', 
              fontSize: '0.9rem' 
            }}>
              {searchInfo.message}
            </span>
          )}
          {searchInfo.newSolutions && (
            <span style={{ 
              color: '#059669', 
              fontSize: '0.9rem',
              fontWeight: '600'
            }}>
              Found {searchInfo.newSolutions} new solutions!
            </span>
          )}
        </div>
      )}

      {/* Loading State */}
      {loading && (
        <div style={{
          textAlign: 'center',
          padding: 50,
          background: 'white',
          borderRadius: 15,
          color: '#666',
          boxShadow: '0 8px 25px rgba(0,0,0,0.1)'
        }}>
          <div style={{ 
            fontSize: 32, 
            marginBottom: 15,
            animation: 'spin 1s linear infinite' 
          }}>
            🔍
          </div>
          <div style={{ fontSize: '1.1rem', marginBottom: 10 }}>
            Searching for solutions...
          </div>
          <div style={{ fontSize: '0.9rem', opacity: 0.7 }}>
            Checking database and scraping web if needed
          </div>
        </div>
      )}
      
      {/* No Results */}
      {!loading && results.length === 0 && q && (
        <div style={{
          textAlign: 'center',
          padding: 40,
          background: 'white',
          borderRadius: 15,
          color: '#666',
          boxShadow: '0 8px 25px rgba(0,0,0,0.1)'
        }}>
          <div style={{ fontSize: 32, marginBottom: 15 }}>🤔</div>
          <div style={{ fontSize: '1.1rem', marginBottom: 10 }}>
            No solutions found for "{q}"
          </div>
          <div style={{ fontSize: '0.9rem', opacity: 0.7 }}>
            Try different keywords like "won't start" or "not working"
          </div>
        </div>
      )}
      
      {/* Welcome State */}
      {!loading && !q && (
        <div style={{
          textAlign: 'center',
          padding: 50,
          background: 'white',
          borderRadius: 15,
          color: '#666',
          boxShadow: '0 8px 25px rgba(0,0,0,0.1)'
        }}>
          <div style={{ fontSize: 40, marginBottom: 20 }}>🚀</div>
          <div style={{ fontSize: '1.3rem', marginBottom: 15, color: '#374151' }}>
            Ready to solve any problem!
          </div>
          <div style={{ fontSize: '1rem', marginBottom: 20, lineHeight: 1.5 }}>
            Enter any technical problem and get instant solutions.<br/>
            We'll search our database first, then scrape the web for fresh answers.
          </div>
          <div style={{ 
            fontSize: '0.9rem', 
            opacity: 0.7,
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
            gap: 10,
            marginTop: 20
          }}>
            <div>"phone battery dying fast"</div>
            <div>"laptop overheating"</div>
            <div>"wifi keeps disconnecting"</div>
            <div>"car won't start"</div>
            <div>"printer not responding"</div>
            <div>"slow computer performance"</div>
          </div>
        </div>
      )}
      
      {/* Results Grid */}
      {!loading && results.length > 0 && (
        <div>
          <div style={{
            color: 'white',
            marginBottom: 20,
            fontSize: '1.3rem',
            fontWeight: '600',
            display: 'flex',
            alignItems: 'center',
            gap: 10
          }}>
            <span>Found {results.length} solution{results.length !== 1 ? 's' : ''}</span>
            {getSourceBadge()}
          </div>
          
          <div style={{
            display: 'grid',
            gap: 20,
            gridTemplateColumns: 'repeat(auto-fit, minmax(450px, 1fr))'
          }}>
            {results.map((result, index) => (
              <div key={result.id || index} style={{
                background: 'white',
                padding: 25,
                borderRadius: 15,
                boxShadow: '0 8px 25px rgba(0,0,0,0.1)',
                borderLeft: `5px solid hsl(${(index * 137.5) % 360}, 70%, 50%)`,
                transition: 'transform 0.2s, box-shadow 0.2s',
                ':hover': {
                  transform: 'translateY(-2px)',
                  boxShadow: '0 12px 35px rgba(0,0,0,0.15)'
                }
              }}>
                {/* Card Header */}
                <div style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'flex-start',
                  marginBottom: 20
                }}>
                  <h3 style={{
                    margin: 0,
                    fontSize: '1.2rem',
                    fontWeight: '700',
                    color: '#1F2937',
                    lineHeight: 1.4,
                    flex: 1
                  }}>
                    {getCardTitle(result)}
                  </h3>
                  
                  <div style={{
                    background: `linear-gradient(135deg, hsl(${Math.round(result.score * 120)}, 70%, 50%) 0%, hsl(${Math.round(result.score * 120)}, 70%, 40%) 100%)`,
                    color: 'white',
                    padding: '6px 12px',
                    borderRadius: 15,
                    fontSize: '0.85rem',
                    fontWeight: '600',
                    marginLeft: 15,
                    flexShrink: 0
                  }}>
                    {Math.round(result.score * 100)}%
                  </div>
                </div>

                {/* Solution */}
                {result.solution && (
                  <div style={{
                    color: '#374151',
                    lineHeight: 1.7,
                    marginBottom: 20,
                    fontSize: '1rem',
                    background: '#F9FAFB',
                    padding: 15,
                    borderRadius: 10,
                    borderLeft: '3px solid #3B82F6'
                  }}>
                    <strong style={{ color: '#1F2937' }}>Solution: </strong>
                    {formatSolution(result.solution)}
                  </div>
                )}

                {/* Steps */}
                {result.steps && result.steps.length > 0 && (
                  <div style={{ marginBottom: 20 }}>
                    <strong style={{ color: '#1F2937', fontSize: '1.05rem' }}>
                      Steps to fix:
                    </strong>
                    <ol style={{ 
                      margin: '12px 0 0 0', 
                      paddingLeft: 25,
                      color: '#4B5563',
                      fontSize: '0.95rem',
                      lineHeight: 1.6
                    }}>
                      {result.steps.slice(0, 4).map((step, i) => (
                        <li key={i} style={{ 
                          marginBottom: 8,
                          paddingLeft: 5
                        }}>
                          {step}
                        </li>
                      ))}
                    </ol>
                    {result.steps.length > 4 && (
                      <div style={{ 
                        color: '#6B7280', 
                        fontSize: '0.85rem',
                        fontStyle: 'italic',
                        marginTop: 8,
                        paddingLeft: 25
                      }}>
                        +{result.steps.length - 4} more steps...
                      </div>
                    )}
                  </div>
                )}

                {/* Footer */}
                <div style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginTop: 20,
                  paddingTop: 15,
                  borderTop: '1px solid #E5E7EB',
                  fontSize: '0.85rem'
                }}>
                  <span style={{ color: '#6B7280' }}>
                    Source: {result.source || new URL(result.url || 'https://example.com').hostname}
                  </span>
                  {result.url && (
                    <a 
                      href={result.url} 
                      target="_blank" 
                      rel="noreferrer"
                      style={{
                        color: '#3B82F6',
                        textDecoration: 'none',
                        fontWeight: '600',
                        padding: '4px 8px',
                        borderRadius: 6,
                        transition: 'background-color 0.2s'
                      }}
                    >
                      View details →
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Footer */}
      <div style={{
        textAlign: 'center',
        marginTop: 50,
        color: 'white',
        opacity: 0.8,
        fontSize: '0.9rem'
      }}>
        <p>🤖 Powered by AI + Real-time Web Scraping</p>
        <p style={{ opacity: 0.6, fontSize: '0.8rem' }}>
          Smart search • Fresh data • Instant solutions
        </p>
      </div>

      <style jsx>{`
        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  )
}