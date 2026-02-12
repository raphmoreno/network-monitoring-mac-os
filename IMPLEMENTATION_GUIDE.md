# Implementation Guide: Router-Based Bandwidth Monitoring

## Quick Start: Adding Router SNMP Support

### Step 1: Enable SNMP on Your Router

1. **Access router admin panel:**
   - Open browser and go to `http://192.168.1.1` or `http://192.168.0.1`
   - Login with admin credentials

2. **Find SNMP settings:**
   - Look for "SNMP" in Advanced/Administration/System settings
   - Enable SNMP v2c (or v3 for security)
   - Set community string (default: "public" for read-only)
   - Note your router's IP address

3. **Common router locations:**
   - **ASUS**: Advanced → Administration → SNMP
   - **Netgear**: Advanced → Administration → SNMP Settings
   - **TP-Link**: Advanced → System Tools → SNMP
   - **OpenWrt**: System → SNMPd

### Step 2: Install Dependencies

```bash
pip install pysnmp
```

### Step 3: Test SNMP Connection

```python
from backend.router_snmp import get_router_monitor

# Auto-detect router and test connection
monitor = get_router_monitor()

if monitor:
    print("✅ SNMP connection successful!")
    # Get bandwidth data
    bandwidth = monitor.get_bandwidth_per_device()
    print(bandwidth)
else:
    print("❌ SNMP connection failed")
    print("   Check that SNMP is enabled on your router")
```

### Step 4: Integrate with Main Application

The router SNMP monitor can be integrated into `backend/main.py` to supplement packet capture:

```python
from backend.router_snmp import get_router_monitor

# Initialize router monitor on startup
router_monitor = None

@app.on_event("startup")
async def startup_event():
    global router_monitor
    # Try to initialize router SNMP monitor
    router_monitor = get_router_monitor()
    if router_monitor:
        print("✅ Router SNMP monitoring enabled")
    else:
        print("⚠️  Router SNMP not available, using packet capture only")
```

## Router-Specific Implementations

### ASUS Router (ASUSWRT)

ASUS routers often have a REST API:

```python
import requests

class ASUSRouterMonitor:
    def __init__(self, router_ip: str, username: str, password: str):
        self.router_ip = router_ip
        self.session = requests.Session()
        self.login(username, password)
    
    def login(self, username: str, password: str):
        # ASUS router login
        response = self.session.post(
            f"http://{self.router_ip}/login.cgi",
            data={"username": username, "password": password}
        )
        return response.status_code == 200
    
    def get_bandwidth(self):
        # Get bandwidth data from ASUS router
        response = self.session.get(f"http://{self.router_ip}/appGet.cgi?hook=netdev()")
        return response.json()
```

### OpenWrt Router

OpenWrt has excellent SNMP and API support:

```python
# OpenWrt supports SNMP out of the box
# Also has LuCI API for bandwidth data
import requests

class OpenWrtMonitor:
    def __init__(self, router_ip: str, username: str, password: str):
        self.router_ip = router_ip
        self.session = requests.Session()
        self.auth = (username, password)
    
    def get_bandwidth(self):
        # OpenWrt LuCI API
        response = self.session.get(
            f"http://{self.router_ip}/cgi-bin/luci/admin/status/realtime/bandwidth",
            auth=self.auth
        )
        return response.json()
```

### pfSense / OPNsense

pfSense and OPNsense have REST APIs:

```python
import requests

class PfSenseMonitor:
    def __init__(self, router_ip: str, api_key: str, api_secret: str):
        self.router_ip = router_ip
        self.api_key = api_key
        self.api_secret = api_secret
    
    def get_bandwidth(self):
        # pfSense API
        response = requests.get(
            f"https://{self.router_ip}/api/v1/services/bandwidthd",
            auth=(self.api_key, self.api_secret),
            verify=False
        )
        return response.json()
```

## Hybrid Approach: Best of Both Worlds

Combine packet capture (for accuracy) with router monitoring (for completeness):

```python
def get_bandwidth_usage_hybrid():
    """Get bandwidth using both packet capture and router SNMP"""
    bandwidth_data = {}
    
    # 1. Get local machine bandwidth (packet capture - most accurate)
    local_bandwidth = get_bandwidth_from_packet_capture()
    bandwidth_data.update(local_bandwidth)
    
    # 2. Get other devices from router SNMP (complete visibility)
    if router_monitor:
        router_bandwidth = router_monitor.get_bandwidth_per_device()
        # Merge router data with packet capture data
        for device, stats in router_bandwidth.items():
            if device not in bandwidth_data:
                bandwidth_data[device] = stats
    
    return bandwidth_data
```

## Testing Your Implementation

### Test SNMP Connection

```bash
# Test SNMP from command line
snmpwalk -v 2c -c public 192.168.1.1 1.3.6.1.2.1.1.1.0
```

### Test Router API

```bash
# Test router web interface
curl http://192.168.1.1/

# Test router API (if available)
curl http://192.168.1.1/api/bandwidth
```

### Verify Bandwidth Data

1. **Generate test traffic:**
   - Download a large file on a device
   - Stream video on another device
   - Check if bandwidth shows in monitoring application

2. **Compare with router:**
   - Check router's bandwidth monitoring page
   - Compare with your application's data
   - Verify accuracy

## Troubleshooting

### SNMP Not Working

1. **Check SNMP is enabled:**
   - Verify in router admin panel
   - Check community string is correct

2. **Check firewall:**
   - Ensure SNMP port (161) is not blocked
   - Check router firewall settings

3. **Test connectivity:**
   ```bash
   # Ping router
   ping 192.168.1.1
   
   # Test SNMP port
   nc -zv 192.168.1.1 161
   ```

### Router API Not Working

1. **Check API documentation:**
   - Find your router's API docs
   - Verify endpoint URLs
   - Check authentication method

2. **Check authentication:**
   - Verify username/password
   - Check API key/secret if required

3. **Check router firmware:**
   - Some routers require specific firmware versions
   - Update router firmware if needed

## Next Steps

1. **Choose your router monitoring method:**
   - SNMP (most compatible)
   - Router API (if available)
   - Custom firmware (for advanced users)

2. **Implement monitoring:**
   - Use provided examples
   - Integrate with main application
   - Test and verify

3. **Deploy:**
   - Update requirements.txt
   - Configure router settings
   - Restart application

## Additional Resources

- **SNMP OID Reference**: https://oidref.com/
- **OpenWrt Documentation**: https://openwrt.org/docs
- **pfSense Documentation**: https://docs.netgate.com/pfsense/
- **Router API Documentation**: Check your router manufacturer's website

