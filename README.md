# Network Monitoring Dashboard

A beautiful, real-time network monitoring application that tracks devices on your network and their bandwidth consumption.

## Features

- 🔍 **Device Discovery**: Automatically discovers devices on your local network
- 📊 **Bandwidth Monitoring**: Real-time tracking of upload and download speeds per device
- 🎨 **Modern UI**: Beautiful, responsive interface with gradient design
- 🔄 **Real-time Updates**: WebSocket-based real-time updates every 2 seconds
- 🐳 **Docker Support**: Easy deployment with Docker

## Requirements

- Docker and Docker Compose
- Linux/macOS system with network access
- Privileged access for network monitoring (required for Docker)

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd network-monitoring
```

2. Build and run with Docker:

**For Linux:**
```bash
docker-compose up --build
```

**For macOS:**
Since Docker Desktop on macOS doesn't support host networking mode, you have two options:

Option 1: Use the macOS-compatible compose file (removes host networking):
```bash
docker-compose -f docker-compose.mac.yml up --build
```

Option 2: Modify `docker-compose.yml` to remove the `network_mode: "host"` line, then run:
```bash
docker-compose up --build
```

**Note:** On macOS, network monitoring may be limited because Docker Desktop uses a VM. For best results on macOS, consider running the application directly (without Docker) or using a Linux VM.

**Alternative: Run Locally (Recommended for macOS)**

For better network monitoring on macOS, run the application directly:

```bash
./run.sh
```

This script will:
- Create a Python virtual environment
- Install all dependencies
- Build the frontend
- Start the server

3. Access the application:
   - Open your browser and navigate to `http://localhost:8000`

## How It Works

### Backend
- Uses `psutil` to monitor network interfaces and bandwidth
- **Dual scanning method**: 
  - Fast ARP table scanning for recently active devices
  - Ping-based network scanning to discover idle devices (like mobile phones)
- **Packet capture for per-device bandwidth monitoring**:
  - Uses `scapy` to capture network packets and analyze traffic per device
  - Tracks upload/download speeds for all devices on the network
  - Requires root/admin privileges for packet capture
- Provides a FastAPI REST API and WebSocket endpoint for real-time updates
- Calculates bandwidth usage by tracking byte transfers over time
- Intelligent caching to avoid overwhelming the network with scans

### Frontend
- React-based UI with modern design
- Connects to WebSocket for real-time device and bandwidth updates
- Displays devices with their IP, MAC address, and bandwidth statistics
- Responsive grid layout that works on desktop and mobile

## Architecture

```
network-monitoring/
├── backend/
│   └── main.py          # FastAPI backend with WebSocket support
├── frontend/
│   ├── src/
│   │   ├── App.jsx      # Main React component
│   │   └── App.css      # Styling
│   └── package.json     # Frontend dependencies
├── Dockerfile           # Docker configuration
├── docker-compose.yml   # Docker Compose configuration
└── requirements.txt     # Python dependencies
```

## API Endpoints

- `GET /api/devices?force_scan=false` - Get all discovered devices (optionally force a new scan)
- `POST /api/scan` - Manually trigger a full network scan
- `GET /api/bandwidth` - Get current bandwidth usage
- `WS /ws` - WebSocket endpoint for real-time updates (updates every 2 seconds)

## Notes

- **Packet Capture Requirements**: 
  - Per-device bandwidth monitoring requires packet capture, which needs **root/admin privileges**
  - On macOS/Linux, run with: `sudo python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000`
  - Without root privileges, only the local machine's bandwidth will be monitored
  - Packet capture uses `scapy` library (included in requirements.txt)
- The application requires privileged access to monitor network traffic
- On macOS with Docker Desktop, network monitoring capabilities are limited due to Docker's VM architecture
- For best results on macOS, consider running the application directly without Docker (requires Python 3.11+ and Node.js 18+)
- **Device Discovery**:
  - ARP table scanning finds devices that have recently communicated (fast, but limited)
  - Ping scanning actively discovers devices on your network, including idle ones like mobile phones
  - Full network scan runs automatically every 60 seconds, or manually via the "Scan Network" button
  - Scanning is optimized to be network-friendly and won't overwhelm your router
- **Bandwidth Monitoring**:
  - Local machine: Uses `psutil` for accurate bandwidth monitoring (works without root)
  - Other devices: Uses packet capture to track traffic per IP address (requires root/admin)
  - Bandwidth data updates every 2 seconds via WebSocket
  - **IMPORTANT LIMITATION**: On switched networks (most modern networks), packet capture can only see:
    - Traffic TO your monitoring machine (download from other devices)
    - Traffic FROM your monitoring machine (upload to other devices)
    - Broadcast and multicast traffic
    - **You CANNOT see traffic between two other devices** because switches only forward packets to the destination port
  - **SOLUTION**: To monitor ALL device bandwidth, use Router SNMP monitoring (see `SOLUTIONS_FOR_SWITCHED_NETWORKS.md`)
    - Enable SNMP on your router
    - Use the provided `router_snmp.py` module
    - Monitor at the router level where all traffic passes through

## Monitoring All Device Bandwidth on Switched Networks

**Problem**: Packet capture from a single machine can only see traffic to/from that machine, not traffic between other devices.

**Solutions**:
1. **Router SNMP Monitoring** (Recommended) - See `SOLUTIONS_FOR_SWITCHED_NETWORKS.md`
   - Enable SNMP on your router
   - Use `backend/router_snmp.py` module
   - Monitor at router level for complete visibility
   
2. **Router API Integration** - Use router's REST API if available
   - ASUS, Netgear, TP-Link routers often have APIs
   - See `IMPLEMENTATION_GUIDE.md` for examples

3. **Custom Router Firmware** - Install OpenWrt/DD-WRT for better monitoring
   - OpenWrt has excellent SNMP and API support
   - Built-in bandwidth monitoring

4. **Port Mirroring/SPAN** - Configure switch to mirror traffic (requires managed switch)

5. **Network Tap Hardware** - Hardware device that copies all traffic (requires purchase)

See `SOLUTIONS_FOR_SWITCHED_NETWORKS.md` for detailed implementation guide.

## Troubleshooting

### Devices not appearing
- **Click the "Scan Network" button** to manually trigger a full scan - this will actively ping devices on your network
- Ensure the application has network access
- Check that you're on the same network as the devices you want to monitor
- On macOS, you may need to grant network permissions
- **Mobile devices and idle devices**: The ARP table only shows recently active devices. Use the manual scan button to discover idle devices like mobile phones
- Wait a few seconds after clicking "Scan Network" - ping scanning can take 10-15 seconds

### ARP timeout errors
- The ARP timeout error has been fixed with better error handling
- The application now continues with ping scanning even if ARP times out
- This is normal and doesn't affect functionality

### Bandwidth not updating for other devices
- **Packet capture requires root/admin privileges** - run with `sudo` on macOS/Linux
- Check if packet capture started successfully (look for "✅ Packet capture started successfully" in logs)
- If you see "Permission denied" errors, you need to run with elevated privileges
- On macOS, you may need to grant Full Disk Access or network permissions
- Without packet capture, only the local machine's bandwidth will be monitored
- On switched networks, you may only see traffic to/from your monitoring machine, not all inter-device traffic

### Bandwidth not updating
- Verify that the network interface is being monitored correctly
- Check Docker logs for any errors: `docker-compose logs`
- Bandwidth monitoring for the local machine works without root privileges
- For other devices, ensure packet capture is running (requires root/admin)

## License

MIT

