import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './index.css'

class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean; message: string }
> {
  constructor(props: { children: React.ReactNode }) {
    super(props)
    this.state = { hasError: false, message: '' }
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error?.message || 'Unexpected rendering error' }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          style={{
            minHeight: '100vh',
            backgroundColor: '#F6F1E7',
            color: '#132642',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '24px',
            fontFamily: 'Inter, system-ui, sans-serif',
          }}
        >
          <div
            style={{
              maxWidth: '460px',
              backgroundColor: '#FFFDF9',
              border: '1px solid #DFD3BE',
              borderRadius: '14px',
              padding: '28px',
              textAlign: 'center',
            }}
          >
            <h1 style={{ fontSize: '20px', fontWeight: 700, color: '#0F2340', marginBottom: '8px' }}>
              WORKLINE could not load this view
            </h1>
            <p style={{ fontSize: '13px', color: '#4B5E7A', marginBottom: '18px' }}>
              {this.state.message}
            </p>
            <button
              onClick={() => {
                localStorage.removeItem('workline_demo_user_id')
                window.location.reload()
              }}
              style={{
                backgroundColor: '#0F2340',
                color: '#F6F1E7',
                border: 'none',
                borderRadius: '8px',
                padding: '10px 18px',
                fontSize: '13px',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              Reload WORKLINE
            </button>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </React.StrictMode>
)
