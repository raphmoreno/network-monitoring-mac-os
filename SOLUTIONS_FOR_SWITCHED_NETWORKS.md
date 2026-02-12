# Solutions for Monitoring All Device Bandwidth on Switched Networks

## Overview

On switched networks, packet capture from a single monitoring machine can only see traffic to/from that machine. To monitor **all device bandwidth**, you need to monitor at the router/gateway level where all traffic passes through.

## Solution 1: Router SNMP Monitoring (Recommended)

### What is SNMP?

SNMP (Simple Network Management Protocol) is a standard protocol for monitoring network devices. Most routers support SNMP and can provide per-device bandwidth statistics.

### Implementation Steps

1. **Enable SNMP on your router:**
   - Access your router's admin panel (usually `192.168.1.1` or `192.168.0.1`)
   - Look for "SNMP" settings in Advanced/Administration
   - Enable SNMP v2c or v3
   - Note the community string (usually "public" for read-only)
   - Note the router's IP address

2. **Install SNMP libraries:**
   ```bash
   pip install pysnmp
   ```

3. **Query router for bandwidth data:**
   - Use SNMP to query interface statistics
   - Map MAC addresses to IP addresses using ARP table
   - Calculate bandwidth per device

### Router Compatibility

- ✅ Most consumer routers (ASUS, Netgear, TP-Link, etc.)
- ✅ Enterprise routers (Cisco, Juniper, etc.)
- ✅ OpenWrt/DD-WRT routers (excellent SNMP support)
- ⚠️ Some routers may have limited SNMP support
- ❌ Some routers don't support SNMP (check your router specs)

## Solution 2: Router API Integration

### Modern Router APIs

Many modern routers provide REST APIs or web interfaces that expose bandwidth data:

- **ASUS routers**: ASUSWRT API
- **Netgear routers**: NETGEAR Genie API
- **TP-Link routers**: TPLink API
- **Google Nest/Google WiFi**: Google Home API
- **Ubiquiti Unifi**: Unifi Controller API
- **pfSense/OPNsense**: REST API

### Implementation

1. **Identify your router brand/model**
2. **Find router API documentation**
3. **Authenticate with router**
4. **Query bandwidth endpoints**
5. **Parse and display data**

## Solution 3: Custom Router Firmware

### OpenWrt / DD-WRT

Install custom firmware that provides better monitoring:

- **OpenWrt**: Open-source router firmware with excellent monitoring
  - Install `luci-app-statistics` for bandwidth monitoring
  - Access via SNMP or HTTP API
  - Supports per-device monitoring

- **DD-WRT**: Alternative custom firmware
  - Built-in bandwidth monitoring
  - SNMP support
  - Web interface with device statistics

### pfSense / OPNsense

Advanced firewall/router distributions with built-in monitoring:

- **pfSense**: Free, open-source firewall/router
  - Built-in bandwidth monitoring (bandwidthd, darkstat)
  - Per-IP traffic graphs
  - REST API available
  - SNMP support

- **OPNsense**: pfSense fork with modern UI
  - Similar monitoring capabilities
  - REST API
  - Per-device bandwidth graphs

## Solution 4: Port Mirroring / SPAN

### What is Port Mirroring?

Port mirroring (also called SPAN - Switched Port Analyzer) copies all network traffic from one or more ports to a monitoring port.

### Requirements

- Managed switch (not available on consumer routers)
- Switch configuration access
- Dedicated monitoring port

### Configuration

1. **Access switch management interface**
2. **Configure port mirroring:**
   - Source: All ports or specific ports
   - Destination: Port connected to monitoring machine
3. **Connect monitoring machine to mirrored port**
4. **Run packet capture on monitoring machine**

### Limitations

- Requires managed switch (enterprise-grade)
- Not available on most consumer routers
- May impact switch performance
- Requires network reconfiguration

## Solution 5: Network Tap Hardware

### What is a Network Tap?

A network tap is a hardware device that sits between network devices and copies all traffic to a monitoring port.

### Types of Taps

- **Passive Taps**: No power required, copies traffic
- **Active Taps**: Powered, can buffer and filter traffic
- **Aggregation Taps**: Combine multiple links

### Setup

1. **Purchase network tap** (e.g., Dualcomm, Net Optics)
2. **Install between router and switch:**
   ```
   Router → Tap → Switch
              ↓
         Monitoring Machine
   ```
3. **Connect monitoring machine to tap's monitoring port**
4. **Run packet capture**

### Pros and Cons

**Pros:**
- ✅ Sees ALL traffic
- ✅ No impact on network performance
- ✅ Works on any network

**Cons:**
- ❌ Requires hardware purchase ($50-$500+)
- ❌ Requires network reconfiguration
- ❌ May require additional network interface

## Solution 6: Router Web Scraping

### For Routers Without APIs

Some routers don't have APIs but display bandwidth data in their web interface:

1. **Scrape router web interface**
2. **Parse HTML to extract bandwidth data**
3. **Update monitoring application**

### Example: ASUS Router

```python
import requests
from bs4 import BeautifulSoup

# Login to router
session = requests.Session()
session.post('http://192.168.1.1/login.cgi', data={
    'username': 'admin',
    'password': 'password'
})

# Get bandwidth page
response = session.get('http://192.168.1.1/bandwidth.html')
# Parse and extract device bandwidth data
```

### Limitations

- Fragile (breaks if router firmware updates)
- Requires authentication
- Router-specific implementation
- May violate router terms of service

## Recommended Implementation Plan

### For Home Networks:

1. **First, try SNMP** (easiest, most compatible)
   - Enable SNMP on router
   - Use pysnmp to query router
   - Map devices to bandwidth

2. **If SNMP not available, try Router API**
   - Check router documentation
   - Implement API integration
   - Fall back to SNMP if API unavailable

3. **For advanced users: Install OpenWrt**
   - Better monitoring capabilities
   - SNMP and API support
   - More control over network

### For Enterprise Networks:

1. **Use Port Mirroring** (if managed switch available)
2. **Use Network Tap** (for critical monitoring)
3. **Use Enterprise Monitoring Tools** (PRTG, SolarWinds, etc.)

## Implementation in This Application

The application can be extended to support:

1. **SNMP Router Monitoring** (see `router_snmp.py` example)
2. **Router API Integration** (router-specific modules)
3. **Hybrid Approach**: Combine packet capture + router monitoring
   - Use packet capture for local machine (accurate)
   - Use router SNMP/API for other devices (complete visibility)

## Next Steps

1. **Check your router's capabilities:**
   - Does it support SNMP? (check admin panel)
   - Does it have an API? (check documentation)
   - Can you install custom firmware?

2. **Choose a solution** based on your router and needs

3. **Implement the solution** in the monitoring application

4. **Test and verify** bandwidth monitoring works for all devices

