import React, { useState, useEffect, useRef } from 'react'
import './App.css'

function App() {
  const [devices, setDevices] = useState([])
  const [isConnected, setIsConnected] = useState(false)
  const [isScanning, setIsScanning] = useState(false)
  const [packetCaptureStatus, setPacketCaptureStatus] = useState(null)
  const wsRef = useRef(null)

  useEffect(() => {
    // Connect to WebSocket - use window location for proper host
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}/ws`
    const ws = new WebSocket(wsUrl)
    wsRef.current = ws

    ws.onopen = () => {
      console.log('WebSocket connected')
      setIsConnected(true)
    }

    ws.onmessage = (event) => {
      const data = JSON.parse(event.data)
      if (data.type === 'update') {
        setDevices(data.devices || [])
        setIsScanning(data.scanning || false)
      }
    }

    ws.onerror = (error) => {
      console.error('WebSocket error:', error)
      setIsConnected(false)
    }

    ws.onclose = () => {
      console.log('WebSocket disconnected')
      setIsConnected(false)
      // Reconnect after 3 seconds
      setTimeout(() => {
        if (wsRef.current?.readyState === WebSocket.CLOSED) {
          window.location.reload()
        }
      }, 3000)
    }

    // Check packet capture status
    fetch('/api/packet-capture-status')
      .then(res => res.json())
      .then(data => setPacketCaptureStatus(data))
      .catch(err => console.error('Error fetching packet capture status:', err))

    return () => {
      if (ws) {
        ws.close()
      }
    }
  }, [])

  const formatBytes = (bytes) => {
    if (bytes === 0) return '0 B'
    const k = 1024
    const sizes = ['B', 'KB', 'MB', 'GB', 'TB']
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return Math.round((bytes / Math.pow(k, i)) * 100) / 100 + ' ' + sizes[i]
  }

  const formatSpeed = (bps) => {
    if (bps === undefined || bps === null) return '0 Mbps'
    const mbps = (bps * 8) / (1024 * 1024)
    return mbps.toFixed(2) + ' Mbps'
  }

  const triggerScan = async () => {
    setIsScanning(true)
    try {
      const response = await fetch('/api/scan', {
        method: 'POST',
      })
      const data = await response.json()
      setDevices(data.devices || [])
    } catch (error) {
      console.error('Error triggering scan:', error)
    } finally {
      setTimeout(() => setIsScanning(false), 2000)
    }
  }

  return (
    <div className="app">
      <header className="header">
        <h1>🌐 Network Monitoring</h1>
        <div className="header-actions">
          <button 
            className="scan-button" 
            onClick={triggerScan}
            disabled={isScanning}
          >
            {isScanning ? '⏳ Scanning...' : '🔍 Scan Network'}
          </button>
          <div className="status">
            <span className={`status-indicator ${isConnected ? 'connected' : 'disconnected'}`}>
              {isConnected ? '●' : '○'}
            </span>
            <span>{isConnected ? 'Connected' : 'Disconnected'}</span>
          </div>
        </div>
      </header>

      <main className="main-content">
        {packetCaptureStatus && !packetCaptureStatus.running && (
          <div className="warning-banner">
            <p>⚠️ Packet capture not running. Bandwidth monitoring is limited to your local machine. Run with sudo for full monitoring.</p>
          </div>
        )}
        {packetCaptureStatus && packetCaptureStatus.running && packetCaptureStatus.devices_with_traffic === 0 && (
          <div className="info-banner">
            <p>ℹ️ Packet capture is active. On switched networks, you'll only see bandwidth when devices communicate with your monitoring machine.</p>
            <p>You cannot see traffic between two other devices (this is a network switch limitation, not a bug).</p>
          </div>
        )}
        {isScanning && (
          <div className="scanning-indicator">
            <p>🔍 Scanning network for devices... This may take a moment.</p>
          </div>
        )}
        {devices.length === 0 && !isScanning ? (
          <div className="empty-state">
            <p>No devices found. Click "Scan Network" to discover devices on your network.</p>
          </div>
        ) : (
          <div className="devices-grid">
            {devices.map((device, index) => (
              <div key={device.ip || index} className="device-card">
                <div className="device-header">
                  <h2>{device.hostname || device.ip}</h2>
                  {device.is_local && <span className="local-badge">Local</span>}
                </div>
                
                <div className="device-info">
                  <div className="info-row">
                    <span className="info-label">IP Address:</span>
                    <span className="info-value">{device.ip}</span>
                  </div>
                  {device.mac && device.mac !== '00:00:00:00:00:00' && (
                    <div className="info-row">
                      <span className="info-label">MAC Address:</span>
                      <span className="info-value">{device.mac}</span>
                    </div>
                  )}
                  {device.interface && (
                    <div className="info-row">
                      <span className="info-label">Interface:</span>
                      <span className="info-value">{device.interface}</span>
                    </div>
                  )}
                </div>

                <div className="bandwidth-section">
                  <div className="bandwidth-row">
                    <div className="bandwidth-item download">
                      <span className="bandwidth-label">⬇ Download</span>
                      <span className="bandwidth-value">
                        {formatSpeed(device.download_speed)}
                      </span>
                      {device.total_bytes_recv !== undefined && (
                        <span className="bandwidth-total">
                          Total: {formatBytes(device.total_bytes_recv)}
                        </span>
                      )}
                    </div>
                    <div className="bandwidth-item upload">
                      <span className="bandwidth-label">⬆ Upload</span>
                      <span className="bandwidth-value">
                        {formatSpeed(device.upload_speed)}
                      </span>
                      {device.total_bytes_sent !== undefined && (
                        <span className="bandwidth-total">
                          Total: {formatBytes(device.total_bytes_sent)}
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                {device.last_seen && (
                  <div className="device-footer">
                    <span className="last-seen">
                      Last seen: {new Date(device.last_seen).toLocaleTimeString()}
                    </span>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  )
}

export default App

